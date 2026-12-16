"""Orquestador: de la pregunta a la respuesta con citas.

1. Interpretar y enrutar (una llamada al LLM): consultas de búsqueda, tipo de pregunta,
   consultas numéricas, suposiciones y lo que no está disponible.
2. Según el tipo:
   - fuera_de_alcance → abstención directa, sin más llamadas al LLM.
   - cualitativa → ruta de textos (ChromaDB), con la abstención por similitud (capa 1).
     Si la pregunta compara varios elementos, se busca por separado para cada uno.
   - cuantitativa → ruta numérica (DuckDB, SQL parametrizado y cálculos en Python).
   - mixta → las dos rutas.
3. Si no hay ni evidencias de texto ni datos numéricos → abstención directa.
4. Generar la respuesta con citas (segunda llamada al LLM) y verificarla; si tiene números
   sin respaldo, se regenera una vez.

Se crea una sola vez (carga el índice, el modelo de embeddings y abre DuckDB en solo
lectura) y responde a muchas preguntas.
"""

import time
from dataclasses import dataclass, field

from src.generacion.generar import abstencion, generar
from src.generacion.interpretar import interpretar
from src.recuperacion.buscar import Buscador
from src.recuperacion.consulta_numerica import abrir_base, ejecutar_todas


@dataclass
class Respuesta:
    pregunta: str
    tipo: str
    texto: str
    abstencion: bool
    fuentes: list = field(default_factory=list)        # Fuente (generar.py), con su cited_text
    resultados: list = field(default_factory=list)     # ResultadoNumerico usados (tablas de cifras)
    evidencias: list = field(default_factory=list)     # Evidencia de texto enviadas al LLM
    suposiciones: list = field(default_factory=list)
    no_disponible: list = field(default_factory=list)
    alertas: list = field(default_factory=list)
    consultas: list = field(default_factory=list)      # consultas de búsqueda usadas
    motivo_abstencion: str = ""
    latencias: dict = field(default_factory=dict)      # s: interpretar, buscar, sql, generar, total
    coste_usd: float = 0.0
    elementos: list = field(default_factory=list)      # elementos que compara la pregunta
    busqueda_por_elemento: list = field(default_factory=list)  # (elemento, consultas, n, mejor similitud)
    reintentos: int = 0                                # regeneraciones pedidas por el verificador


class Asistente:
    def __init__(self):
        self.buscador = Buscador()
        self.con = abrir_base()      # read_only=True

    def responder(self, pregunta):
        inicio = time.perf_counter()
        interp = interpretar(pregunta)
        campos = interp.campos
        r = Respuesta(pregunta, campos["tipo"], "", False, suposiciones=list(campos["suposiciones"]),
                      no_disponible=list(campos["no_disponible"]), consultas=interp.consultas,
                      coste_usd=interp.tokens.get("coste_usd", 0.0))
        r.elementos = [elemento for elemento, _ in interp.subconsultas]   # vacía si no compara
        r.latencias = {"interpretar": interp.latencia_s, "buscar": 0.0, "sql": 0.0, "generar": 0.0}
        if interp.motivo:
            r.alertas.append(f"Interpretación sin LLM ({interp.motivo}): se busca con la pregunta original.")

        if r.tipo == "fuera_de_alcance":
            return self._abstener(r, inicio, "El router clasifica la pregunta como fuera de alcance (no trata "
                                             "de historia económica desde 1900 o pide una predicción).")

        if r.tipo in ("cualitativa", "mixta"):
            busqueda = self.buscador.buscar(pregunta, interpretacion=interp)
            r.latencias["buscar"] = busqueda.latencias["embedding"] + busqueda.latencias["busqueda"]
            r.busqueda_por_elemento = busqueda.subconsultas
            if busqueda.sin_evidencia:
                r.alertas.append(f"Capa 1 (similitud): {busqueda.motivo}")
            else:
                r.evidencias = busqueda.evidencias
                # Un elemento de la comparación sin textos se declara (la respuesta lo dirá).
                r.alertas += [f"Capa 1 (similitud): {a}" for a in busqueda.avisos]
                r.no_disponible += busqueda.avisos

        if r.tipo in ("cuantitativa", "mixta"):
            t = time.perf_counter()
            resultados, errores, suposiciones = ejecutar_todas(self.con, campos["consultas_numericas"])
            r.latencias["sql"] = time.perf_counter() - t
            r.suposiciones += suposiciones
            r.no_disponible += errores
            r.resultados = [x for x in resultados if not x.sin_datos]
            # Lo que falta en las consultas sin ningún dato se declara como no disponible.
            r.no_disponible += [f"{x.titulo}: {a}" for x in resultados if x.sin_datos for a in x.avisos]

        if not r.evidencias and not r.resultados:
            return self._abstener(r, inicio, "No hay evidencias de texto por encima del umbral ni datos "
                                             "numéricos para la pregunta.")

        g = generar(pregunta, r.evidencias, r.resultados, r.suposiciones, r.no_disponible, r.elementos)
        r.texto, r.fuentes, r.abstencion, r.reintentos = g.texto, g.fuentes, g.abstencion, g.reintentos
        r.alertas += g.alertas
        r.latencias["generar"] = g.latencia_s
        r.coste_usd += g.coste_usd
        r.latencias["total"] = time.perf_counter() - inicio
        return r

    def _abstener(self, r, inicio, motivo):
        r.texto, r.abstencion, r.motivo_abstencion = abstencion(), True, motivo
        r.latencias["total"] = time.perf_counter() - inicio
        return r
