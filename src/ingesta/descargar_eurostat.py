"""Descarga de conjuntos de datos de Eurostat (API de difusión, formato JSON-stat 2.0).

Uso (desde la raíz del proyecto):
    python -m src.ingesta.descargar_eurostat

Por cada conjunto de config.yaml (series.eurostat.conjuntos) pide los filtros indicados
y guarda la respuesta JSON tal cual en datos/series/brutos/eurostat/<conjunto>.json.
La respuesta trae ya las etiquetas (nombres de países, unidades, conceptos) y el enlace
a los metadatos de Eurostat: cargar_series.py los lee de ahí, no se escriben a mano.
Las series mensuales (IPCA mensual) se descargan completas; el mes que se carga se
elige después, en cargar_series.py.
"""

import json
from urllib.parse import urlencode

from src.config import cargar_config, ruta
from src.ingesta.comun import descargar, hoy, registrar_fuente, relativa

INSTITUCION = "Eurostat (Comisión Europea)"


def url_conjunto(cfg, conjunto, definicion):
    """URL de la API con los filtros del conjunto; geo se repite una vez por ámbito."""
    parametros = [("format", "JSON"), ("lang", "EN")]
    parametros += list(definicion["filtros"].items())
    parametros += [("geo", geo) for geo in definicion["geo"]]
    return f"{cfg['url_api']}/{conjunto}?{urlencode(parametros)}"


def main():
    config = cargar_config()
    cfg = config["series"]["eurostat"]
    carpeta = ruta(config["rutas"]["series_brutos"], "eurostat")
    fecha = hoy()

    for conjunto, definicion in cfg["conjuntos"].items():
        print(f"Conjunto {conjunto}")
        url = url_conjunto(cfg, conjunto, definicion)
        destino = carpeta / f"{conjunto}.json"
        datos = json.loads(descargar(url, destino))

        # Periodo con algún valor: el tiempo es la última dimensión del JSON-stat.
        tiempos = list(datos["dimension"]["time"]["category"]["index"])
        n_tiempos = datos["size"][-1]
        con_valor = sorted({tiempos[int(i) % n_tiempos] for i in datos["value"]})
        metadatos = next((a["href"] for a in datos["extension"]["annotation"]
                          if a["type"] == "ESMS_HTML"), "")
        registrar_fuente({
            "fuente_id": f"EUROSTAT_{conjunto}", "archivo": relativa(destino),
            "titulo": f"{datos['label']} ({conjunto})", "autor_institucion": INSTITUCION,
            "tipo": "serie", "formato": "JSON", "url": url, "fecha_descarga": fecha,
            "periodo_cubierto": f"{con_valor[0]}/{con_valor[-1]}" if "-" in con_valor[0]
                                else f"{con_valor[0]}-{con_valor[-1]}",
            "licencia": cfg["licencia"], "en_repo": "si", "idioma": "en",
            "notas": (f"Actualizado por Eurostat: {datos['updated']}. Filtros: "
                      f"{definicion['filtros']}; geo: {', '.join(definicion['geo'])}. "
                      f"Metadatos: {metadatos}"),
        })
        print(f"  {len(datos['value'])} valores; periodo {con_valor[0]} a {con_valor[-1]}")


if __name__ == "__main__":
    main()
