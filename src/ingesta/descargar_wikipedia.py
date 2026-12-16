"""Descarga de artículos de Wikipedia en español como texto plano.

Uso (desde la raíz del proyecto):
    python -m src.ingesta.descargar_wikipedia                 # descarga y limpia
    python -m src.ingesta.descargar_wikipedia --sin-descarga  # solo vuelve a limpiar

Por cada artículo de config.yaml (documentos.wikipedia.articulos):
1. Pide a la API de MediaWiki el texto plano (extensión TextExtracts) y el número de
   revisión, y guarda la respuesta JSON tal cual en datos/documentos/brutos/wikipedia/.
2. Elimina las secciones sin contenido útil (Referencias, Bibliografía, Enlaces
   externos, Véase también...) y las secciones vacías, y guarda el resultado como TXT
   en datos/documentos/txt/wikipedia/.
3. Lo registra en datos/fuentes.csv con el enlace permanente a esa revisión, de modo
   que el texto citado se pueda consultar exactamente como se descargó.
"""

import argparse
import json
import re
import time
import unicodedata
from urllib.parse import quote, urlencode

from src.config import cargar_config, ruta
from src.ingesta.comun import descargar, hoy, periodo_de_hitos, registrar_fuente, relativa

# Encabezado de sección en el texto plano de TextExtracts: "== Título ==", "=== Subtítulo ===".
ENCABEZADO = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$")


def nombre_archivo(titulo):
    """'Crisis del petróleo de 1973' -> 'crisis_del_petroleo_de_1973' (sin tildes ni espacios)."""
    sin_tildes = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", sin_tildes.lower()).strip("_")


def limpiar(texto, excluidas):
    """Quita las secciones excluidas (con sus subsecciones) y las secciones vacías."""
    excluidas = {e.casefold() for e in excluidas}
    bloques = []          # [nivel, encabezado, líneas]; el bloque 0 es la introducción
    actual = [0, None, []]
    for linea in texto.splitlines():
        encontrado = ENCABEZADO.match(linea)
        if encontrado:
            bloques.append(actual)
            actual = [len(encontrado.group(1)), encontrado.group(2), []]
        else:
            actual[2].append(linea)
    bloques.append(actual)

    resultado, nivel_excluido = [], None
    for nivel, encabezado, lineas in bloques:
        if nivel_excluido is not None and nivel > nivel_excluido:
            continue      # subsección de una sección excluida
        nivel_excluido = None
        if encabezado and encabezado.casefold() in excluidas:
            nivel_excluido = nivel
            continue
        resultado.append((nivel, encabezado, "\n".join(lineas).strip()))

    # Una sección sin texto solo se conserva si alguna subsección suya tiene contenido.
    partes = []
    for i, (nivel, encabezado, cuerpo) in enumerate(resultado):
        subseccion_con_texto = False
        for n, _, c in resultado[i + 1:]:
            if n <= nivel:
                break             # fin de la sección actual
            if c:
                subseccion_con_texto = True
                break
        if encabezado and not cuerpo and not subseccion_con_texto:
            continue
        if encabezado:
            partes.append(f"{'#' * (nivel - 1)} {encabezado}")
        if cuerpo:
            partes.append(cuerpo)
    return re.sub(r"\n{3,}", "\n\n", "\n\n".join(partes)).strip() + "\n"


def main():
    config = cargar_config()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sin-descarga", action="store_true",
                        help="Regenera los TXT desde los JSON ya guardados, sin llamar a la API "
                             "ni tocar fuentes.csv (útil al cambiar la limpieza).")
    args = parser.parse_args()

    cfg = config["documentos"]["wikipedia"]
    carpeta_brutos = ruta(config["rutas"]["documentos_brutos"], "wikipedia")
    carpeta_txt = ruta(config["rutas"]["wikipedia_txt"])
    carpeta_txt.mkdir(parents=True, exist_ok=True)
    fecha = hoy()

    for numero, articulo in enumerate(cfg["articulos"]):
        titulo, hitos = articulo["titulo"], articulo["hitos"]
        print(f"{titulo}")
        nombre = nombre_archivo(titulo)
        bruto = carpeta_brutos / f"{nombre}.json"
        if args.sin_descarga:
            contenido = bruto.read_bytes()
        else:
            if numero:
                time.sleep(cfg["pausa_segundos"])   # la API limita las peticiones seguidas
            parametros = {
                "action": "query", "format": "json", "formatversion": 2, "redirects": 1,
                "prop": "extracts|revisions", "explaintext": 1, "exsectionformat": "wiki",
                "rvprop": "ids|timestamp", "titles": titulo,
            }
            url_api = f"{cfg['url_api']}?{urlencode(parametros)}"
            contenido = descargar(url_api, bruto, user_agent=cfg["user_agent"])

        pagina = json.loads(contenido)["query"]["pages"][0]
        if pagina.get("missing") or pagina["title"] != titulo:
            raise RuntimeError(f"La API no devolvió el artículo exacto '{titulo}': {pagina.get('title')}")
        revision = pagina["revisions"][0]
        texto = limpiar(pagina["extract"], cfg["secciones_excluidas"])

        destino = carpeta_txt / f"{nombre}.txt"
        destino.write_text(f"{titulo}\n\n{texto}", encoding="utf-8")
        print(f"  {len(texto.split()):,} palabras tras la limpieza -> {relativa(destino)}")

        if args.sin_descarga:
            continue          # el inventario ya refleja la descarga original
        registrar_fuente({
            "fuente_id": f"WIKI_{nombre.upper()}",
            "archivo": relativa(destino),
            "titulo": titulo,
            "autor_institucion": "Colaboradores de Wikipedia en español",
            "tipo": "secundaria",
            "formato": "TXT",
            "url": cfg["url_articulo"].format(titulo=quote(titulo.replace(" ", "_")),
                                              revision=revision["revid"]),
            "fecha_descarga": fecha,
            "periodo_cubierto": periodo_de_hitos(hitos),
            "licencia": cfg["licencia"],
            "en_repo": "si",
            "idioma": "es",
            "notas": (f"Hitos: {', '.join(hitos)}. Revisión {revision['revid']} del "
                      f"{revision['timestamp']}. Respuesta de la API en "
                      f"{relativa(carpeta_brutos / f'{nombre}.json')}"),
        })


if __name__ == "__main__":
    main()
