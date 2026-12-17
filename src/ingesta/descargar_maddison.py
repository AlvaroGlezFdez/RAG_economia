"""Descarga de la Maddison Project Database (Universidad de Groningen).

Uso (desde la raíz del proyecto):
    python -m src.ingesta.descargar_maddison

Guarda el Excel tal cual en datos/series/brutos/maddison/ y lo registra en
datos/fuentes.csv (si ya está descargado, no se repite). La unidad y el año base se leen
después de la hoja "Notes" del propio Excel (cargar_series.py), que carga todos los países
y las regiones desde maddison.anio_inicio.
"""

from io import BytesIO

import pandas as pd

from src.config import cargar_config, ruta
from src.ingesta.comun import Resumen, descargar_si_falta, registrar_fuente, relativa


def ejecutar(solo=None):
    """Descarga el Excel (una sola vez). Devuelve un Resumen."""
    config = cargar_config()
    cfg = config["series"]["maddison"]
    destino = ruta(config["rutas"]["series_brutos"], "maddison", cfg["archivo"])
    resumen = Resumen("Maddison")

    print(f"Maddison Project Database {cfg['version']}")
    try:
        contenido, fecha, nuevo = descargar_si_falta(cfg["url"], destino)
        # Periodo cubierto desde el año de inicio (solo para el inventario).
        datos = pd.read_excel(BytesIO(contenido), sheet_name="Full data")
        anios = datos.loc[datos["gdppc"].notna() & (datos["year"] >= cfg["anio_inicio"]), "year"]
    except Exception as error:
        resumen.fallo(f"MPD{cfg['version']}", error)
        return resumen.imprimir()

    registrar_fuente({
        "fuente_id": f"MPD{cfg['version']}",
        "archivo": relativa(destino),
        "titulo": f"Maddison Project Database, version {cfg['version']}",
        "autor_institucion": "Bolt, J. y van Zanden, J. L. (Groningen Growth and Development Centre, Universidad de Groningen)",
        "tipo": "serie",
        "formato": "XLSX",
        "url": cfg["url"],
        "fecha_descarga": fecha,
        "periodo_cubierto": f"{int(anios.min())}-{int(anios.max())}",
        "licencia": "CC BY 4.0",
        "en_repo": "si",
        "idioma": "en",
        "notas": (f"Página de la versión: {cfg['url_pagina']}. Se usan las hojas "
                  "'Full data' (todos los países) y 'Regional data' (regiones y mundo)."),
    })
    (resumen.nuevos if nuevo else resumen.existentes).append(f"MPD{cfg['version']}")
    return resumen.imprimir()


def main():
    ejecutar()


if __name__ == "__main__":
    main()
