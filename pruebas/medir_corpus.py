"""Mide el corpus y el router sin generar respuestas (antes y después de una ampliación).

Uso (desde la raíz del proyecto, con ANTHROPIC_API_KEY definida):
    python -m pruebas.medir_corpus --salida pruebas/resultados/medicion_antes.json
    python -m pruebas.medir_corpus --salida x.json V18 V22     # solo algunas preguntas
    python -m pruebas.medir_corpus --salida x.json --sin-llm   # solo similitudes (sin coste)

Por cada pregunta de validación guarda:
- la mejor similitud del índice con la pregunta tal cual y la fuente de esa evidencia. Se
  busca sin el router (sin LLM) para que la cifra dependa solo del índice y sea comparable
  antes y después;
- la latencia, los tokens de entrada (incluidos los leídos de la caché) y el tipo que
  decide interpretar(), cuyo prompt de sistema lleva el catálogo de DuckDB.
Además guarda el tamaño del catálogo (indicadores, ámbitos, observaciones por fuente) y
del prompt del router en caracteres, y la lista de documentos de texto de fuentes.csv: es
la «foto» con la que src/pipeline.py compara el antes y el después. La primera llamada al router escribe la caché del prompt y
suele ser más lenta: se guarda aparte y no entra en la mediana.
"""

import argparse
import json
import statistics
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.config import cargar_config, ruta
from src.generacion.interpretar import interpretar, prompt_sistema, texto_catalogo
from src.ingesta.cobertura import TIPOS_TEXTO
from src.recuperacion.buscar import Buscador
from src.recuperacion.consulta_numerica import abrir_base, catalogo


def medir(ids=None, usar_llm=True):
    config = cargar_config()
    preguntas = pd.read_csv(ruta(config["rutas"]["preguntas_validacion"]), dtype=str).fillna("")
    if ids:
        preguntas = preguntas[preguntas["id"].isin(ids)]

    cat = catalogo()
    with abrir_base() as con:
        por_fuente = dict(con.execute("SELECT fuente_id, count(*) FROM observaciones GROUP BY 1 "
                                      "ORDER BY 1").fetchall())
        indicadores = dict(con.execute("SELECT fuente_id, count(*) FROM indicadores GROUP BY 1 "
                                       "ORDER BY 1").fetchall())
    fuentes = pd.read_csv(ruta(config["rutas"]["inventario_fuentes"]), dtype=str).fillna("")
    resultado = {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "catalogo": {"indicadores": len(cat["indicadores"]), "ambitos": len(cat["ambitos"]),
                     "observaciones": sum(por_fuente.values()),
                     "caracteres_catalogo": len(texto_catalogo()),
                     "caracteres_prompt_router": len(prompt_sistema())},
        "observaciones_por_fuente": por_fuente,
        "indicadores_por_fuente": indicadores,
        "fuentes_texto": sorted(fuentes.loc[fuentes["tipo"].isin(TIPOS_TEXTO), "fuente_id"]),
        "preguntas": {},
    }

    buscador = Buscador()
    for numero, p in enumerate(preguntas.itertuples()):
        busqueda = buscador.buscar(p.pregunta, usar_llm=False)
        mejor = busqueda.evidencias[0] if busqueda.evidencias else None
        fila = {"pregunta": p.pregunta, "tipo_esperado": p.tipo,
                "mejor_similitud": round(busqueda.mejor_similitud, 4),
                "fuente_mejor": mejor.fuente_id if mejor else ""}
        if usar_llm:
            interpretacion = interpretar(p.pregunta)
            fila |= {"latencia_interpretar_s": round(interpretacion.latencia_s, 3),
                     "tokens_entrada": interpretacion.tokens.get("entrada", 0),
                     "coste_usd": round(interpretacion.tokens.get("coste_usd", 0.0), 6),
                     "tipo_router": interpretacion.tipo, "origen_router": interpretacion.origen,
                     "primera_llamada": numero == 0}
        resultado["preguntas"][p.id] = fila
        print(f"{p.id}: similitud {fila['mejor_similitud']:.3f} ({fila['fuente_mejor']})"
              + (f", interpretar {fila['latencia_interpretar_s']:.2f} s, {fila['tokens_entrada']} "
                 f"tokens, {fila['tipo_router']}" if usar_llm else ""), flush=True)

    if usar_llm:
        filas = [f for f in resultado["preguntas"].values() if f["origen_router"] == "llm"]
        sin_primera = [f["latencia_interpretar_s"] for f in filas if not f["primera_llamada"]]
        resultado["router"] = {
            "llamadas_correctas": len(filas), "llamadas": len(resultado["preguntas"]),
            "latencia_mediana_s": round(statistics.median(sin_primera), 3) if sin_primera else None,
            "latencia_media_s": round(statistics.mean(sin_primera), 3) if sin_primera else None,
            "latencia_primera_s": next((f["latencia_interpretar_s"] for f in filas if f["primera_llamada"]), None),
            "tokens_entrada_medios": round(statistics.mean(f["tokens_entrada"] for f in filas)) if filas else None,
            "coste_total_usd": round(sum(f["coste_usd"] for f in filas), 5),
        }
        print(f"Router: {resultado['router']}")
    return resultado


def main():
    argumentos = argparse.ArgumentParser(description="Medición del corpus y del router")
    argumentos.add_argument("ids", nargs="*", help="ID de las preguntas (por defecto, todas)")
    argumentos.add_argument("--salida", required=True, help="archivo JSON de salida")
    argumentos.add_argument("--sin-llm", action="store_true", help="solo similitudes, sin llamar al router")
    args = argumentos.parse_args()
    resultado = medir(args.ids, usar_llm=not args.sin_llm)
    salida = Path(args.salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Medición guardada en {salida}")


if __name__ == "__main__":
    main()
