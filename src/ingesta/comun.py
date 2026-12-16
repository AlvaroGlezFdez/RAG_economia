"""Utilidades compartidas por los scripts de descarga.

Dos responsabilidades:
- descargar(): guarda la respuesta HTTP tal cual (bytes) en la carpeta de brutos.
- registrar_fuente(): añade o actualiza la fila del archivo en datos/fuentes.csv.

Toda descarga es ingesta previa: la aplicación nunca llama a estas funciones al responder.
"""

import csv
import time
from datetime import date

import requests

from src.config import cargar_config, ruta

COLUMNAS_FUENTES = [
    "fuente_id", "archivo", "titulo", "autor_institucion", "tipo", "formato", "url",
    "fecha_descarga", "periodo_cubierto", "licencia", "en_repo", "idioma", "notas",
]


def si_no(valor):
    """True/False -> 'si'/'no' (columna en_repo: si el archivo se sube a git)."""
    return "si" if valor else "no"


def periodo_de_hitos(hitos):
    """Periodo orientativo que cubren unos hitos, p. ej. [H7, H8] -> '2007-2015'."""
    definiciones = cargar_config()["hitos"]
    anios = [int(a) for h in hitos for a in definiciones[h]["periodo"].split("-")]
    return f"{min(anios)}-{max(anios)}"


def descargar(url, destino, user_agent=None):
    """Descarga `url` y guarda el contenido sin modificar en `destino` (ruta absoluta).

    `user_agent` permite que una fuente use el suyo (Wikimedia exige uno descriptivo);
    si no se indica, se usa el de config.yaml. Devuelve los bytes descargados.
    """
    config = cargar_config()["ingesta"]
    user_agent = user_agent or config["user_agent"]
    cabeceras = {"User-Agent": user_agent} if user_agent else {}
    for intento in range(1, config["reintentos"] + 1):
        try:
            respuesta = requests.get(url, headers=cabeceras, timeout=config["timeout_segundos"])
            respuesta.raise_for_status()
            break
        except requests.RequestException as error:
            # Algunos servidores (p. ej. FRED) cortan conexiones de forma intermitente.
            if intento == config["reintentos"]:
                raise
            print(f"  intento {intento} fallido ({type(error).__name__}); reintentando")
            time.sleep(config["espera_reintento_segundos"])
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(respuesta.content)
    print(f"  descargado {destino.relative_to(ruta())} ({len(respuesta.content):,} bytes)")
    return respuesta.content


def hoy():
    """Fecha de descarga en formato ISO (AAAA-MM-DD)."""
    return date.today().isoformat()


def registrar_fuente(fila):
    """Añade `fila` a fuentes.csv o sustituye la que tenga el mismo fuente_id.

    Así, volver a descargar un archivo actualiza su fecha en lugar de duplicarlo.
    """
    faltan = set(COLUMNAS_FUENTES) - set(fila)
    if faltan:
        raise ValueError(f"Faltan columnas en el registro de {fila.get('fuente_id')}: {faltan}")
    inventario = ruta(cargar_config()["rutas"]["inventario_fuentes"])
    with open(inventario, encoding="utf-8", newline="") as archivo:
        filas = list(csv.DictReader(archivo))
    filas = [f for f in filas if f["fuente_id"] != fila["fuente_id"]] + [fila]
    with open(inventario, "w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS_FUENTES)
        escritor.writeheader()
        escritor.writerows(filas)


def relativa(destino):
    """Ruta del archivo relativa a la raíz, con barras '/', para el inventario."""
    return destino.relative_to(ruta()).as_posix()
