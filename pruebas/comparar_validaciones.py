"""Compara varias ejecuciones de la validación (p. ej., effort low frente a medium).

Uso (desde la raíz del proyecto):
    python -m pruebas.comparar_validaciones pruebas/resultados/validacion_A.xlsx pruebas/resultados/validacion_B.xlsx

Para cada ejecución imprime la latencia (media y máxima, en todas las preguntas y solo en
las respondidas), la latencia media de interpretar y generar, las palabras de la respuesta,
las alertas, los reintentos del verificador, las abstenciones, los aciertos de tipo y el
coste; después, la latencia total de cada pregunta en cada ejecución. No llama al LLM.
"""

import sys
from pathlib import Path

import pandas as pd

TIPOS_COMPARABLES = ("cualitativa", "cuantitativa", "mixta")


def resumen(tabla):
    respondidas = tabla[tabla["Abstención"] == "no"]
    alertas = tabla["Alertas"].fillna("").map(
        lambda a: sum(1 for x in a.split("\n") if x and not x.startswith(("No hay evidencias", "El router"))))
    comparables = tabla[tabla["Tipo esperado"].isin(TIPOS_COMPARABLES)]
    return {
        "latencia media (s)": tabla["Latencia total (s)"].mean(),
        "latencia máxima (s)": tabla["Latencia total (s)"].max(),
        "media respondidas (s)": respondidas["Latencia total (s)"].mean(),
        "máxima respondidas (s)": respondidas["Latencia total (s)"].max(),
        "interpretar media (s)": tabla["Latencia interpretar (s)"].mean(),
        "generar media respondidas (s)": respondidas["Latencia generar (s)"].mean(),
        "palabras media respondidas": respondidas["Palabras"].mean() if "Palabras" in tabla else float("nan"),
        "alertas del verificador": int(alertas.sum()),
        "reintentos": int(tabla.get("Reintentos verificador", pd.Series([0])).sum()),
        "abstenciones": int((tabla["Abstención"] == "sí").sum()),
        "tipo acertado (V01-V13)": f"{(comparables['Tipo esperado'] == comparables['Tipo detectado']).sum()}"
                                   f"/{len(comparables)}",
        "coste total ($)": tabla["Coste (USD)"].sum(),
    }


def main():
    archivos = [Path(a) for a in sys.argv[1:]]
    if not archivos:
        sys.exit(__doc__)
    tablas = {a.stem.replace("validacion_", ""): pd.read_excel(a) for a in archivos}
    print(pd.DataFrame({n: resumen(t) for n, t in tablas.items()}).round(3).to_string())
    print("\nLatencia total por pregunta (s)")
    por_pregunta = pd.DataFrame({n: t.set_index("ID")["Latencia total (s)"] for n, t in tablas.items()})
    print(por_pregunta.to_string())


if __name__ == "__main__":
    main()
