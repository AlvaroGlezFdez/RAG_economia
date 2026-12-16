"""Prueba de búsqueda sobre el índice vectorial.

Uso (desde la raíz del proyecto, con el índice ya construido):
    python -m src.indexacion.probar_indice

Busca el Top-k (pruebas_indice.top_k) de las preguntas de pruebas/preguntas_validacion.csv
indicadas en pruebas_indice.preguntas. Para cada resultado imprime la similitud coseno,
la cita (título y página o sección) y las primeras 25 palabras del fragmento, y mide el
tiempo de cada búsqueda: embedding de la pregunta + consulta a ChromaDB. No se conecta
a internet.
"""

import time

import pandas as pd

from src.config import cargar_config, ruta
from src.indexacion.indexar import cargar_indice
from src.recuperacion.buscar import cita

PALABRAS_MUESTRA = 25


def buscar(coleccion, modelo, pregunta, top_k, prefijo):
    """Embedding de la pregunta (normalizado, como los del índice) y consulta a ChromaDB."""
    vector = modelo.encode([prefijo + pregunta], normalize_embeddings=True, convert_to_numpy=True)
    return coleccion.query(query_embeddings=vector, n_results=top_k,
                           include=["documents", "metadatas", "distances"])


def main():
    config = cargar_config()
    cfg = config["pruebas_indice"]
    prefijo = config["embeddings"]["prefijo_consulta"]

    inicio = time.perf_counter()
    coleccion, modelo = cargar_indice()
    print(f"Índice: {coleccion.count():,} fragmentos, modelo {coleccion.metadata['modelo']} "
          f"(carga: {time.perf_counter() - inicio:.1f} s)")
    # La primera llamada al modelo inicializa recursos internos; no se cuenta en las búsquedas.
    inicio = time.perf_counter()
    buscar(coleccion, modelo, "calentamiento", 1, prefijo)
    print(f"Primera búsqueda de calentamiento (no se cuenta): {1000 * (time.perf_counter() - inicio):.0f} ms")

    preguntas = pd.read_csv(ruta(config["rutas"]["preguntas_validacion"]), dtype=str).set_index("id")
    tiempos = []
    for pid in cfg["preguntas"]:
        fila = preguntas.loc[pid]
        inicio = time.perf_counter()
        resultado = buscar(coleccion, modelo, fila["pregunta"], cfg["top_k"], prefijo)
        tiempos.append(time.perf_counter() - inicio)
        print(f"\n{pid} ({fila['tipo']}): {fila['pregunta']}   [{1000 * tiempos[-1]:.0f} ms]")
        for puesto, (texto, meta, distancia) in enumerate(zip(
                resultado["documents"][0], resultado["metadatas"][0], resultado["distances"][0]), 1):
            palabras = texto.split()
            muestra = " ".join(palabras[:PALABRAS_MUESTRA]) + (" …" if len(palabras) > PALABRAS_MUESTRA else "")
            # ChromaDB en espacio coseno devuelve la distancia 1 - similitud.
            print(f"  {puesto}. sim {1 - distancia:.3f}  {cita(meta)}\n     {muestra}")

    serie = pd.Series(tiempos) * 1000
    print(f"\nTiempo por búsqueda (embedding + consulta): media {serie.mean():.0f} ms, "
          f"mínimo {serie.min():.0f} ms, máximo {serie.max():.0f} ms")


if __name__ == "__main__":
    main()
