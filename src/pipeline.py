"""Ampliación del corpus de principio a fin, con un solo comando y sin intervención.

Uso (desde la raíz del proyecto, con el entorno activado y ANTHROPIC_API_KEY definida):
    python -m src.pipeline --todo      # ejecución completa
    python -m src.pipeline --muestra   # prueba corta: 2 series y 3 artículos, sin reindexar

Pasos, en orden:
0. Medición de partida (pruebas/medir_corpus.py): similitudes, router y tamaño de la base.
   Se guarda en pipeline.medicion_antes la primera vez y después se reutiliza, para que
   volver a lanzar el pipeline no pise la situación de partida.
1. Descarga de series: Banco Mundial, Maddison, FRED y FMI.
2. Descarga de Wikipedia.
3. Carga de DuckDB con sus comprobaciones (python -m src.ingesta.cargar_series).
4. Reconstrucción del índice (python -m src.indexacion.indexar --rebuild); no con --muestra.
5. Medición final y validación (python -m pruebas.ejecutar_validacion).
6. Informe en pipeline.informe (pruebas/resultados/informe_ampliacion.md).

Idempotente: los descargadores no repiten lo que ya está (misma URL ya registrada en
fuentes.csv, o el JSON del artículo ya guardado). Si falla un elemento (una serie, un
artículo), se registra y se sigue; el pipeline solo se detiene si fallan las comprobaciones
de DuckDB o la reconstrucción del índice, porque invalidan todo lo que viene después. Aun
así escribe el informe con lo que haya.

Todo lo que se imprime queda también en logs/pipeline_AAAAMMDD_HHMM.log. Los pasos que
leen el catálogo (medición, validación) se ejecutan como procesos aparte: así cada uno lee
la base recién construida y no una copia en memoria.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

from src.config import cargar_config, ruta
from src.ingesta import (descargar_banco_mundial, descargar_fmi, descargar_fred, descargar_maddison,
                         descargar_wikipedia)
from src.ingesta.cobertura import TIPOS_TEXTO, matriz_cobertura


class Registro:
    """Escribe a la vez en la consola y en el archivo de log."""

    def __init__(self, consola, archivo):
        self.consola, self.archivo = consola, archivo

    def write(self, texto):
        try:
            self.consola.write(texto)
        except UnicodeEncodeError:          # consola sin UTF-8: el log sí lo guarda completo
            self.consola.write(texto.encode("ascii", "replace").decode("ascii"))
        self.archivo.write(texto)
        self.archivo.flush()

    def flush(self):
        self.consola.flush()
        self.archivo.flush()


def ejecutar_modulo(modulo, *argumentos):
    """Ejecuta `python -m modulo argumentos` y reenvía su salida línea a línea.
    Devuelve (código de salida, salida completa)."""
    entorno = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    proceso = subprocess.Popen([sys.executable, "-m", modulo, *argumentos], cwd=ruta(),
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=entorno,
                               text=True, encoding="utf-8", errors="replace")
    lineas = []
    for linea in proceso.stdout:
        print(linea, end="")
        lineas.append(linea)
    return proceso.wait(), "".join(lineas)


def foto_base():
    """Observaciones e indicadores por fuente en la base actual (solo lectura)."""
    with duckdb.connect(str(ruta(cargar_config()["rutas"]["base_duckdb"])), read_only=True) as con:
        observaciones = dict(con.execute("SELECT fuente_id, count(*) FROM observaciones GROUP BY 1").fetchall())
        indicadores = dict(con.execute("SELECT fuente_id, count(*) FROM indicadores GROUP BY 1").fetchall())
        ambitos = con.execute("SELECT count(*) FROM ambitos").fetchone()[0]
    return observaciones, indicadores, ambitos


class Pipeline:
    def __init__(self, muestra):
        self.config = cargar_config()
        self.muestra = muestra
        cfg = self.config["pipeline"]
        sufijo = "_muestra" if muestra else ""
        self.ruta_antes = ruta(cfg["medicion_antes"])
        self.ruta_despues = self.ruta_antes.with_name(f"medicion_despues{sufijo}.json")
        informe = ruta(cfg["informe"])
        self.ruta_informe = informe.with_name(f"{informe.stem}{sufijo}{informe.suffix}")
        self.pasos = []            # (nombre, estado, segundos, detalle)
        self.resumenes = {}        # fuente -> Resumen de su descargador
        self.salidas = {}          # paso -> salida de texto capturada
        self.validacion = None     # ruta del Excel de la validación
        self.detenido = None
        self.inicio = datetime.now()
        self.con_llm = bool(os.environ.get("ANTHROPIC_API_KEY"))

    def paso(self, nombre, funcion, critico=False):
        """Ejecuta un paso, mide su duración y registra el resultado. Un paso crítico que
        falla detiene el pipeline (devuelve False)."""
        print(f"\n{'=' * 78}\n{datetime.now():%H:%M:%S}  {nombre}\n{'=' * 78}", flush=True)
        inicio = time.perf_counter()
        try:
            estado, detalle = funcion()
        except Exception as error:   # un paso no crítico no debe parar la noche
            estado, detalle = "fallo", f"{type(error).__name__}: {error}"
        segundos = time.perf_counter() - inicio
        self.pasos.append((nombre, estado, segundos, detalle))
        print(f"-> {nombre}: {estado} ({segundos:.0f} s){f'. {detalle}' if detalle else ''}", flush=True)
        if estado == "fallo" and critico:
            self.detenido = nombre
            return False
        return True

    # ------------------------------------------------------------------ pasos

    def medicion(self, destino, ids=()):
        argumentos = ["--salida", str(destino), *ids] + ([] if self.con_llm else ["--sin-llm"])
        codigo, _ = ejecutar_modulo("pruebas.medir_corpus", *argumentos)
        if codigo != 0:
            return "fallo", f"código de salida {codigo}"
        return "ok", "" if self.con_llm else "sin ANTHROPIC_API_KEY: solo similitudes, sin router"

    def medicion_antes(self):
        if self.ruta_antes.exists():
            return "ok", f"se reutiliza {self.ruta_antes.relative_to(ruta()).as_posix()}"
        return self.medicion(self.ruta_antes)   # todas las preguntas, también en la muestra

    def descargar_series(self):
        solo = None
        if self.muestra:
            solo = {}
            for elemento in self.config["pipeline"]["muestra"]["series"]:
                fuente, nombre = elemento.split(":", 1)
                solo.setdefault(fuente, []).append(nombre)
        modulos = {"bm": descargar_banco_mundial, "maddison": descargar_maddison,
                   "fred": descargar_fred, "fmi": descargar_fmi}
        fallidos = []
        for clave, modulo in modulos.items():
            if solo is not None and clave not in solo:
                continue
            try:
                self.resumenes[clave] = modulo.ejecutar(solo=None if solo is None else solo[clave])
                fallidos += [f"{clave}: {e}" for e, _ in self.resumenes[clave].fallidos]
            except Exception as error:
                fallidos.append(f"{clave}: {type(error).__name__}: {error}")
                print(f"FALLO en la descarga de {clave}: {type(error).__name__}: {error}")
        return ("con fallos" if fallidos else "ok"), "; ".join(fallidos)

    def descargar_wikipedia(self):
        solo = self.config["pipeline"]["muestra"]["articulos"] if self.muestra else None
        resumen = descargar_wikipedia.ejecutar(solo=solo)
        self.resumenes["wikipedia"] = resumen
        return ("con fallos" if resumen.fallidos else "ok"), (
            f"{len(resumen.nuevos)} nuevos, {len(resumen.existentes)} ya estaban, "
            f"{len(resumen.descartados)} descartados, {len(resumen.fallidos)} fallidos")

    def cargar_duckdb(self):
        codigo, salida = ejecutar_modulo("src.ingesta.cargar_series")
        self.salidas["cargar_series"] = salida
        if codigo != 0:
            return "fallo", "comprobaciones de DuckDB fallidas o error en la carga (ver el log)"
        return "ok", ""

    def reindexar(self):
        codigo, salida = ejecutar_modulo("src.indexacion.indexar", "--rebuild")
        self.salidas["indexar"] = salida
        return ("ok", "") if codigo == 0 else ("fallo", f"código de salida {codigo}")

    def medicion_despues(self):
        ids = self.config["pipeline"]["muestra"]["preguntas"] if self.muestra else []
        return self.medicion(self.ruta_despues, ids)

    def validar(self):
        if not self.con_llm:
            return "omitido", "sin ANTHROPIC_API_KEY en el entorno"
        carpeta = ruta(self.config["rutas"]["resultados_validacion"])
        antes = set(carpeta.glob("validacion_*.xlsx"))
        ids = self.config["pipeline"]["muestra"]["preguntas"] if self.muestra else []
        codigo, _ = ejecutar_modulo("pruebas.ejecutar_validacion", *ids)
        nuevos = sorted(set(carpeta.glob("validacion_*.xlsx")) - antes, key=lambda p: p.stat().st_mtime)
        if nuevos:
            self.validacion = nuevos[-1]
        if codigo != 0 or not nuevos:
            return "fallo", f"código de salida {codigo}"
        return "ok", self.validacion.relative_to(ruta()).as_posix()

    # ------------------------------------------------------------------ informe

    def informe(self):
        lineas = []
        add = lineas.append
        fin = datetime.now()
        modo = "muestra (2 series, 3 artículos, sin reindexar)" if self.muestra else "completo"
        add(f"# Informe de la ampliación del corpus{' (MUESTRA)' if self.muestra else ''}\n")
        add(f"- Modo: {modo}. Inicio: {self.inicio:%Y-%m-%d %H:%M}. Fin: {fin:%Y-%m-%d %H:%M} "
            f"({(fin - self.inicio).total_seconds() / 60:.1f} min).")
        if self.detenido:
            add(f"- **El pipeline se detuvo en el paso «{self.detenido}»**: los pasos posteriores no se ejecutaron.")
        add(f"- Log completo: `{self.log.relative_to(ruta()).as_posix()}`.\n")
        add("## Pasos\n")
        add("| Paso | Estado | Duración | Detalle |\n|---|---|---|---|")
        for nombre, estado, segundos, detalle in self.pasos:
            add(f"| {nombre} | {estado} | {segundos / 60:.1f} min | {detalle.replace('|', '/')} |")

        antes = json.loads(self.ruta_antes.read_text(encoding="utf-8")) if self.ruta_antes.exists() else None
        despues = json.loads(self.ruta_despues.read_text(encoding="utf-8")) if self.ruta_despues.exists() else None
        self.informe_series(add, antes)
        self.informe_articulos(add, antes)
        self.informe_cobertura(add)
        self.informe_indexacion(add)
        self.informe_validacion(add, antes, despues)
        self.informe_router(add, antes, despues)

        self.ruta_informe.parent.mkdir(parents=True, exist_ok=True)
        self.ruta_informe.write_text("\n".join(lineas) + "\n", encoding="utf-8")
        print(f"\nInforme escrito en {self.ruta_informe.relative_to(ruta()).as_posix()}")

    def informe_series(self, add, antes):
        add("\n## Series y observaciones por fuente\n")
        for clave, resumen in self.resumenes.items():
            if clave == "wikipedia":
                continue
            add(f"- Descarga {resumen.nombre}: nuevos {', '.join(resumen.nuevos) or '—'}; ya estaban "
                f"{', '.join(resumen.existentes) or '—'}; fallidos "
                f"{'; '.join(f'{e} ({m})' for e, m in resumen.fallidos) or '—'}.")
        try:
            obs, ind, ambitos = foto_base()
        except Exception as error:
            add(f"\nNo se pudo leer la base: {error}")
            return
        obs_antes = (antes or {}).get("observaciones_por_fuente", {})
        ind_antes = (antes or {}).get("indicadores_por_fuente", {})
        add("\n| Fuente | Indicadores antes | Indicadores después | Observaciones antes | "
            "Observaciones después | Añadidas |\n|---|---:|---:|---:|---:|---:|")
        for fuente in sorted(set(obs) | set(obs_antes)):
            a, d = obs_antes.get(fuente, 0), obs.get(fuente, 0)
            add(f"| {fuente} | {ind_antes.get(fuente, 0)} | {ind.get(fuente, 0)} | {a:,} | {d:,} | {d - a:+,} |")
        total_antes = sum(obs_antes.values())
        add(f"| **Total** | {sum(ind_antes.values())} | {sum(ind.values())} | {total_antes:,} | "
            f"{sum(obs.values()):,} | {sum(obs.values()) - total_antes:+,} |")
        if antes:
            add(f"\nÁmbitos: {antes['catalogo']['ambitos']} antes, {ambitos} después.")
        salida = self.salidas.get("cargar_series", "")
        comprobaciones = [l.strip() for l in salida.splitlines() if l.strip().startswith(("OK ", "FALLO"))]
        if comprobaciones:
            add("\nComprobaciones de DuckDB:\n")
            add("\n".join(f"- `{c}`" for c in comprobaciones))
        avisos = [l.strip()[7:] for l in salida.splitlines() if l.startswith("AVISO: ")]
        if avisos:
            add("\nAvisos de la carga:\n")
            add("\n".join(f"- {a}" for a in avisos))

    def informe_articulos(self, add, antes):
        add("\n## Artículos de Wikipedia\n")
        resumen = self.resumenes.get("wikipedia")
        if resumen is None:
            add("No se ejecutó la descarga de Wikipedia.")
            return
        hitos = {a["titulo"]: ", ".join(a["hitos"]) for a in self.config["documentos"]["wikipedia"]["articulos"]}
        fuentes = pd.read_csv(ruta(self.config["rutas"]["inventario_fuentes"]), dtype=str).fillna("")
        textos = set(fuentes.loc[fuentes["tipo"].isin(TIPOS_TEXTO), "fuente_id"])
        nuevos_vs_partida = sorted(textos - set((antes or {}).get("fuentes_texto", textos)))
        add(f"- Añadidos respecto a la situación de partida: {len(nuevos_vs_partida)}.")
        add(f"- En esta ejecución: {len(resumen.nuevos)} nuevos, {len(resumen.existentes)} ya estaban, "
            f"{len(resumen.descartados)} descartados (menos de "
            f"{self.config['documentos']['wikipedia']['min_palabras']} palabras), {len(resumen.fallidos)} fallidos.\n")
        add("| Artículo | Bloque | Resultado |\n|---|---|---|")
        for titulo in resumen.nuevos:
            add(f"| {titulo} | {hitos.get(titulo, '')} | añadido |")
        for titulo, motivo in resumen.descartados:
            add(f"| {titulo} | {hitos.get(titulo, '')} | descartado: {motivo} |")
        for titulo, error in resumen.fallidos:
            add(f"| {titulo} | {hitos.get(titulo, '')} | FALLIDO: {error.replace('|', '/')} |")

    def informe_cobertura(self, add):
        add("\n## Matriz de cobertura (documentos de texto por hito y tipo)\n")
        try:
            matriz = matriz_cobertura()
        except Exception as error:
            add(f"No se pudo calcular: {error}")
            return
        add("| Hito | Nombre | " + " | ".join(TIPOS_TEXTO) + " |\n|---|---|" + "---:|" * len(TIPOS_TEXTO))
        for hito, fila in matriz.iterrows():
            add(f"| {hito} | {self.config['hitos'][hito]['nombre']} | "
                + " | ".join(str(fila[t]) for t in TIPOS_TEXTO) + " |")

    def informe_indexacion(self, add):
        add("\n## Indexación\n")
        salida = self.salidas.get("indexar")
        if salida is None:
            add("No se reconstruyó el índice" + (" (modo muestra)." if self.muestra else "."))
            return
        inicio = salida.find("=== Informe de indexación ===")
        add("```\n" + (salida[inicio:] if inicio >= 0 else salida[-4000:]).strip() + "\n```")

    def informe_validacion(self, add, antes, despues):
        add("\n## Validación\n")
        if self.validacion is None:
            add("No hay resultados de validación de esta ejecución.")
            return
        datos = pd.read_excel(self.validacion, keep_default_na=False)   # celdas vacías -> ''
        add(f"Resultados completos: `{self.validacion.relative_to(ruta()).as_posix()}` (y el .txt con las respuestas).\n")
        add("| ID | Tipo esperado | Tipo detectado | Abstención | Fuentes citadas | Alertas | Latencia (s) | "
            "Similitud antes | Similitud después | Mejor fuente después |\n|---|---|---|---|---:|---:|---:|---:|---:|---|")
        p_antes = (antes or {}).get("preguntas", {})
        p_despues = (despues or {}).get("preguntas", {})
        for _, fila in datos.iterrows():
            a, d = p_antes.get(fila["ID"], {}), p_despues.get(fila["ID"], {})
            fuentes = sum(1 for r in str(fila["Referencias"]).splitlines() if r.startswith("["))
            alertas = len([l for l in str(fila["Alertas"]).splitlines() if l.strip()])
            add(f"| {fila['ID']} | {fila['Tipo esperado']} | {fila['Tipo detectado']} | {fila['Abstención']} | "
                f"{fuentes} | {alertas} | {fila['Latencia total (s)']:.1f} | {a.get('mejor_similitud', '—')} | "
                f"{d.get('mejor_similitud', '—')} | {d.get('fuente_mejor', '—')} |")
        add(f"\nLatencia media: {datos['Latencia total (s)'].mean():.1f} s; coste total: "
            f"{datos['Coste (USD)'].sum():.4f} USD.")

    def informe_router(self, add, antes, despues):
        add("\n## Router (interpretar): tamaño del prompt y latencia\n")
        if not antes or not despues:
            add("Falta la medición de antes o de después.")
            return
        add("| | Antes | Después |\n|---|---:|---:|")
        for clave, nombre in (("indicadores", "Indicadores"), ("ambitos", "Ámbitos"),
                              ("observaciones", "Observaciones"), ("caracteres_catalogo", "Caracteres del catálogo"),
                              ("caracteres_prompt_router", "Caracteres del prompt del router")):
            add(f"| {nombre} | {antes['catalogo'][clave]:,} | {despues['catalogo'][clave]:,} |")
        ra, rd = antes.get("router"), despues.get("router")
        if ra and rd:
            for clave, nombre in (("tokens_entrada_medios", "Tokens de entrada por llamada (media)"),
                                  ("latencia_mediana_s", "Latencia mediana (s, sin la 1.ª llamada)"),
                                  ("latencia_media_s", "Latencia media (s, sin la 1.ª llamada)"),
                                  ("latencia_primera_s", "Latencia de la 1.ª llamada (s, escribe la caché)"),
                                  ("coste_total_usd", "Coste de la medición (USD)")):
                add(f"| {nombre} | {ra.get(clave)} | {rd.get(clave)} |")
            if self.muestra:
                add("\nEn la muestra, el «después» solo mide sus preguntas; el «antes», todas.")
        else:
            add("\nSin medición del router (falta ANTHROPIC_API_KEY en alguna de las dos mediciones).")

    # ------------------------------------------------------------------ ejecución

    def ejecutar(self):
        carpeta_logs = ruta(self.config["rutas"]["logs"])
        carpeta_logs.mkdir(parents=True, exist_ok=True)
        sufijo = "_muestra" if self.muestra else ""
        self.log = carpeta_logs / f"pipeline{sufijo}_{self.inicio:%Y%m%d_%H%M}.log"
        with open(self.log, "w", encoding="utf-8") as archivo:
            sys.stdout = Registro(sys.__stdout__, archivo)
            sys.stderr = Registro(sys.__stderr__, archivo)
            try:
                print(f"Pipeline de ampliación ({'muestra' if self.muestra else 'completo'}), "
                      f"{self.inicio:%Y-%m-%d %H:%M}. Log: {self.log}")
                if not self.con_llm:
                    print("AVISO: no hay ANTHROPIC_API_KEY en el entorno: se omiten el router y la validación.")
                pasos = [("Medición de partida", self.medicion_antes, False),
                         ("Descarga de series", self.descargar_series, False),
                         ("Descarga de Wikipedia", self.descargar_wikipedia, False),
                         ("Carga de DuckDB y comprobaciones", self.cargar_duckdb, True)]
                if not self.muestra:
                    pasos.append(("Reconstrucción del índice", self.reindexar, True))
                pasos += [("Medición final", self.medicion_despues, False),
                          ("Validación", self.validar, False)]
                for nombre, funcion, critico in pasos:
                    if not self.paso(nombre, funcion, critico):
                        print(f"\nSe detiene el pipeline: ha fallado «{nombre}».")
                        break
                self.informe()
            finally:
                sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
        return 1 if self.detenido else 0


def main():
    argumentos = argparse.ArgumentParser(description="Pipeline de ampliación del corpus")
    modo = argumentos.add_mutually_exclusive_group(required=True)
    modo.add_argument("--todo", action="store_true", help="ejecución completa")
    modo.add_argument("--muestra", action="store_true",
                      help="prueba corta (pipeline.muestra de config.yaml), sin reindexar")
    args = argumentos.parse_args()
    sys.exit(Pipeline(muestra=args.muestra).ejecutar())


if __name__ == "__main__":
    main()
