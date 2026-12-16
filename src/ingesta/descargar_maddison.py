"""Descarga de la Maddison Project Database (Universidad de Groningen).

Uso (desde la raíz del proyecto):
    python -m src.ingesta.descargar_maddison

Guarda el Excel tal cual en datos/series/brutos/maddison/ y lo registra en
datos/fuentes.csv. La unidad y el año base se leen después de la hoja "Notes"
del propio Excel (cargar_series.py).
"""

from io import BytesIO

import pandas as pd

from src.config import cargar_config, ruta
from src.ingesta.comun import descargar, hoy, registrar_fuente, relativa


def main():
    config = cargar_config()
    cfg = config["series"]["maddison"]
    destino = ruta(config["rutas"]["series_brutos"], "maddison", cfg["archivo"])

    print(f"Maddison Project Database {cfg['version']}")
    contenido = descargar(cfg["url"], destino)

    # Periodo cubierto por los países que usamos (solo para el inventario).
    datos = pd.read_excel(BytesIO(contenido), sheet_name="Full data")
    paises = config["series"]["banco_mundial"]["paises"]
    anios = datos.loc[datos["countrycode"].isin(paises) & datos["gdppc"].notna(), "year"]
    anios = anios[anios >= cfg["anio_inicio"]]

    registrar_fuente({
        "fuente_id": f"MPD{cfg['version']}",
        "archivo": relativa(destino),
        "titulo": f"Maddison Project Database, version {cfg['version']}",
        "autor_institucion": "Bolt, J. y van Zanden, J. L. (Groningen Growth and Development Centre, Universidad de Groningen)",
        "tipo": "serie",
        "formato": "XLSX",
        "url": cfg["url"],
        "fecha_descarga": hoy(),
        "periodo_cubierto": f"{int(anios.min())}-{int(anios.max())}",
        "licencia": "CC BY 4.0",
        "en_repo": "si",
        "idioma": "en",
        "notas": (f"Página de la versión: {cfg['url_pagina']}. Se usan las hojas "
                  "'Full data' (países) y 'Regional data' (mundo)."),
    })


if __name__ == "__main__":
    main()
