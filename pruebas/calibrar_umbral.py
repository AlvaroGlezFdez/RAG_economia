"""Calibración del umbral de abstención por similitud (primera capa de abstención).

Uso (desde la raíz del proyecto, con el índice construido y ANTHROPIC_API_KEY definida):
    python -m pruebas.calibrar_umbral

1. Ejecuta la recuperación completa (interpretación con el LLM, búsqueda bilingüe,
   fusión y diversificación) sobre las preguntas de pruebas/preguntas_validacion.csv.
2. Muestra, por pregunta, la mejor similitud, cuántas fuentes distintas hay en el Top-k
   y en qué idiomas, y si se abstendría con el umbral actual de config.yaml.
3. Agrupa por tipo de pregunta y propone un umbral a partir de los datos: el punto medio
   entre la peor de las preguntas que deben responderse y la mejor de las preguntas de
   abstención que quedan por debajo de ella. Indica qué preguntas de abstención no se
   separan por similitud (esas tendrán que atraparlas las otras capas).
4. Compara, para pruebas_indice.comparar, el Top-k de antes (pregunta original, una sola
   consulta, sin diversificar) con el de ahora: fuentes e idiomas.

Hace una llamada al LLM por pregunta (queda en logs/llm_AAAA-MM-DD.jsonl).
"""

from collections import Counter

import pandas as pd

from src.config import cargar_config, ruta
from src.recuperacion.buscar import Buscador


def idiomas(evidencias):
    cuenta = Counter(e.metadatos.get("idioma", "?") for e in evidencias)
    return " ".join(f"{idioma}:{n}" for idioma, n in sorted(cuenta.items()))


def fuentes(evidencias):
    return len({e.fuente_id for e in evidencias})


def imprimir_top(titulo, evidencias):
    print(f"  {titulo}: {fuentes(evidencias)} fuentes distintas, idiomas {idiomas(evidencias)}")
    for puesto, e in enumerate(evidencias, 1):
        print(f"    {puesto}. sim {e.similitud:.3f}  [{e.metadatos.get('idioma', '?')}] {e.cita}")


def main():
    config = cargar_config()
    cfg = config["recuperacion"]
    umbral = cfg["umbral_abstencion"]
    buscador = Buscador()
    buscador.candidatos(["calentamiento"], 1)   # la primera llamada al modelo inicializa recursos
    preguntas = pd.read_csv(ruta(config["rutas"]["preguntas_validacion"]), dtype=str)

    print(f"Recuperación: {cfg['n_candidatos']} candidatos por consulta, máximo {cfg['max_por_fuente']} "
          f"por fuente, Top-{cfg['top_k']}, umbral actual {umbral}\n")
    filas, resultados = [], {}
    for _, p in preguntas.iterrows():
        r = buscador.buscar(p["pregunta"])
        resultados[p["id"]] = r
        filas.append({"id": p["id"], "tipo": p["tipo"], "mejor_sim": round(r.mejor_similitud, 3),
                      "fuentes": fuentes(r.evidencias), "idiomas": idiomas(r.evidencias),
                      "abstiene": "sí" if r.sin_evidencia else "no", "origen": r.origen_consultas,
                      "t_interpretar": r.latencias["interpretar"], "t_embedding": r.latencias["embedding"],
                      "t_busqueda": r.latencias["busqueda"]})
        print(f"{p['id']} ({p['tipo']}): {p['pregunta']}")
        for consulta in r.consultas:
            print(f"    consulta: {consulta}")
        print(f"    mejor sim {r.mejor_similitud:.3f} | {fuentes(r.evidencias)} fuentes | "
              f"idiomas {idiomas(r.evidencias)} | abstiene: {'sí' if r.sin_evidencia else 'no'}"
              f"{' | ' + r.motivo if r.motivo else ''}")

    tabla = pd.DataFrame(filas)
    print("\nPor pregunta:")
    print(tabla[["id", "tipo", "mejor_sim", "fuentes", "idiomas", "abstiene", "origen"]].to_string(index=False))

    print("\nPor tipo (mejor similitud):")
    resumen = tabla.groupby("tipo").agg(preguntas=("id", "count"), minima=("mejor_sim", "min"),
                                        media=("mejor_sim", "mean"), maxima=("mejor_sim", "max"),
                                        fuentes_media=("fuentes", "mean"))
    print(resumen.round(3).to_string())

    # Propuesta: separar las preguntas de abstención de las que deben responderse.
    responder = tabla[tabla["tipo"] != "abstencion"]
    abstencion = tabla[tabla["tipo"] == "abstencion"]
    peor_valida = responder.loc[responder["mejor_sim"].idxmin()]
    debajo = abstencion[abstencion["mejor_sim"] < peor_valida["mejor_sim"]]
    encima = abstencion[abstencion["mejor_sim"] >= peor_valida["mejor_sim"]]
    print("\nPropuesta de umbral:")
    print(f"  Peor pregunta que debe responderse: {peor_valida['id']} ({peor_valida['tipo']}) "
          f"con {peor_valida['mejor_sim']:.3f}")
    if debajo.empty:
        print("  Ninguna pregunta de abstención queda por debajo: la similitud no separa ninguna.")
    else:
        mejor_abst = debajo.loc[debajo["mejor_sim"].idxmax()]
        propuesto = round((mejor_abst["mejor_sim"] + peor_valida["mejor_sim"]) / 2, 2)
        print(f"  Mejor pregunta de abstención por debajo: {mejor_abst['id']} con {mejor_abst['mejor_sim']:.3f}")
        print(f"  Umbral propuesto (punto medio, redondeado): {propuesto}  "
              f"(margen {propuesto - mejor_abst['mejor_sim']:.3f} por abajo y "
              f"{peor_valida['mejor_sim'] - propuesto:.3f} por arriba)")
        print(f"  Separa: {', '.join(debajo['id'])}")
    if not encima.empty:
        print(f"  No separa (similitud igual o mayor que preguntas válidas): "
              f"{', '.join(f'{f.id} ({f.mejor_sim:.3f})' for f in encima.itertuples())}")

    print("\nLatencia media por paso (s): " + ", ".join(
        f"{paso} {tabla['t_' + paso].mean():.3f}" for paso in ("interpretar", "embedding", "busqueda")))

    print("\nAntes / después (Top-%d):" % cfg["top_k"])
    for pid in config["pruebas_indice"]["comparar"]:
        fila = preguntas.set_index("id").loc[pid]
        antes, _, _ = buscador.candidatos([fila["pregunta"]], cfg["top_k"])
        print(f"\n{pid}: {fila['pregunta']}")
        imprimir_top("Antes (pregunta original, sin diversificar)", antes[:cfg["top_k"]])
        imprimir_top("Después (bilingüe y diversificada)", resultados[pid].evidencias)


if __name__ == "__main__":
    main()
