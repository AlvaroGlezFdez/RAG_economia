"""Descarga y verificación de los PDF y discursos aprobados (config.yaml: documentos.pdf
y documentos.discursos).

Uso (desde la raíz del proyecto):
    python -m src.ingesta.descargar_documentos                 # descarga, verifica y registra
    python -m src.ingesta.descargar_documentos --sin-descarga  # solo verifica y regenera los TXT

PDF:
- Se guarda el archivo completo, tal cual, en datos/documentos/pdf/.
- Se comprueba que el rango de páginas que se indexará tiene texto extraíble. El rango
  usa SIEMPRE el número de página del archivo PDF (el del visor, empezando en 1), nunca
  el número impreso; si difieren, la equivalencia está en las notas de config.yaml.
Discursos:
- El HTML original se guarda tal cual en datos/documentos/brutos/discursos/.
- Se convierte a texto y se recorta entre los marcadores `inicio` y `fin` de config.yaml
  (así se quitan menús, pies de página y notas). El TXT lleva un encabezado de metadatos
  ("clave: valor" por línea) separado del texto por una línea "---".
Todos se registran en datos/fuentes.csv. Los que no tienen licencia abierta
(en_repo: false) se guardan en local pero se listan en datos/documentos/.gitignore,
que este script genera: cualquiera puede reproducirlos desde sus URL con este script.
"""

import argparse
import logging
import sys
from html.parser import HTMLParser
from io import BytesIO

from pypdf import PdfReader

from src.config import cargar_config, ruta
from src.ingesta.comun import descargar, hoy, periodo_de_hitos, registrar_fuente, relativa, si_no

# Etiquetas HTML que separan bloques de texto (se convierten en salto de línea).
BLOQUES = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
           "blockquote", "section", "article", "table", "ul", "ol", "dd", "dt", "hr"}
IGNORADAS = {"script", "style", "noscript", "head"}

# pypdf avisa de cada número mal formado dentro de algunos PDF (p. ej. P14); no afecta al texto.
logging.getLogger("pypdf").setLevel(logging.ERROR)


class ExtractorTexto(HTMLParser):
    """Recoge el texto visible de una página HTML, con un salto de línea por bloque."""

    def __init__(self):
        super().__init__(convert_charrefs=True)   # convierte &amp;, &#8217;... en caracteres
        self.trozos, self.ignorando = [], 0

    def handle_starttag(self, etiqueta, atributos):
        if etiqueta in IGNORADAS:
            self.ignorando += 1
        elif etiqueta in BLOQUES:
            self.trozos.append("\n")

    def handle_endtag(self, etiqueta):
        if etiqueta in IGNORADAS:
            self.ignorando = max(0, self.ignorando - 1)
        elif etiqueta in BLOQUES:
            self.trozos.append("\n")

    def handle_data(self, datos):
        if not self.ignorando:
            self.trozos.append(datos)


def html_a_texto(contenido):
    """HTML (bytes) -> texto con un párrafo por línea y espacios normalizados."""
    extractor = ExtractorTexto()
    extractor.feed(contenido.decode("utf-8", errors="replace"))
    lineas = (" ".join(linea.split()) for linea in "".join(extractor.trozos).splitlines())
    return "\n".join(linea for linea in lineas if linea)


def recortar(texto, inicio, fin):
    """Devuelve el texto desde `inicio` hasta `fin`, ambos incluidos. Falla si no aparecen."""
    desde = texto.find(inicio)
    hasta = texto.find(fin, desde + 1) if desde >= 0 else -1
    if desde < 0 or hasta < 0:
        falta = "inicio" if desde < 0 else "fin"
        raise RuntimeError(f"No se encuentra el marcador de {falta} en la página descargada")
    return texto[desde:hasta + len(fin)]


def paginas_a_indexar(rango, total):
    """'17-19,231-241' -> [17, 18, 19, 231, ..., 241]; None -> todas (1..total).

    Son números de página del archivo PDF (desde 1), no números impresos.
    """
    if not rango:
        return list(range(1, total + 1))
    paginas = []
    for tramo in str(rango).split(","):
        desde, _, hasta = tramo.strip().partition("-")
        paginas += range(int(desde), int(hasta or desde) + 1)
    if max(paginas) > total:
        raise RuntimeError(f"El rango {rango} pasa de la última página del PDF ({total})")
    return paginas


def verificar_pdf(contenido, rango, min_caracteres):
    """Cuenta páginas, palabras y páginas sin texto extraíble dentro del rango a indexar."""
    if not contenido.startswith(b"%PDF"):
        raise RuntimeError("El archivo descargado no es un PDF (no empieza por %PDF)")
    lector = PdfReader(BytesIO(contenido))
    paginas = paginas_a_indexar(rango, len(lector.pages))
    palabras, sin_texto = 0, []
    for numero in paginas:
        texto = lector.pages[numero - 1].extract_text() or ""
        palabras += len(texto.split())
        if len(texto.strip()) < min_caracteres:
            sin_texto.append(numero)
    return {"total": len(lector.pages), "paginas": paginas, "palabras": palabras,
            "sin_texto": sin_texto}


def procesar_pdf(doc, cfg, carpeta, fecha, sin_descarga):
    destino = carpeta / doc["archivo"]
    contenido = destino.read_bytes() if sin_descarga else descargar(doc["url"], destino)
    info = verificar_pdf(contenido, doc["paginas"], cfg["min_caracteres_pagina"])
    rango = doc["paginas"] or f"1-{info['total']}"
    if not sin_descarga:
        registrar_fuente({
            "fuente_id": doc["id"], "archivo": relativa(destino), "titulo": doc["titulo"],
            "autor_institucion": doc["autor_institucion"], "tipo": doc["tipo"],
            "formato": "PDF", "url": doc["url"], "fecha_descarga": fecha,
            "periodo_cubierto": periodo_de_hitos(doc["hitos"]), "licencia": doc["licencia"],
            "en_repo": si_no(doc["en_repo"]), "idioma": doc["idioma"],
            "notas": (f"Hitos: {', '.join(doc['hitos'])}. Año: {doc['anio'] or 's. f.'}. "
                      f"Idioma: {doc['idioma']}. Páginas indexadas (del archivo PDF): {rango} "
                      f"de {info['total']}; {info['palabras']:,} palabras en el rango. "
                      f"{doc['notas']}").strip(),
        })
    return {"id": doc["id"], "rango": rango, "total": info["total"],
            "paginas": len(info["paginas"]), "palabras": info["palabras"],
            "sin_texto": info["sin_texto"], "en_repo": doc["en_repo"]}


def procesar_discurso(doc, carpeta_brutos, carpeta_txt, fecha, sin_descarga):
    bruto = carpeta_brutos / doc["archivo"].replace(".txt", ".html")
    contenido = bruto.read_bytes() if sin_descarga else descargar(doc["url"], bruto)
    texto = recortar(html_a_texto(contenido), doc["inicio"], doc["fin"])
    palabras = len(texto.split())

    encabezado = {
        "id": doc["id"], "titulo": doc["titulo"], "autor": doc["autor"], "fecha": doc["fecha"],
        "lugar": doc["lugar"], "hitos": ", ".join(doc["hitos"]), "idioma": doc["idioma"],
        "fuente": doc["institucion_fuente"], "url": doc["url"], "licencia": doc["licencia"],
    }
    destino = carpeta_txt / doc["archivo"]
    destino.write_text("\n".join(f"{c}: {v}" for c, v in encabezado.items())
                       + f"\n---\n{texto}\n", encoding="utf-8")
    if not sin_descarga:
        registrar_fuente({
            "fuente_id": doc["id"], "archivo": relativa(destino),
            "titulo": doc["titulo"], "autor_institucion": doc["autor"], "tipo": "primaria",
            "formato": "TXT", "url": doc["url"], "fecha_descarga": fecha,
            "periodo_cubierto": doc["fecha"][:4], "licencia": doc["licencia"],
            "en_repo": si_no(doc["en_repo"]), "idioma": doc["idioma"],
            "notas": (f"Hitos: {', '.join(doc['hitos'])}. Fecha: {doc['fecha']}. "
                      f"Lugar: {doc['lugar']}. Fuente: {doc['institucion_fuente']}. "
                      f"{palabras:,} palabras. HTML original en {relativa(bruto)}. "
                      f"{doc['notas']}").strip(),
        })
    return {"id": doc["id"], "palabras": palabras, "bruto": bruto, "destino": destino,
            "en_repo": doc["en_repo"]}


def escribir_gitignore(rutas_fuera):
    """Lista en datos/documentos/.gitignore los archivos sin licencia abierta."""
    carpeta = ruta(cargar_config()["rutas"]["documentos_pdf"]).parent
    lineas = sorted(p.relative_to(carpeta).as_posix() for p in rutas_fuera)
    (carpeta / ".gitignore").write_text(
        "# Generado por src/ingesta/descargar_documentos.py: documentos sin licencia abierta\n"
        "# (en_repo: false en config.yaml). Se reproducen con ese script desde sus URL.\n"
        + "".join(f"{linea}\n" for linea in lineas), encoding="utf-8")
    return lineas


def main():
    config = cargar_config()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sin-descarga", action="store_true",
                        help="Usa los archivos ya guardados: verifica y regenera los TXT sin "
                             "llamar a internet ni tocar fuentes.csv.")
    args = parser.parse_args()

    fecha = hoy()
    cfg_pdf = config["documentos"]["pdf"]
    carpeta_pdf = ruta(config["rutas"]["documentos_pdf"])
    carpeta_brutos = ruta(config["rutas"]["documentos_brutos"], "discursos")
    carpeta_txt = ruta(config["rutas"]["discursos_txt"])
    carpeta_txt.mkdir(parents=True, exist_ok=True)

    fallos, pdfs, discursos = [], [], []
    for doc in cfg_pdf["documentos"]:
        print(f"{doc['id']} {doc['archivo']}")
        try:
            pdfs.append(procesar_pdf(doc, cfg_pdf, carpeta_pdf, fecha, args.sin_descarga))
        except Exception as error:   # se informa al final y no se registra
            fallos.append(f"{doc['id']}: {error}")
    for doc in config["documentos"]["discursos"]["documentos"]:
        print(f"{doc['id']} {doc['archivo']}")
        try:
            discursos.append(procesar_discurso(doc, carpeta_brutos, carpeta_txt, fecha,
                                               args.sin_descarga))
        except Exception as error:
            fallos.append(f"{doc['id']}: {error}")

    print("\nPDF (páginas del archivo PDF, desde 1)")
    print(f"{'id':4} {'rango':>14} {'págs':>5} {'palabras':>9} {'sin texto':>9}  repo")
    for p in pdfs:
        print(f"{p['id']:4} {p['rango']:>14} {p['paginas']:>5} {p['palabras']:>9,} "
              f"{len(p['sin_texto']):>9}  {si_no(p['en_repo'])}"
              + (f"   páginas sin texto: {p['sin_texto']}" if p["sin_texto"] else ""))
    print("\nDiscursos")
    for d in discursos:
        print(f"{d['id']:4} {d['palabras']:>7,} palabras  repo {si_no(d['en_repo'])}  "
              f"{relativa(d['destino'])}")

    fuera = [carpeta_pdf / d["archivo"] for d in cfg_pdf["documentos"] if not d["en_repo"]]
    fuera += [x for d in discursos if not d["en_repo"] for x in (d["bruto"], d["destino"])]
    print(f"\n.gitignore de documentos: {escribir_gitignore(fuera)}")

    if fallos:
        print("\nFALLOS:\n  " + "\n  ".join(fallos))
        sys.exit(1)


if __name__ == "__main__":
    main()
