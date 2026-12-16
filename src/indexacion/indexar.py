"""Construcción del índice vectorial (ChromaDB) a partir de los fragmentos.

Uso (desde la raíz del proyecto):
    python -m src.indexacion.indexar             # crea el índice si no existe
    python -m src.indexacion.indexar --rebuild   # lo borra y lo reconstruye

Pasos: trocea el corpus (trocear.py), guarda los fragmentos en
datos/procesados/fragmentos.jsonl, calcula los embeddings con el modelo de config.yaml
(vectores normalizados) y los guarda en una colección persistente de ChromaDB en indice/,
con espacio coseno. En la colección se guarda el texto limpio del fragmento; la cabecera
de contexto, que solo se usó para el embedding, va en los metadatos.

cargar_indice() es la función que debe usar la aplicación para abrir el índice: no se
conecta a internet y falla con un mensaje claro si el modelo de config.yaml no es el
mismo con el que se construyó el índice.
"""

import argparse
import sys
import time
from datetime import datetime

import chromadb
import pandas as pd

from src.config import cargar_config, ruta
from src.indexacion.trocear import (cargar_modelo, contar_lote, generar_fragmentos,
                                    guardar_fragmentos, texto_para_embedding)

# Campos de cada fragmento que se guardan como metadatos en ChromaDB.
METADATOS = ["fuente_id", "titulo", "autor_institucion", "tipo", "anio", "hitos", "idioma",
             "pagina", "seccion", "url", "fecha_descarga", "n_tokens", "cabecera"]


def abrir_cliente():
    return chromadb.PersistentClient(path=str(ruta(cargar_config()["rutas"]["indice_chroma"])))


def buscar_coleccion(cliente, nombre):
    """La colección `nombre`, o None si no existe."""
    if nombre not in [c.name for c in cliente.list_collections()]:
        return None
    # embedding_function=None: los vectores los calcula siempre nuestro modelo.
    return cliente.get_collection(nombre, embedding_function=None)


def cargar_indice():
    """Abre el índice para consultarlo: devuelve (colección, modelo).

    No se conecta a internet: el modelo se carga de la caché local. Falla si el índice
    no existe o si se construyó con otro modelo o con otro prefijo de pasaje, porque
    los vectores de la pregunta y los del índice no serían comparables.
    """
    config = cargar_config()
    nombre = config["indice"]["coleccion"]
    coleccion = buscar_coleccion(abrir_cliente(), nombre)
    if coleccion is None:
        raise RuntimeError(f"No existe el índice '{nombre}' en {config['rutas']['indice_chroma']}/. "
                           "Constrúyelo con: python -m src.indexacion.indexar")
    meta = coleccion.metadata or {}
    esperado = {"modelo": config["embeddings"]["modelo"],
                "prefijo_pasaje": config["embeddings"]["prefijo_pasaje"]}
    distintos = {k: (meta.get(k), v) for k, v in esperado.items() if meta.get(k) != v}
    if distintos:
        detalle = "; ".join(f"{k}: índice = {i!r}, config.yaml = {c!r}" for k, (i, c) in distintos.items())
        raise RuntimeError(f"El índice no corresponde a la configuración actual ({detalle}). "
                           "Reconstrúyelo con: python -m src.indexacion.indexar --rebuild")
    return coleccion, cargar_modelo(solo_local=True)


def metadatos_fragmento(fragmento):
    """ChromaDB no admite valores nulos: los campos vacíos (p. ej. la página de un TXT) se omiten."""
    return {k: fragmento[k] for k in METADATOS if fragmento[k] is not None}


def informe(fragmentos, limite, cabecera_tokens, tiempos):
    datos = pd.DataFrame(fragmentos)
    tokens = datos["n_tokens"]
    print("\n=== Informe de indexación ===")
    print(f"Fragmentos: {len(datos):,}")
    print(f"Tokens por fragmento (con prefijo, cabecera y tokens especiales; límite del modelo "
          f"{limite}): media {tokens.mean():.1f}, percentil 95 {tokens.quantile(0.95):.0f}, "
          f"máximo {tokens.max()}, en el límite o por encima: {(tokens >= limite).sum()}")
    print(f"Tokens fijos por fragmento (prefijo + cabecera + especiales): media "
          f"{pd.Series(cabecera_tokens).mean():.1f}, máximo {max(cabecera_tokens)}")
    palabras = datos["texto"].str.split().str.len()
    print(f"Palabras de texto por fragmento (sin cabecera): media {palabras.mean():.1f}, "
          f"mínimo {palabras.min()}, máximo {palabras.max()}")

    print("\nFragmentos por tipo de fuente")
    por_tipo = datos.groupby("tipo").agg(fuentes=("fuente_id", "nunique"), fragmentos=("texto", "size"),
                                          tokens_medios=("n_tokens", "mean"))
    print(por_tipo.round(1).to_string())

    print("\nFragmentos por fuente")
    por_fuente = (datos.groupby(["fuente_id", "tipo"])
                  .agg(fragmentos=("texto", "size"), tokens_medios=("n_tokens", "mean"),
                       maximo=("n_tokens", "max"))
                  .reset_index().sort_values(["tipo", "fuente_id"]))
    print(por_fuente.round(1).to_string(index=False))

    print("\nFragmentos por hito (un fragmento con varios hitos cuenta en cada uno)")
    por_hito = datos.assign(hito=datos["hitos"].str.split(", ")).explode("hito")
    tabla = pd.crosstab(por_hito["hito"], por_hito["tipo"], margins=True, margins_name="total")
    print(tabla.to_string())

    print("\nTiempos")
    for paso, segundos in tiempos.items():
        print(f"  {paso}: {segundos:.1f} s")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true",
                        help="Borra el índice existente y lo vuelve a construir.")
    args = parser.parse_args()

    config = cargar_config()
    cfg_emb = config["embeddings"]
    nombre = config["indice"]["coleccion"]
    cliente = abrir_cliente()
    existente = buscar_coleccion(cliente, nombre)
    if existente is not None and not args.rebuild:
        meta = existente.metadata or {}
        print(f"El índice '{nombre}' ya existe ({existente.count():,} fragmentos, modelo "
              f"{meta.get('modelo')}, creado el {meta.get('fecha')}). No se modifica: usa "
              "--rebuild para reconstruirlo.")
        return

    tiempos = {}
    inicio = time.perf_counter()
    modelo = cargar_modelo()            # en la ingesta se puede descargar si no está en caché
    limite = modelo.max_seq_length
    tiempos["carga del modelo"] = time.perf_counter() - inicio

    inicio = time.perf_counter()
    fragmentos = generar_fragmentos(modelo)
    guardar_fragmentos(fragmentos)
    tiempos["troceado"] = time.perf_counter() - inicio

    inicio = time.perf_counter()
    textos = [texto_para_embedding(f["cabecera"], f["texto"], cfg_emb["prefijo_pasaje"])
              for f in fragmentos]
    vectores = modelo.encode(textos, batch_size=cfg_emb["tamano_lote"],
                             normalize_embeddings=cfg_emb["normalizar"],
                             show_progress_bar=True, convert_to_numpy=True)
    tiempos["embeddings"] = time.perf_counter() - inicio

    inicio = time.perf_counter()
    if existente is not None:
        cliente.delete_collection(nombre)
    cfg_tro = config["troceado"]
    coleccion = cliente.create_collection(
        nombre, embedding_function=None,
        configuration={"hnsw": {"space": "cosine"}},
        metadata={
            "modelo": cfg_emb["modelo"], "max_seq_length": limite,
            "dimension": int(vectores.shape[1]), "normalizar": cfg_emb["normalizar"],
            "prefijo_pasaje": cfg_emb["prefijo_pasaje"],
            "prefijo_consulta": cfg_emb["prefijo_consulta"],
            "estrategia": cfg_tro["estrategia"],
            "solapamiento_frases": cfg_tro["solapamiento_frases"],
            "cabecera": "[título · institución · año · sección]",
            "fragmentos": len(fragmentos),
            "fecha": datetime.now().isoformat(timespec="seconds"),
        })
    lote = cliente.get_max_batch_size()
    for i in range(0, len(fragmentos), lote):
        parte = fragmentos[i:i + lote]
        coleccion.add(ids=[f["fragmento_id"] for f in parte],
                      embeddings=vectores[i:i + lote],
                      documents=[f["texto"] for f in parte],          # texto limpio, sin cabecera
                      metadatas=[metadatos_fragmento(f) for f in parte])
    tiempos["inserción en ChromaDB"] = time.perf_counter() - inicio

    if coleccion.count() != len(fragmentos):
        sys.exit(f"La colección tiene {coleccion.count()} fragmentos y se esperaban {len(fragmentos)}")
    # Tokens fijos de cada fragmento (prefijo + cabecera + especiales): lo que no queda para texto.
    cabecera_tokens = contar_lote(modelo.tokenizer,
                                  [cfg_emb["prefijo_pasaje"] + f["cabecera"] for f in fragmentos],
                                  especiales=True)
    informe(fragmentos, limite, cabecera_tokens, tiempos)
    print(f"\nÍndice guardado en {config['rutas']['indice_chroma']}/ (colección '{nombre}', "
          f"espacio coseno, {vectores.shape[1]} dimensiones)")


if __name__ == "__main__":
    main()
