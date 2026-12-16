"""Verificador posterior de la respuesta generada.

1. Números: extrae todos los números de la respuesta (años incluidos) y comprueba que cada
   uno aparece en las evidencias enviadas al LLM (texto y título de cada bloque), en los
   cálculos hechos por el código o en la propia pregunta, sus suposiciones y lo no
   disponible. Un número que no aparece se marca como alerta: puede ser una cifra inventada
   o un cálculo propio del modelo.
2. Citas: una respuesta sin ninguna cita que no sea la frase de abstención se trata como
   abstención (el modelo ha escrito algo que no ha apoyado en las evidencias). Además, cada
   cifra con decimales que aparece en un trozo de la respuesta sin cita, y que no está ni en
   un trozo citado ni en el texto que enlaza alguna de las citas (cited_text), se marca como
   alerta («cifra sin cita»): aunque sea correcta, el usuario no puede comprobar de dónde
   sale. Al parafrasear, el modelo suele poner la cita al final de la frase, en un trozo
   aparte; si la cifra está en el texto citado, el lector puede comprobarla.

Los números se comparan por su valor, no por su texto: las evidencias pueden estar en
inglés («1,234.5») y la respuesta en español («1.234,5»). Se acepta el redondeo: «22,1»
coincide con «22,057», porque 22,057 redondeado a un decimal es 22,1.
"""

import re

NUMERO = re.compile(r"\d+(?:[.,]\d+)*")
VINETA_NUMERADA = re.compile(r"^\s*\d+[.)]\s", re.MULTILINE)   # «1. » al principio de una línea


def interpretaciones(token):
    """Valores posibles de un número escrito, con sus decimales: [(valor, decimales)].
    «1.234» puede ser 1234 (miles en español) o 1,234 (decimal en inglés)."""
    if "." in token and "," in token:
        decimal = "." if token.rfind(".") > token.rfind(",") else ","
        miles = "," if decimal == "." else "."
        entero, _, fraccion = token.replace(miles, "").partition(decimal)
        return [(float(f"{entero}.{fraccion}"), len(fraccion))]
    for separador in ".,":
        if separador in token:
            partes = token.split(separador)
            opciones = []
            if len(partes) == 2:                      # decimal
                opciones.append((float(f"{partes[0]}.{partes[1]}"), len(partes[1])))
            if all(len(p) == 3 for p in partes[1:]):  # separador de miles
                opciones.append((float("".join(partes)), 0))
            return opciones
    return [(float(token), 0)]


def numeros(texto):
    return NUMERO.findall(VINETA_NUMERADA.sub("", texto))


def valores_de(textos):
    """Todos los valores numéricos de una lista de textos (valor absoluto)."""
    return {abs(v) for t in textos for token in numeros(t) for v, _ in interpretaciones(token)}


def respaldado(token, valores):
    for valor, decimales in interpretaciones(token):
        if any(abs(round(v, decimales) - abs(valor)) < 1e-9 for v in valores):
            return True
    return False


def numeros_sin_respaldo(respuesta, textos_evidencia):
    """Números de la respuesta que no aparecen en ningún texto de evidencia."""
    valores = valores_de(textos_evidencia)
    return list(dict.fromkeys(t for t in numeros(respuesta) if not respaldado(t, valores)))


def cifras_sin_cita(bloques_respuesta):
    """Cifras con decimales escritas en trozos sin cita que no aparecen ni en un trozo citado
    de la respuesta ni en el texto enlazado por alguna cita (cited_text). Los años y los
    enteros se omiten: aparecen a menudo en frases de enlace sin ser datos."""
    textos = [b for b in bloques_respuesta if b.type == "text"]
    citados = valores_de([b.text for b in textos if b.citations]
                         + [c.cited_text for b in textos for c in (b.citations or [])])
    sin_cita = " ".join(b.text for b in textos if not b.citations)
    return list(dict.fromkeys(t for t in numeros(sin_cita)
                              if ("," in t or "." in t) and not respaldado(t, citados)))
