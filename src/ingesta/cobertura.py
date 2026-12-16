"""Matriz de cobertura del corpus de textos: cuántos documentos de cada tipo hay por hito.

Uso (desde la raíz del proyecto):
    python -m src.ingesta.cobertura

Lee datos/fuentes.csv (no descarga nada). Los hitos de cada documento salen del
comienzo de su columna notas ("Hitos: H1, H2. ..."), que escriben los scripts de
descarga a partir de config.yaml. Se marca cada hito que tenga documentos de menos
de dos tipos distintos (secundaria, institucional, académico, primaria).
"""

import re

import pandas as pd

from src.config import cargar_config, ruta

TIPOS_TEXTO = ["secundaria", "institucional", "academico", "primaria"]
HITOS_EN_NOTAS = re.compile(r"^Hitos: ([H0-9, ]+)\.")


def matriz_cobertura():
    """DataFrame hito x tipo con el número de documentos (un documento cuenta en cada hito suyo)."""
    config = cargar_config()
    fuentes = pd.read_csv(ruta(config["rutas"]["inventario_fuentes"]), dtype=str).fillna("")
    textos = fuentes[fuentes["tipo"].isin(TIPOS_TEXTO)].copy()
    textos["hito"] = textos["notas"].map(lambda n: HITOS_EN_NOTAS.match(n).group(1).split(", "))
    pares = textos.explode("hito")
    matriz = (pd.crosstab(pares["hito"], pares["tipo"])
              .reindex(index=list(config["hitos"]), columns=TIPOS_TEXTO, fill_value=0))
    matriz["ids"] = pares.groupby("hito")["fuente_id"].agg(
        lambda ids: ", ".join(sorted(i for i in ids if not i.startswith("WIKI_"))))
    matriz["ids"] = matriz["ids"].fillna("")
    return matriz


def main():
    config = cargar_config()
    matriz = matriz_cobertura()
    print(f"{'hito':4} {'periodo':9} " + " ".join(f"{t[:13]:>13}" for t in TIPOS_TEXTO)
          + "  tipos  documentos (sin Wikipedia)")
    for hito, fila in matriz.iterrows():
        tipos = sum(fila[t] > 0 for t in TIPOS_TEXTO)
        aviso = "  <- menos de 2 tipos" if tipos < 2 else ""
        print(f"{hito:4} {config['hitos'][hito]['periodo']:9} "
              + " ".join(f"{fila[t]:>13}" for t in TIPOS_TEXTO)
              + f"  {tipos:>5}  {fila['ids']}{aviso}")
    for hito, definicion in config["hitos"].items():
        print(f"  {hito}: {definicion['nombre']}")


if __name__ == "__main__":
    main()
