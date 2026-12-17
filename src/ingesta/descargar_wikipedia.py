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

Si el JSON de un artículo ya está guardado, no se vuelve a pedir a la API (idempotencia).
Los artículos de menos de documentos.wikipedia.min_palabras palabras tras la limpieza se
descartan: no se indexan ni se registran. Si un artículo falla (título inexistente, error
de red), se registra el fallo y se sigue con los demás.
"""

import argparse
import json
import re
import time
import unicodedata
from urllib.parse import quote, urlencode

from src.config import cargar_config, ruta
from src.ingesta.comun import (Resumen, descargar, eliminar_fuente, hoy, leer_inventario, periodo_de_hitos,
                              registrar_fuente, relativa)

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


def procesar(articulo, carpeta_brutos, carpeta_txt, cfg, sin_descarga, inventario):
    """Descarga (si hace falta), limpia, filtra y registra un artículo.

    Devuelve ("nuevo" | "existente" | "descartado", detalle, se_ha_llamado_a_la_api).
    """
    titulo, hitos = articulo["titulo"], articulo["hitos"]
    nombre = nombre_archivo(titulo)
    bruto = carpeta_brutos / f"{nombre}.json"
    fila_anterior = next((f for f in inventario if f["fuente_id"] == f"WIKI_{nombre.upper()}"), None)
    llamada = False
    if sin_descarga or bruto.exists():
        contenido = bruto.read_bytes()        # idempotencia: no se vuelve a pedir
    else:
        parametros = {
            "action": "query", "format": "json", "formatversion": 2, "redirects": 1,
            "prop": "extracts|revisions", "explaintext": 1, "exsectionformat": "wiki",
            "rvprop": "ids|timestamp", "titles": titulo,
        }
        url_api = f"{cfg['url_api']}?{urlencode(parametros)}"
        contenido = descargar(url_api, bruto, user_agent=cfg["user_agent"], tipo_esperado="json")
        llamada = True

    pagina = json.loads(contenido)["query"]["pages"][0]
    if pagina.get("missing") or pagina["title"] != titulo:
        raise RuntimeError(f"La API no devolvió el artículo exacto '{titulo}': {pagina.get('title')}")
    revision = pagina["revisions"][0]
    texto = limpiar(pagina["extract"], cfg["secciones_excluidas"])
    palabras = len(texto.split())
    destino = carpeta_txt / f"{nombre}.txt"
    if palabras < cfg["min_palabras"]:
        # Demasiado corto para aportar contexto: no se indexa ni se registra (el JSON bruto
        # se conserva como prueba de lo que devolvió la API).
        destino.unlink(missing_ok=True)
        if not sin_descarga:
            eliminar_fuente(f"WIKI_{nombre.upper()}")
        return "descartado", f"{palabras} palabras tras la limpieza (mínimo {cfg['min_palabras']})", llamada

    destino.write_text(f"{titulo}\n\n{texto}", encoding="utf-8")
    print(f"  {palabras:,} palabras tras la limpieza -> {relativa(destino)}")
    if sin_descarga:
        return "existente", palabras, llamada     # el inventario ya refleja la descarga original
    registrar_fuente({
        "fuente_id": f"WIKI_{nombre.upper()}",
        "archivo": relativa(destino),
        "titulo": titulo,
        "autor_institucion": "Colaboradores de Wikipedia en español",
        "tipo": "secundaria",
        "formato": "TXT",
        "url": cfg["url_articulo"].format(titulo=quote(titulo.replace(" ", "_")),
                                          revision=revision["revid"]),
        "fecha_descarga": fila_anterior["fecha_descarga"] if fila_anterior and not llamada else hoy(),
        "periodo_cubierto": periodo_de_hitos(hitos),
        "licencia": cfg["licencia"],
        "en_repo": "si",
        "idioma": "es",
        "notas": (f"Hitos: {', '.join(hitos)}. Revisión {revision['revid']} del "
                  f"{revision['timestamp']}. Respuesta de la API en {relativa(bruto)}"),
    })
    return ("nuevo" if fila_anterior is None else "existente"), palabras, llamada


def ejecutar(solo=None, sin_descarga=False):
    """Procesa los artículos de config.yaml. `solo`: lista de títulos (prueba del pipeline);
    None = todos. Si un artículo falla, se registra y se sigue. Devuelve un Resumen."""
    config = cargar_config()
    cfg = config["documentos"]["wikipedia"]
    carpeta_brutos = ruta(config["rutas"]["documentos_brutos"], "wikipedia")
    carpeta_txt = ruta(config["rutas"]["wikipedia_txt"])
    carpeta_txt.mkdir(parents=True, exist_ok=True)
    inventario = leer_inventario()
    resumen = Resumen("Wikipedia")

    llamada_anterior = False
    for articulo in cfg["articulos"]:
        titulo = articulo["titulo"]
        if solo is not None and titulo not in solo:
            continue
        print(titulo)
        if llamada_anterior:
            time.sleep(cfg["pausa_segundos"])     # la API limita las peticiones seguidas
        try:
            estado, detalle, llamada_anterior = procesar(articulo, carpeta_brutos, carpeta_txt, cfg,
                                                         sin_descarga, inventario)
        except Exception as error:
            resumen.fallo(titulo, error)
            llamada_anterior = True
            continue
        if estado == "descartado":
            resumen.descartados.append((titulo, detalle))
            print(f"  descartado: {detalle}")
        else:
            (resumen.nuevos if estado == "nuevo" else resumen.existentes).append(titulo)
    return resumen.imprimir()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sin-descarga", action="store_true",
                        help="Regenera los TXT desde los JSON ya guardados, sin llamar a la API "
                             "ni tocar fuentes.csv (útil al cambiar la limpieza).")
    args = parser.parse_args()
    ejecutar(sin_descarga=args.sin_descarga)


if __name__ == "__main__":
    main()
