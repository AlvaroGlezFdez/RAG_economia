"""Descarga de series y metadatos del Banco Mundial (API WDI v2).

Uso (desde la raíz del proyecto):
    python -m src.ingesta.descargar_banco_mundial

Guarda cada respuesta JSON tal cual en datos/series/brutos/banco_mundial/ y la
registra en datos/fuentes.csv. Se descargan:
- ambitos.json: nombres (en español) y códigos de los países y agregados.
- composicion_<AGREGADO>.json: economías que forman cada agregado.
- indicador_<CODIGO>.json: nombre y definición del indicador (en español).
- serie_<CODIGO>.json: metadatos WDI (unidad, periodicidad, método de agregación, licencia).
- datos_<CODIGO>.json: observaciones anuales de todos los ámbitos.
La definición, la unidad y el año base NO se escriben a mano: los lee cargar_series.py
de estos metadatos.

Lo que ya está descargado con la misma URL no se vuelve a pedir (al añadir países cambia la
URL de los datos y de los ámbitos, y esos sí se descargan de nuevo). Si falla un indicador
se registra el fallo y se sigue con los demás.
"""

import json
from datetime import date

from src.config import cargar_config, ruta
from src.ingesta.comun import Resumen, descargar_si_falta, registrar_fuente, relativa

INSTITUCION = "Banco Mundial (World Development Indicators)"


def leer_pagina_unica(contenido, url):
    """Comprueba que la API devolvió una lista [cabecera, registros] en una sola página."""
    datos = json.loads(contenido)
    if not isinstance(datos, list) or len(datos) < 2 or datos[1] is None:
        raise RuntimeError(f"Respuesta inesperada de la API para {url}: {str(datos)[:300]}")
    if int(datos[0]["pages"]) != 1:
        raise RuntimeError(f"La respuesta de {url} tiene varias páginas: aumenta per_page.")
    return datos[1]


def metatipos(contenido):
    """Convierte la respuesta de /sources/2/series/<id>/metadata en un diccionario."""
    variable = json.loads(contenido)["source"][0]["concept"][0]["variable"][0]
    return {m["id"]: m["value"] for m in variable["metatype"]}


def registrar_metadatos(fuente_id, destino, titulo, url, fecha, notas="", idioma="es"):
    registrar_fuente({
        "fuente_id": fuente_id, "archivo": relativa(destino), "titulo": titulo,
        "autor_institucion": INSTITUCION, "tipo": "metadatos", "formato": "JSON", "url": url,
        "fecha_descarga": fecha, "periodo_cubierto": "", "licencia": "", "en_repo": "si",
        "idioma": idioma, "notas": notas,
    })


def ejecutar(solo=None):
    """Descarga los ámbitos y los indicadores de config.yaml. `solo`: lista de códigos de
    indicador (para la prueba del pipeline); None = todos. Devuelve un Resumen."""
    config = cargar_config()
    cfg = config["series"]["banco_mundial"]
    carpeta = ruta(config["rutas"]["series_brutos"], "banco_mundial")
    base = cfg["url_api"]
    anio_fin = cfg["anio_fin"] or date.today().year
    ambitos = cfg["paises"] + cfg["agregados"]
    resumen = Resumen("Banco Mundial")

    # Sin la lista de ámbitos no se pueden interpretar los datos: si falla, no se sigue.
    print("Ámbitos (países y agregados)")
    url = f"{base}/es/country/{';'.join(ambitos)}?format=json&per_page=500"
    destino = carpeta / "ambitos.json"
    try:
        contenido, fecha, nuevo = descargar_si_falta(url, destino, tipo_esperado="json")
        leer_pagina_unica(contenido, url)
        registrar_metadatos("BM_AMBITOS", destino, "Metadatos de países y agregados", url, fecha)
    except Exception as error:
        resumen.fallo("ámbitos", error)
        return resumen.imprimir()

    print("Composición de los agregados")
    for agregado in cfg["agregados"]:
        url = f"{base}/es/region/{agregado}/country?format=json&per_page=1000"
        destino = carpeta / f"composicion_{agregado}.json"
        try:
            contenido, fecha, nuevo = descargar_si_falta(url, destino, tipo_esperado="json")
            miembros = leer_pagina_unica(contenido, url)
            registrar_metadatos(f"BM_COMPOSICION_{agregado}", destino,
                                f"Economías que forman el agregado {agregado}", url, fecha,
                                notas=f"{len(miembros)} economías")
        except Exception as error:
            resumen.fallo(f"composición de {agregado}", error)

    for codigo in cfg["indicadores"]:
        if solo is not None and codigo not in solo:
            continue
        print(f"Indicador {codigo}")
        try:
            url = f"{base}/es/indicator/{codigo}?format=json"
            destino = carpeta / f"indicador_{codigo}.json"
            contenido, fecha, nuevo = descargar_si_falta(url, destino, tipo_esperado="json")
            nombre = leer_pagina_unica(contenido, url)[0]["name"]
            registrar_metadatos(f"BM_META_IND_{codigo}", destino, f"Metadatos: {nombre}", url, fecha)

            url = f"{base}/sources/2/series/{codigo}/metadata?format=json"
            destino = carpeta / f"serie_{codigo}.json"
            contenido, fecha, nuevo = descargar_si_falta(url, destino, tipo_esperado="json")
            meta = metatipos(contenido)
            registrar_metadatos(f"BM_META_WDI_{codigo}", destino, f"Metadatos WDI: {nombre}", url,
                                fecha, idioma="en")

            url = (f"{base}/country/{';'.join(ambitos)}/indicator/{codigo}"
                   f"?format=json&per_page=20000&date={cfg['anio_inicio']}:{anio_fin}")
            destino = carpeta / f"datos_{codigo}.json"
            contenido, fecha, nuevo = descargar_si_falta(url, destino, tipo_esperado="json")
            registros = leer_pagina_unica(contenido, url)
        except Exception as error:
            resumen.fallo(codigo, error)
            continue
        anios = [int(r["date"]) for r in registros if r["value"] is not None]
        ultima_actualizacion = json.loads(contenido)[0].get("lastupdated", "")
        registrar_fuente({
            "fuente_id": f"BM_{codigo}", "archivo": relativa(destino), "titulo": nombre,
            "autor_institucion": INSTITUCION, "tipo": "serie", "formato": "JSON", "url": url,
            "fecha_descarga": fecha,
            "periodo_cubierto": f"{min(anios)}-{max(anios)}" if anios else "",
            "licencia": meta.get("License_Type", cfg["licencia_por_defecto"]), "en_repo": "si",
            "idioma": "es",
            "notas": (f"Última actualización de la API: {ultima_actualizacion}. "
                      f"Metadatos en indicador_{codigo}.json y serie_{codigo}.json"),
        })
        (resumen.nuevos if nuevo else resumen.existentes).append(codigo)
        print(f"  {len(anios)} valores no ausentes de {len(registros)} registros")
    return resumen.imprimir()


def main():
    ejecutar()


if __name__ == "__main__":
    main()
