"""Utilidades compartidas por los scripts de descarga.

Responsabilidades:
- descargar(): guarda la respuesta HTTP tal cual (bytes) en la carpeta de brutos, con
  reintentos y espera creciente ante límites de peticiones (429) y errores del servidor.
- descargar_si_falta(): lo mismo, pero sin repetir lo que ya está (idempotencia).
- registrar_fuente(): añade o actualiza la fila del archivo en datos/fuentes.csv.
- Resumen: lo descargado, lo que ya estaba y lo que falló, para el informe del pipeline.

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


def espera_reintento(respuesta, intento, config):
    """Segundos de espera antes del reintento `intento` (1, 2, ...).

    Si el servidor indica cuánto esperar (cabecera Retry-After, típica de un 429), se
    respeta; si no, la espera se duplica en cada intento (5, 10, 20, 40... segundos), con
    un máximo. Así una racha de bloqueos (429 de Wikipedia, 502 del cortafuegos del Banco
    Mundial) se supera sin intervención.
    """
    indicada = respuesta.headers.get("Retry-After", "") if respuesta is not None else ""
    if indicada.isdigit():
        segundos = int(indicada)
    else:
        segundos = config["espera_reintento_segundos"] * 2 ** (intento - 1)
    return min(segundos, config["espera_maxima_segundos"])


def descargar(url, destino, user_agent=None, tipo_esperado=None):
    """Descarga `url` y guarda el contenido sin modificar en `destino` (ruta absoluta).

    `user_agent` permite que una fuente use el suyo (Wikimedia exige uno descriptivo);
    si no se indica, se usa el de config.yaml. `tipo_esperado` ("json" o "xml") hace que
    una respuesta HTML (página de error de un cortafuegos con código 200 o 5xx) se trate
    como un fallo y se reintente. Devuelve los bytes descargados. Si se agotan los
    reintentos, lanza la excepción y no escribe nada: el archivo anterior, si lo había,
    se conserva.
    """
    config = cargar_config()["ingesta"]
    user_agent = user_agent or config["user_agent"]
    cabeceras = {"User-Agent": user_agent} if user_agent else {}
    for intento in range(1, config["reintentos"] + 1):
        respuesta = None
        try:
            respuesta = requests.get(url, headers=cabeceras, timeout=config["timeout_segundos"])
            respuesta.raise_for_status()
            inicio = respuesta.content[:200].lstrip().lower()
            if tipo_esperado and inicio.startswith((b"<!doctype html", b"<html")):
                raise requests.RequestException(f"se esperaba {tipo_esperado} y llegó una página HTML")
            break
        except requests.RequestException as error:
            # Algunos servidores (p. ej. FRED) cortan conexiones de forma intermitente.
            if intento == config["reintentos"]:
                raise
            espera = espera_reintento(respuesta, intento, config)
            codigo = f" HTTP {respuesta.status_code}" if respuesta is not None else ""
            print(f"  intento {intento} fallido ({type(error).__name__}{codigo}); "
                  f"reintento en {espera} s")
            time.sleep(espera)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(respuesta.content)
    print(f"  descargado {destino.relative_to(ruta())} ({len(respuesta.content):,} bytes)")
    return respuesta.content


def leer_inventario():
    """Filas de fuentes.csv como lista de diccionarios."""
    with open(ruta(cargar_config()["rutas"]["inventario_fuentes"]), encoding="utf-8", newline="") as archivo:
        return list(csv.DictReader(archivo))


def descargar_si_falta(url, destino, user_agent=None, tipo_esperado=None):
    """Como descargar(), pero no vuelve a descargar lo que ya está (idempotencia).

    Un archivo «ya está» si existe y fuentes.csv lo registra con la misma URL: entonces se
    lee del disco y se devuelve la fecha de descarga original. Si la URL ha cambiado (por
    ejemplo, porque se piden más países), se descarga de nuevo. Devuelve (bytes, fecha,
    nuevo), donde nuevo indica si se ha descargado ahora.
    """
    if destino.exists():
        archivo = relativa(destino)
        fila = next((f for f in leer_inventario() if f["archivo"] == archivo and f["url"] == url), None)
        if fila:
            print(f"  ya descargado {archivo} ({fila['fecha_descarga']}); no se repite")
            return destino.read_bytes(), fila["fecha_descarga"], False
    return descargar(url, destino, user_agent, tipo_esperado), hoy(), True


class Resumen:
    """Resultado de un script de descarga: qué se descargó, qué ya estaba y qué falló.

    Un fallo en un elemento (una serie, un artículo) se registra y el script sigue con
    los demás; el pipeline (src/pipeline.py) lo recoge para el informe final.
    """

    def __init__(self, nombre):
        self.nombre, self.nuevos, self.existentes, self.fallidos, self.descartados = nombre, [], [], [], []

    def fallo(self, elemento, error):
        texto = f"{type(error).__name__}: {error}"
        self.fallidos.append((elemento, texto))
        print(f"  FALLO {elemento}: {texto}")

    def imprimir(self):
        print(f"\nResumen de {self.nombre}: {len(self.nuevos)} descargados, {len(self.existentes)} ya "
              f"estaban, {len(self.descartados)} descartados, {len(self.fallidos)} fallidos")
        for elemento, motivo in self.descartados:
            print(f"  descartado {elemento}: {motivo}")
        for elemento, error in self.fallidos:
            print(f"  fallido {elemento}: {error}")
        return self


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
    filas = [f for f in leer_inventario() if f["fuente_id"] != fila["fuente_id"]] + [fila]
    with open(inventario, "w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS_FUENTES)
        escritor.writeheader()
        escritor.writerows(filas)


def eliminar_fuente(fuente_id):
    """Quita de fuentes.csv la fila con ese fuente_id, si existe (p. ej. un artículo descartado)."""
    filas = leer_inventario()
    restantes = [f for f in filas if f["fuente_id"] != fuente_id]
    if len(restantes) == len(filas):
        return
    with open(ruta(cargar_config()["rutas"]["inventario_fuentes"]), "w", encoding="utf-8",
              newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS_FUENTES)
        escritor.writeheader()
        escritor.writerows(restantes)


def relativa(destino):
    """Ruta del archivo relativa a la raíz, con barras '/', para el inventario."""
    return destino.relative_to(ruta()).as_posix()
