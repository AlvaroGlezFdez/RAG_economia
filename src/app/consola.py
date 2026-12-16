"""Interfaz de consola: un bucle de preguntas que muestra la respuesta completa.

Uso (desde la raíz del proyecto, con el índice y la base construidos y ANTHROPIC_API_KEY):
    python -m src.app.consola

Para salir, deja la pregunta vacía o escribe «salir».
"""

import textwrap

import pandas as pd

from src.app.asistente import Asistente
from src.recuperacion.consulta_numerica import numero

ANCHO = 100


def seccion(titulo):
    return f"\n── {titulo} " + "─" * max(0, ANCHO - len(titulo) - 4)


def envolver(texto, sangria="   "):
    return "\n".join(textwrap.fill(linea, ANCHO, initial_indent=sangria, subsequent_indent=sangria) or ""
                     for linea in texto.splitlines())


def tabla_cifras(resultado):
    """Tabla de un resultado numérico, con sus metadatos, cálculos, avisos y SQL."""
    filas = resultado.tabla()
    lineas = [f" {resultado.titulo}", f"   [{resultado.source}] ({resultado.consulta.operacion}; "
                                      f"{resultado.consulta.origen})"]
    if filas:
        df = pd.DataFrame(filas)[["ámbito", "año", "valor"]]
        df["valor"] = df["valor"].map(numero)
        lineas.append(textwrap.indent(df.to_string(index=False), "   "))
        f = filas[0]
        lineas.append(f"   Unidad: {f['unidad']} (en la fuente: {f['unidad en la fuente']}) | Año base: {f['año base'] or 'no aplica'} | "
                      f"Precios: {f['precios']}")
        lineas.append(f"   Fuente: {f['fuente']} | Descarga: {f['fecha de descarga']}")
        lineas.append(f"   URL: {f['url']}")
        for composicion in dict.fromkeys(x["composición y método"] for x in filas if x["composición y método"]):
            lineas.append(envolver(f"Agregado: {composicion}"))
    lineas += [envolver(f"Cálculo: {c.texto()}") for c in resultado.calculos]
    lineas += [envolver(f"Aviso: {a}") for a in resultado.avisos]
    for consulta in resultado.sql:
        lineas.append(envolver(f"SQL: {consulta['sql']}  parámetros: {consulta['parametros']}"))
    return "\n".join(lineas)


def formatear(r):
    """Toda la salida de una respuesta como texto legible."""
    salida = ["═" * ANCHO, f"Pregunta: {r.pregunta}", f"Tipo detectado: {r.tipo}"
              + ("   [ABSTENCIÓN]" if r.abstencion else "")]
    salida += [seccion("Respuesta"), envolver(r.texto)]
    if r.motivo_abstencion:
        salida.append(envolver(f"Motivo: {r.motivo_abstencion}"))

    if r.fuentes:
        salida.append(seccion("Fuentes citadas"))
        for f in r.fuentes:
            salida.append(f" [{f.numero}] {f.cita}")
            if f.url:
                salida.append(f"     {f.url}")
            for citado in f.citado:
                salida.append(envolver(f"«{' '.join(citado.split())}»", "     "))
    elif r.abstencion and r.evidencias:
        salida.append(seccion("Evidencias recuperadas (sin redactar)"))
        for e in r.evidencias:
            salida.append(f" · {e.cita} (similitud {e.similitud:.3f})")
            salida.append(envolver(" ".join(e.texto.split()[:60]) + " …", "     "))

    if r.resultados:
        salida.append(seccion("Cifras usadas (DuckDB)"))
        salida.append("\n\n".join(tabla_cifras(x) for x in r.resultados))
    if r.busqueda_por_elemento:
        salida.append(seccion("Búsqueda por elemento"))
        for elemento, aspectos, n, mejor in r.busqueda_por_elemento:
            consultas = " || ".join(" | ".join(a) for a in aspectos)
            salida.append(envolver(f"- {elemento}: {n} evidencias (mejor similitud {mejor:.3f}) · {consultas}", " "))
    for titulo, lista in (("Suposiciones", r.suposiciones), ("No disponible", r.no_disponible),
                          ("Alertas", r.alertas)):
        if lista:
            salida.append(seccion(titulo))
            salida += [envolver(f"- {x}", " ") for x in lista]

    lat = r.latencias
    salida.append(seccion("Rendimiento"))
    salida.append("   " + " | ".join(f"{paso} {lat.get(paso, 0):.2f} s"
                                     for paso in ("interpretar", "buscar", "sql", "generar", "total"))
                  + f" | coste {r.coste_usd:.5f} $" + (f" | reintentos {r.reintentos}" if r.reintentos else ""))
    return "\n".join(salida)


def main():
    print("La memoria económica: consulta sobre historia económica desde 1900.")
    print("Cargando el índice, el modelo de embeddings y la base de datos…")
    asistente = Asistente()
    while True:
        try:
            pregunta = input("\nPregunta (vacío o «salir» para terminar): ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not pregunta or pregunta.lower() == "salir":
            break
        print(formatear(asistente.responder(pregunta)))


if __name__ == "__main__":
    main()
