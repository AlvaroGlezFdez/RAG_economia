"""Ejecuta las preguntas de validación de principio a fin y guarda los resultados.

Uso (desde la raíz del proyecto, con ANTHROPIC_API_KEY definida):
    python -m pruebas.ejecutar_validacion            # todas las preguntas
    python -m pruebas.ejecutar_validacion V04 V13    # solo algunas
    python -m pruebas.ejecutar_validacion --effort-generar low   # cambia el effort solo en esta ejecución
    python -m pruebas.ejecutar_validacion --preguntas pruebas/preguntas_demo.csv   # otra batería

Guarda en pruebas/resultados/ (rutas.resultados_validacion):
- validacion_AAAAMMDD_HHMM.xlsx: una fila por pregunta, con las columnas de la plantilla de
  auditoría de la guía (enunciado/guia_rag_historia_economia.md, sección 8) más el tipo
  detectado, las referencias, las alertas, la latencia y el coste. Las columnas de
  puntuación (Corrección, Fidelidad, Completitud, 0-2) quedan en blanco para rellenarlas a mano.
- validacion_AAAAMMDD_HHMM.txt: la salida completa de cada pregunta, como en la consola.
Con --preguntas, el nombre lleva además el del archivo (preguntas_demo.csv -> validacion_demo_...).
"""

import argparse
from datetime import datetime

import pandas as pd

from src.app.asistente import Asistente
from src.app.consola import formatear
from src.config import cargar_config, ruta


def referencias(r):
    """Fuentes citadas con su número, en una celda."""
    return "\n".join(f"[{f.numero}] {f.cita}" + (f" — {f.url}" if f.url else "") for f in r.fuentes)


def main():
    argumentos = argparse.ArgumentParser(description="Validación de principio a fin")
    argumentos.add_argument("ids", nargs="*", help="ID de las preguntas (por defecto, todas)")
    argumentos.add_argument("--preguntas", help="CSV de preguntas, con las columnas de preguntas_validacion.csv "
                                               "(por defecto, rutas.preguntas_validacion)")
    argumentos.add_argument("--effort-generar", choices=["low", "medium", "high"],
                            help="effort de la generación solo para esta ejecución (para comparar)")
    argumentos.add_argument("--razonamiento-generar", choices=["adaptativo", "desactivado"],
                            help="razonamiento interno de la generación solo para esta ejecución")
    argumentos.add_argument("--razonamiento-comparar", choices=["adaptativo", "desactivado"],
                            help="razonamiento interno al generar comparaciones solo para esta ejecución")
    argumentos.add_argument("--razonamiento-interpretar", choices=["adaptativo", "desactivado"],
                            help="razonamiento interno del router solo para esta ejecución")
    args = argumentos.parse_args()
    config = cargar_config()
    if args.effort_generar:
        config["llm"]["effort_generar"] = args.effort_generar   # cargar_config() devuelve siempre este dict
    if args.razonamiento_generar:
        config["llm"]["razonamiento_generar"] = args.razonamiento_generar
    if args.razonamiento_comparar:
        config["llm"]["razonamiento_comparar"] = args.razonamiento_comparar
    if args.razonamiento_interpretar:
        config["llm"]["razonamiento_interpretar"] = args.razonamiento_interpretar
    llm = config["llm"]
    variante = (f"{llm['effort_generar']}_gen-{llm['razonamiento_generar']}"
                f"_comp-{llm['razonamiento_comparar']}_int-{llm['razonamiento_interpretar']}")
    archivo = ruta(args.preguntas) if args.preguntas else ruta(config["rutas"]["preguntas_validacion"])
    preguntas = pd.read_csv(archivo, dtype=str).fillna("")
    prefijo = "validacion" if not args.preguntas else f"validacion_{archivo.stem.removeprefix('preguntas_')}"
    if args.ids:
        preguntas = preguntas[preguntas["id"].isin(args.ids)]

    asistente = Asistente()
    marca = datetime.now().strftime("%Y%m%d_%H%M") + f"_{variante}"
    carpeta = ruta(config["rutas"]["resultados_validacion"])
    carpeta.mkdir(parents=True, exist_ok=True)
    filas, textos = [], []
    for _, p in preguntas.iterrows():
        r = asistente.responder(p["pregunta"])
        textos.append(f"{p['id']}\n{formatear(r)}\n")
        print(f"{p['id']}: {r.tipo}, {'abstención' if r.abstencion else f'{len(r.fuentes)} fuentes'}, "
              f"{len(r.alertas)} alertas, {r.reintentos} reintentos, {r.latencias['total']:.1f} s", flush=True)
        filas.append({
            "ID": p["id"], "Pregunta": p["pregunta"], "Tipo esperado": p["tipo"], "Tipo detectado": r.tipo,
            "Respuesta esperada": p["respuesta_esperada"], "Fuente esperada": p["fuente_esperada"],
            "Respuesta obtenida": r.texto, "Abstención": "sí" if r.abstencion else "no",
            "Referencias": referencias(r), "Suposiciones": "\n".join(r.suposiciones),
            "Alertas": "\n".join(r.alertas + ([r.motivo_abstencion] if r.motivo_abstencion else [])),
            "Latencia total (s)": round(r.latencias["total"], 2),
            "Latencia interpretar (s)": round(r.latencias["interpretar"], 2),
            "Latencia generar (s)": round(r.latencias["generar"], 2),
            "Coste (USD)": round(r.coste_usd, 5),
            "Reintentos verificador": r.reintentos,
            "Palabras": len(r.texto.split()),
            "Variante LLM": variante,
            "Corrección (0–2)": None, "Fidelidad (0–2)": None, "Completitud (0–2)": None,
            "Observaciones": p["notas"],
        })

    tabla = pd.DataFrame(filas)
    excel = carpeta / f"{prefijo}_{marca}.xlsx"
    tabla.to_excel(excel, index=False, sheet_name="validacion")
    texto = carpeta / f"{prefijo}_{marca}.txt"
    texto.write_text("\n".join(textos), encoding="utf-8")

    print("\nResumen:")
    resumen = tabla[["ID", "Tipo esperado", "Tipo detectado", "Abstención", "Latencia total (s)",
                     "Latencia generar (s)", "Coste (USD)", "Reintentos verificador", "Palabras"]].copy()
    resumen["Fuentes citadas"] = [len(f.split("\n")) if f else 0 for f in tabla["Referencias"]]
    resumen["Alertas"] = [len(a.split("\n")) if a else 0 for a in tabla["Alertas"]]
    print(resumen.to_string(index=False))
    print(f"\nLatencia total: media {tabla['Latencia total (s)'].mean():.1f} s, "
          f"máxima {tabla['Latencia total (s)'].max():.1f} s. Coste total: {tabla['Coste (USD)'].sum():.4f} $")
    print(f"Guardado: {excel}\n          {texto}")


if __name__ == "__main__":
    main()
