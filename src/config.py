"""Lectura de config.yaml, común a todo el proyecto.

Las rutas del YAML son relativas a la raíz del proyecto; aquí se convierten en
absolutas para que los scripts funcionen se lancen desde donde se lancen.
"""

from functools import lru_cache
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def cargar_config():
    """Devuelve config.yaml como diccionario (se lee una sola vez)."""
    with open(RAIZ / "config.yaml", encoding="utf-8") as archivo:
        return yaml.safe_load(archivo)


def ruta(*partes):
    """Ruta absoluta a partir de una ruta relativa a la raíz del proyecto."""
    return RAIZ.joinpath(*partes)
