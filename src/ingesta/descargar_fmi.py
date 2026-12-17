"""Descarga de series del Fondo Monetario Internacional (API SDMX 2.1, sin clave).

Uso (desde la raíz del proyecto):
    python -m src.ingesta.descargar_fmi

Guarda cada respuesta XML tal cual en datos/series/brutos/fmi/ y la registra en
datos/fuentes.csv:
- weo.xml: World Economic Outlook (última edición publicada en la API), los indicadores
  de config.yaml (series.fmi.weo.indicadores), todos los países, frecuencia anual. Cada
  serie país-indicador trae el atributo LATEST_ACTUAL_ANNUAL_DATA (el «Estimates Start
  After» de las tablas del WEO): cargar_series.py solo carga los años observados.
- hpd.xml: Historical Public Debt Database (deuda bruta de las administraciones públicas,
  % del PIB del ejercicio fiscal), todos los países.
- paises.xml: lista de códigos de países del FMI (CL_COUNTRY), con los nombres en
  español; da nombre a los ámbitos que no están en el Banco Mundial.
- unidades.xml: lista de códigos de unidades (CL_UNIT), para leer la unidad de cada
  indicador (p. ej. PT = Percent) de los metadatos y no escribirla a mano.

Por qué la API SDMX y no la web: www.imf.org y data.imf.org bloquean las descargas
automáticas (403, comprobado el 2026-12-16) y el antiguo archivo «WEO...all.ashx» ya no
existe (404). La API api.imf.org es la vía de descarga oficial de los datos del FMI.

Lo que ya está descargado con la misma URL no se vuelve a pedir: para cargar una edición
nueva del WEO hay que borrar weo.xml. Si falla un archivo, se registra y se sigue.
"""

import re
import xml.etree.ElementTree as ET

from src.config import cargar_config, ruta
from src.ingesta.comun import Resumen, descargar_si_falta, registrar_fuente, relativa

INSTITUCION = "Fondo Monetario Internacional"


def atributos_dataset(contenido):
    """Atributos del elemento DataSet (fecha de publicación, etc.) del XML SDMX."""
    raiz = ET.fromstring(contenido)
    dataset = next(e for e in raiz if e.tag.endswith("}DataSet"))
    return dataset.attrib


def periodo_series(contenido):
    """'aaaa-aaaa' con el primer y el último año con observación del XML SDMX."""
    anios = [int(a) for a in re.findall(rb'TIME_PERIOD="(\d{4})"', contenido)]
    return f"{min(anios)}-{max(anios)}" if anios else ""


def ejecutar(solo=None):
    """Descarga los archivos del FMI. `solo`: lista con 'WEO' y/o 'HPD' (prueba del
    pipeline); None = los dos. Las listas de códigos se descargan siempre. Devuelve un Resumen."""
    config = cargar_config()
    cfg = config["series"]["fmi"]
    carpeta = ruta(config["rutas"]["series_brutos"], "fmi")
    base = cfg["url_api"]
    resumen = Resumen("FMI")

    comun = {"autor_institucion": INSTITUCION, "licencia": cfg["licencia"], "en_repo": "si",
             "idioma": "en"}
    for nombre, lista in (("paises", "CL_COUNTRY"), ("unidades", "CL_UNIT")):
        print(f"Lista de códigos {lista}")
        url = f"{base}/codelist/IMF/{lista}"
        destino = carpeta / f"{nombre}.xml"
        try:
            _, fecha, _ = descargar_si_falta(url, destino, tipo_esperado="xml")
        except Exception as error:
            resumen.fallo(lista, error)
            continue
        registrar_fuente({**comun, "fuente_id": f"FMI_{lista}", "archivo": relativa(destino),
                          "titulo": f"Lista de códigos {lista} del FMI", "tipo": "metadatos",
                          "formato": "XML", "url": url, "fecha_descarga": fecha,
                          "periodo_cubierto": "", "idioma": "multilingüe",
                          "notas": "Nombres de los códigos en varios idiomas (se usa el español)"})

    pedidos = {
        "WEO": (cfg["weo"]["flujo"], f".{'+'.join(cfg['weo']['indicadores'])}.A",
                "World Economic Outlook (base de datos completa, indicadores seleccionados)"),
        "HPD": (cfg["hpd"]["flujo"], "..A", "Historical Public Debt Database"),
    }
    for clave, (flujo, filtro, titulo) in pedidos.items():
        if solo is not None and clave not in solo:
            continue
        print(f"Base de datos {clave}")
        url = f"{base}/data/{flujo}/{filtro}?dimensionAtObservation=TIME_PERIOD&detail=full"
        destino = carpeta / f"{clave.lower()}.xml"
        try:
            contenido, fecha, nuevo = descargar_si_falta(url, destino, tipo_esperado="xml")
            atributos = atributos_dataset(contenido)
            periodo = periodo_series(contenido)
        except Exception as error:
            resumen.fallo(clave, error)
            continue
        publicacion = atributos.get("PUBLICATION_DATE", "sin fecha")[:10]
        agencia, identificador = flujo.split(",")
        notas = (f"Dataflow {flujo} de la API SDMX del FMI, publicado el {publicacion}; "
                 f"descripción en {base}/dataflow/{agencia}/{identificador}")
        if atributos.get("SHORT_SOURCE_CITATION"):
            notas += f". Cita recomendada por el FMI: {atributos['SHORT_SOURCE_CITATION']}"
        if clave == "WEO":
            notas += (". El periodo incluye proyecciones; cargar_series.py solo carga los años "
                      "hasta LATEST_ACTUAL_ANNUAL_DATA de cada serie (datos observados)")
        registrar_fuente({**comun, "fuente_id": f"FMI_{clave}", "archivo": relativa(destino),
                          "titulo": f"{titulo}, edición publicada el {publicacion}",
                          "tipo": "serie", "formato": "XML (SDMX 2.1)", "url": url,
                          "fecha_descarga": fecha, "periodo_cubierto": periodo, "notas": notas})
        (resumen.nuevos if nuevo else resumen.existentes).append(clave)
    return resumen.imprimir()


def main():
    ejecutar()


if __name__ == "__main__":
    main()
