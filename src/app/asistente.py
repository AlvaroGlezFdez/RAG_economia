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
lectura) y responde a muchas preguntas. La consola y la interfaz web usan el mismo
responder(); la web le pasa además una función progreso(paso, estado, datos) para mostrar
cada paso en directo (interpretar, buscar, datos, redactar, verificar).

Cada pregunta recibe un identificador (Respuesta.id) que queda en el registro de auditoría
del LLM junto a cada llamada que origina (llm.ID_PREGUNTA).
"""

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from src.generacion.generar import abstencion, generar
from src.generacion.interpretar import interpretar
from src.generacion.llm import ID_PREGUNTA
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
    id: str = ""                                       # identificador en el registro de auditoría
    # Si se abstiene, qué capa la detiene: router (fuera de alcance), umbral (similitud),
    # datos (no hay cifras), umbral y datos, redactor (el LLM no encuentra respuesta en las
    # evidencias) o verificador (respuesta sin ninguna cita).
    capa_abstencion: str = ""


PASOS = ("interpretar", "buscar", "datos", "redactar", "verificar")


def nuevo_id():
    """AAAAMMDD-HHMMSS-xxxxxx: la fecha dice en qué archivo de auditoría están sus llamadas."""
    return f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"


class Asistente:
    def __init__(self):
        self.buscador = Buscador()
        self.con = abrir_base()      # read_only=True

    def responder(self, pregunta, progreso=None):
        """Responde a una pregunta. progreso(paso, estado, datos), opcional, recibe el avance:
        estado «inicio», «fin» (datos con duracion_s), «omitido» (el paso no hace falta) o «error»."""
        avisar = progreso or (lambda *args: None)
        id_pregunta = nuevo_id()
        marca = ID_PREGUNTA.set(id_pregunta)
        try:
            r = self._responder(pregunta, avisar)
        finally:
            ID_PREGUNTA.reset(marca)
        r.id = id_pregunta
        return r

    def _responder(self, pregunta, avisar):
        inicio = time.perf_counter()
        avisar("interpretar", "inicio", {})
        interp = interpretar(pregunta)
        campos = interp.campos
        r = Respuesta(pregunta, campos["tipo"], "", False, suposiciones=list(campos["suposiciones"]),
                      no_disponible=list(campos["no_disponible"]), consultas=interp.consultas,
                      coste_usd=interp.tokens.get("coste_usd", 0.0))
        r.elementos = [elemento for elemento, _ in interp.subconsultas]   # vacía si no compara
        r.latencias = {"interpretar": interp.latencia_s, "buscar": 0.0, "sql": 0.0, "generar": 0.0}
        if interp.motivo:
            r.alertas.append(f"Interpretación sin LLM ({interp.motivo}): se busca con la pregunta original.")
        avisar("interpretar", "fin", {"duracion_s": interp.latencia_s, "tipo": r.tipo, "elementos": r.elementos})

        if r.tipo == "fuera_de_alcance":
            return self._abstener(r, inicio, "router", "El router clasifica la pregunta como fuera de alcance "
                                  "(no trata de historia económica desde 1900 o pide una predicción).", avisar)

        if r.tipo in ("cualitativa", "mixta"):
            avisar("buscar", "inicio", {})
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
            avisar("buscar", "fin", {"duracion_s": r.latencias["buscar"], "evidencias": len(r.evidencias),
                                     "mejor_similitud": busqueda.mejor_similitud,
                                     "umbral": self.buscador.cfg["umbral_abstencion"]})
        else:
            avisar("buscar", "omitido", {})

        if r.tipo in ("cuantitativa", "mixta"):
            avisar("datos", "inicio", {})
            t = time.perf_counter()
            resultados, errores, suposiciones = ejecutar_todas(self.con, campos["consultas_numericas"])
            r.latencias["sql"] = time.perf_counter() - t
            r.suposiciones += suposiciones
            r.no_disponible += errores
            r.resultados = [x for x in resultados if not x.sin_datos]
            # Lo que falta en las consultas sin ningún dato se declara como no disponible.
            r.no_disponible += [f"{x.titulo}: {a}" for x in resultados if x.sin_datos for a in x.avisos]
            avisar("datos", "fin", {"duracion_s": r.latencias["sql"], "series": len(r.resultados),
                                    "observaciones": sum(len(x.filas) for x in r.resultados)})
        else:
            avisar("datos", "omitido", {})

        if not r.evidencias and not r.resultados:
            capa = {"cualitativa": "umbral", "cuantitativa": "datos"}.get(r.tipo, "umbral y datos")
            return self._abstener(r, inicio, capa, "No hay evidencias de texto por encima del umbral ni datos "
                                                   "numéricos para la pregunta.", avisar)

        g = generar(pregunta, r.evidencias, r.resultados, r.suposiciones, r.no_disponible, r.elementos, avisar)
        r.texto, r.fuentes, r.abstencion, r.reintentos = g.texto, g.fuentes, g.abstencion, g.reintentos
        r.alertas += g.alertas
        r.latencias["generar"] = g.latencia_s
        r.latencias.update(g.latencias)    # redactar y verificar (la web los muestra por separado)
        r.coste_usd += g.coste_usd
        if r.abstencion:
            fallo_llm = next((a for a in g.alertas if a.startswith("LLM no disponible")), "")
            sin_citas = any("ninguna cita" in a for a in g.alertas)
            if fallo_llm:
                r.capa_abstencion, r.motivo_abstencion = "llm no disponible", fallo_llm
            elif sin_citas:
                r.capa_abstencion = "verificador"
                r.motivo_abstencion = "La respuesta del LLM no tenía ninguna cita: el verificador la trata como abstención."
            else:
                r.capa_abstencion = "redactor"
                r.motivo_abstencion = ("El LLM no encuentra en las evidencias recuperadas respuesta a ninguna "
                                       "parte de la pregunta.")
        r.latencias["total"] = time.perf_counter() - inicio
        return r

    def _abstener(self, r, inicio, capa, motivo, avisar):
        r.texto, r.abstencion, r.motivo_abstencion, r.capa_abstencion = abstencion(), True, motivo, capa
        for paso in PASOS:
            if paso in ("redactar", "verificar") or (paso == "buscar" and capa == "router") or \
                    (paso == "datos" and capa == "router"):
                avisar(paso, "omitido", {})
        r.latencias["total"] = time.perf_counter() - inicio
        return r
