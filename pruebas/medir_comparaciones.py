"""Mide dónde se va el tiempo en las preguntas que comparan varios elementos (V03, V12…).

Ejecuta cada pregunta varias veces con el asistente completo y, para cada ejecución, lee en
el registro de auditoría (logs/llm_*.jsonl, por el id de la pregunta) las llamadas al LLM:
tokens de entrada, de salida y de razonamiento, latencia y si hubo reintento del verificador.
Guarda las respuestas completas para revisar la calidad a mano.

Uso (desde la raíz del proyecto, con ANTHROPIC_API_KEY):
    python -m pruebas.medir_comparaciones                         # V03 y V12, 3 veces cada una
    python -m pruebas.medir_comparaciones V03 --repeticiones 5
    python -m pruebas.medir_comparaciones --cambiar llm.razonamiento_comparar=desactivado --etiqueta sin_razonamiento

--cambiar clave=valor modifica config.yaml solo en esta ejecución (se puede repetir).
Salida: pruebas/resultados/comparaciones_<etiqueta>.json y .txt.
"""

import argparse
import json
from statistics import mean, median

import pandas as pd
import yaml

from src.app.asistente import Asistente
from src.app.consola import formatear
from src.config import cargar_config, ruta


def llamadas_de(id_pregunta):
    """Llamadas al LLM de una pregunta, leídas del registro de auditoría."""
    carpeta = ruta(cargar_config()["rutas"]["logs"])
    llamadas = []
    for archivo in sorted(carpeta.glob("llm_*.jsonl"))[-2:]:
        with open(archivo, encoding="utf-8") as f:
            llamadas += [e for e in map(json.loads, f) if e.get("id_pregunta") == id_pregunta]
    return llamadas


def cambiar_config(config, cambios):
    for cambio in cambios:
        clave, valor = cambio.split("=", 1)
        destino = config
        *ruta_clave, ultima = clave.split(".")
        for parte in ruta_clave:
            destino = destino[parte]
        if ultima not in destino:
            raise SystemExit(f"La clave {clave} no existe en config.yaml")
        destino[ultima] = yaml.safe_load(valor)    # «8» -> 8, «true» -> True, «low» -> 'low'


def main():
    argumentos = argparse.ArgumentParser(description="Latencia de las comparaciones")
    argumentos.add_argument("ids", nargs="*", default=["V03", "V12"])
    argumentos.add_argument("--repeticiones", type=int, default=3)
    argumentos.add_argument("--cambiar", action="append", default=[], metavar="CLAVE=VALOR")
    argumentos.add_argument("--etiqueta", default="actual")
    args = argumentos.parse_args()

    config = cargar_config()              # cargar_config() devuelve siempre este mismo dict
    cambiar_config(config, args.cambiar)
    preguntas = pd.read_csv(ruta(config["rutas"]["preguntas_validacion"]), dtype=str).set_index("id")
    asistente = Asistente()

    filas, textos = [], []
    for id_ in args.ids:
        for n in range(1, args.repeticiones + 1):
            r = asistente.responder(preguntas.loc[id_, "pregunta"])
            redaccion = [e for e in llamadas_de(r.id) if e["proposito"] in ("generar", "comparar")]
            fila = {
                "id": id_, "ejecucion": n, "total_s": round(r.latencias["total"], 2),
                "interpretar_s": round(r.latencias["interpretar"], 2), "buscar_s": round(r.latencias["buscar"], 2),
                "redactar_s": round(r.latencias.get("redactar", 0), 2),
                "verificar_s": round(r.latencias.get("verificar", 0), 2),
                "llamadas_redaccion": len(redaccion), "reintentos": r.reintentos,
                "evidencias_texto": len(r.evidencias), "series": len(r.resultados),
                "tokens_entrada": sum(e.get("tokens_entrada") or 0 for e in redaccion),
                "tokens_salida": sum(e.get("tokens_salida") or 0 for e in redaccion),
                "tokens_razonamiento": sum(e.get("tokens_razonamiento") or 0 for e in redaccion),
                "palabras": len(r.texto.split()), "fuentes_citadas": len(r.fuentes), "alertas": len(r.alertas),
                "abstencion": r.abstencion, "id_auditoria": r.id,
            }
            filas.append(fila)
            textos.append(f"{id_} · ejecución {n}\n{formatear(r)}\n")
            print(f"{id_} #{n}: {fila['total_s']} s (redactar {fila['redactar_s']}, verificar {fila['verificar_s']}), "
                  f"salida {fila['tokens_salida']} (razonamiento {fila['tokens_razonamiento']}), "
                  f"{fila['palabras']} palabras, {fila['fuentes_citadas']} fuentes, {r.reintentos} reintentos",
                  flush=True)

    tabla = pd.DataFrame(filas)
    print("\nResumen por pregunta (media; total también en mediana y máximo):")
    for id_, grupo in tabla.groupby("id"):
        print(f"  {id_}: total {mean(grupo.total_s):.1f} s (mediana {median(grupo.total_s):.1f}, máx. "
              f"{max(grupo.total_s):.1f}) | redactar {mean(grupo.redactar_s):.1f} s | verificar "
              f"{mean(grupo.verificar_s):.1f} s | salida {mean(grupo.tokens_salida):.0f} tokens "
              f"(razonamiento {mean(grupo.tokens_razonamiento):.0f}) | {mean(grupo.palabras):.0f} palabras | "
              f"reintentos {grupo.reintentos.sum()}/{len(grupo)}")
    carpeta = ruta(config["rutas"]["resultados_validacion"])
    base = carpeta / f"comparaciones_{args.etiqueta}"
    base.with_suffix(".json").write_text(json.dumps({"cambios": args.cambiar, "filas": filas}, ensure_ascii=False,
                                                    indent=1), encoding="utf-8")
    base.with_suffix(".txt").write_text("\n".join(textos), encoding="utf-8")
    print(f"Guardado: {base}.json y .txt")


if __name__ == "__main__":
    main()
