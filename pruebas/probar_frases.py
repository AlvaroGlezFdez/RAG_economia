"""Prueba del divisor de frases (pysbd + abreviaturas extra de config.yaml).

Uso (desde la raíz del proyecto):
    python -m pruebas.probar_frases

Cada caso indica el idioma, el texto y las frases esperadas. Termina con error si
algún caso falla.
"""

import sys

from src.config import cargar_config
from src.indexacion.trocear import dividir_frases

CASOS = [
    # Casos pedidos: abreviaturas con espacio, sociedades, miles con punto, siglas, latinismos.
    ("es", "La Reserva Federal de EE. UU. subió los tipos. Después los bajó.",
     ["La Reserva Federal de EE. UU. subió los tipos.", "Después los bajó."]),
    ("es", "Telefónica S. A. compró la empresa por 1.200 millones de euros. La operación cerró en 2001.",
     ["Telefónica S. A. compró la empresa por 1.200 millones de euros.", "La operación cerró en 2001."]),
    ("en", "The U.S. economy contracted sharply. Unemployment rose to 25 percent.",
     ["The U.S. economy contracted sharply.", "Unemployment rose to 25 percent."]),
    ("en", "Several countries, e.g. France and Belgium, stayed on gold. Others left in 1931.",
     ["Several countries, e.g. France and Belgium, stayed on gold.", "Others left in 1931."]),
    # Decimales, porcentajes y otras abreviaturas habituales.
    ("es", "El PIB cayó un 3,8 % en 2009. El paro llegó al 26,1 % en 2013.",
     ["El PIB cayó un 3,8 % en 2009.", "El paro llegó al 26,1 % en 2013."]),
    ("es", "Lo recoge el art. 123 del Tratado (p. ej. en la pág. 45). Nadie lo discutió.",
     ["Lo recoge el art. 123 del Tratado (p. ej. en la pág. 45).", "Nadie lo discutió."]),
    ("en", "Output fell by 1.2 percent in Q1. It recovered in the third quarter.",
     ["Output fell by 1.2 percent in Q1.", "It recovered in the third quarter."]),
    ("en", "See Fig. 3 and Table 2. Mr. Bernanke disagreed with Dr. Friedman on p. 12.",
     ["See Fig. 3 and Table 2.", "Mr. Bernanke disagreed with Dr. Friedman on p. 12."]),
    ("en", "Debt reached $1.2 trillion vs. $800 billion in 2007. Markets reacted.",
     ["Debt reached $1.2 trillion vs. $800 billion in 2007.", "Markets reacted."]),
    ("en", "The Fed cut rates to 0.25 percent, i.e. to the zero lower bound. Then it began QE.",
     ["The Fed cut rates to 0.25 percent, i.e. to the zero lower bound.", "Then it began QE."]),
    # Casos en los que pysbd falla solo y que corrige la lista abreviaturas_extra.
    ("es", "Según el Sr. Pérez, la crisis fue grave. Nadie lo dudaba.",
     ["Según el Sr. Pérez, la crisis fue grave.", "Nadie lo dudaba."]),
    ("es", "Entre 1929 y 1933 el PIB de EE.UU. cayó casi un 30 %. La recuperación fue lenta.",
     ["Entre 1929 y 1933 el PIB de EE.UU. cayó casi un 30 %.", "La recuperación fue lenta."]),
]


def main():
    abreviaturas = cargar_config()["troceado"]["abreviaturas_extra"]
    fallos = 0
    for idioma, texto, esperado in CASOS:
        obtenido = dividir_frases(texto, idioma, abreviaturas[idioma])
        correcto = obtenido == esperado
        fallos += not correcto
        print(f"{'OK   ' if correcto else 'FALLO'} [{idioma}] {texto}")
        if not correcto:
            print(f"      obtenido: {obtenido}")
    print(f"\n{len(CASOS) - fallos} de {len(CASOS)} casos correctos")
    if fallos:
        sys.exit(1)


if __name__ == "__main__":
    main()
