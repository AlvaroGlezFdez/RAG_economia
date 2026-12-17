"""Descarga de series de FRED (Reserva Federal de San Luis), sin clave de API.

Uso (desde la raíz del proyecto):
    python -m src.ingesta.descargar_fred

Por cada serie guarda tal cual, en datos/series/brutos/fred/:
- <SERIE>.csv: las observaciones (mensuales o trimestrales).
- <SERIE>_metadatos.xlsx: la misma descarga en Excel, cuya hoja README trae el
  título, la unidad, la frecuencia, el ajuste estacional y las condiciones de uso.
La media anual se calcula después, en cargar_series.py.
"""

from io import BytesIO

import pandas as pd

from src.config import cargar_config, ruta
from src.ingesta.comun import Resumen, descargar_si_falta, registrar_fuente, relativa

INSTITUCION = "Federal Reserve Bank of St. Louis (FRED)"


def leer_readme(contenido_xlsx):
    """Devuelve las líneas de la hoja README del Excel de FRED como lista de textos."""
    hoja = pd.read_excel(BytesIO(contenido_xlsx), sheet_name="README", header=None)
    return [" | ".join(str(c) for c in fila if pd.notna(c)) for fila in hoja.itertuples(index=False)]


def ejecutar(solo=None):
    """Descarga las series de config.yaml. `solo`: lista de series (prueba del pipeline);
    None = todas. Devuelve un Resumen."""
    config = cargar_config()
    cfg = config["series"]["fred"]
    carpeta = ruta(config["rutas"]["series_brutos"], "fred")
    resumen = Resumen("FRED")

    for serie in cfg["series"]:
        if solo is not None and serie not in solo:
            continue
        print(f"Serie {serie}")
        try:
            url_meta = cfg["url_metadatos"].format(serie=serie)
            destino_meta = carpeta / f"{serie}_metadatos.xlsx"
            contenido_meta, fecha_meta, _ = descargar_si_falta(url_meta, destino_meta)
            readme = leer_readme(contenido_meta)
            titulo = next(linea for linea in readme if linea.startswith(f"{serie} | ")).split(" | ")[1]
            condiciones = next(linea for linea in readme if "Terms of Use" in linea)

            url_csv = cfg["url_csv"].format(serie=serie)
            destino_csv = carpeta / f"{serie}.csv"
            contenido, fecha, nuevo = descargar_si_falta(url_csv, destino_csv)
            datos = pd.read_csv(BytesIO(contenido))
            anios = pd.to_datetime(datos["observation_date"]).dt.year
        except Exception as error:
            resumen.fallo(serie, error)
            continue

        comun = {"autor_institucion": INSTITUCION, "licencia": condiciones, "en_repo": "si", "idioma": "en"}
        registrar_fuente({
            **comun, "fuente_id": f"FRED_{serie}", "archivo": relativa(destino_csv),
            "titulo": titulo, "tipo": "serie", "formato": "CSV", "url": url_csv, "fecha_descarga": fecha,
            "periodo_cubierto": f"{anios.min()}-{anios.max()}",
            "notas": f"Página de la serie: {cfg['url_serie'].format(serie=serie)}",
        })
        registrar_fuente({
            **comun, "fuente_id": f"FRED_META_{serie}", "archivo": relativa(destino_meta),
            "titulo": f"Metadatos: {titulo}", "tipo": "metadatos", "formato": "XLSX",
            "url": url_meta, "fecha_descarga": fecha_meta, "periodo_cubierto": "",
            "notas": "Se usa la hoja README",
        })
        (resumen.nuevos if nuevo else resumen.existentes).append(serie)
    return resumen.imprimir()


def main():
    ejecutar()


if __name__ == "__main__":
    main()
