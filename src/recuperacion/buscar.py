"""Recuperación de evidencias en el índice vectorial (ruta documental).

Pasos para cada pregunta:
1. Interpretar: el LLM reformula la pregunta en español y en inglés
   (src/generacion/interpretar.py). Si no está disponible, se usa la pregunta original.
2. Embedding de las consultas (una o dos), normalizado como los del índice.
3. Búsqueda: hasta recuperacion.n_candidatos fragmentos por consulta en ChromaDB.
4. Fusión: si un fragmento sale con las dos consultas, se queda con su mejor similitud.
5. Diversificación: en orden de similitud, como máximo recuperacion.max_por_fuente
   fragmentos de una misma fuente, hasta recuperacion.top_k evidencias.
6. Abstención (primera capa): si la mejor similitud es menor que
   recuperacion.umbral_abstencion, el resultado se marca «sin evidencia» con el motivo.

Preguntas que comparan varios elementos (dos crisis, varios países): el router devuelve
subconsultas por elemento (una por aspecto si la pregunta pide diferencias sin concretar:
causas y consecuencias, y política económica). Con una sola consulta, el elemento con más
textos parecidos se lleva todas las evidencias (en V03, la crisis de 2008 dejaba fuera a
la de 1929). Por eso, si hay dos o más elementos, los pasos 3-5 se hacen para cada uno por
separado:
- Cuota: max(recuperacion.min_por_subconsulta, top_k // elementos) evidencias por elemento.
- Umbral: el del paso 6 se aplica a cada elemento; un elemento sin ningún fragmento por
  encima del umbral se declara como no disponible.
- Fusión: la misma que entre las consultas en español e inglés. Un fragmento que sale para
  varios elementos se asigna solo a aquel con el que tiene más similitud.
- Aspectos: dentro de un elemento, los candidatos se toman alternando entre sus aspectos
  (el 1.º de cada uno, luego el 2.º…). Con una sola lista por similitud, los textos
  generales sobre una crisis dejaban fuera los de su política económica.
- Diversificación: común a todos los elementos, con max_por_fuente_comparacion (1)
  fragmentos por documento en total: con pocas plazas por elemento, dos fragmentos del mismo
  artículo dejaban fuera otra fuente (memoria 6.7).
- Si sobran plazas hasta top_k, se rellenan con los mejores candidatos restantes que
  superen el umbral.

No se conecta a internet salvo la llamada al LLM del paso 1 (que no recupera información:
solo reformula la pregunta).
"""

import time
from dataclasses import dataclass, field

from src.config import cargar_config
from src.generacion.interpretar import interpretar
from src.indexacion.indexar import cargar_indice


def cita(meta):
    """Cita legible: '[P12] Título, p. 18' / '[WIKI_X] Artículo › Sección' / '[D1] Título (autor, año)'."""
    if meta.get("pagina"):
        lugar = f"{'pp.' if '–' in meta['pagina'] else 'p.'} {meta['pagina']}"
        return f"[{meta['fuente_id']}] {meta['titulo']}, {lugar}"
    if meta.get("seccion"):
        return f"[{meta['fuente_id']}] {meta['seccion']}"
    return f"[{meta['fuente_id']}] {meta['titulo']} ({meta['autor_institucion']}, {meta.get('anio', 's. f.')})"


@dataclass
class Evidencia:
    id: str
    texto: str
    metadatos: dict
    similitud: float
    consulta: str           # consulta con la que obtuvo su mejor similitud
    elemento: str = ""      # elemento de la comparación para el que se recuperó (subconsultas)

    @property
    def fuente_id(self):
        return self.metadatos["fuente_id"]

    @property
    def cita(self):
        return cita(self.metadatos)


@dataclass
class ResultadoBusqueda:
    pregunta: str
    consultas: list
    origen_consultas: str           # "llm" o "pregunta_original"
    evidencias: list
    sin_evidencia: bool
    motivo: str
    latencias: dict = field(default_factory=dict)   # segundos: interpretar, embedding, busqueda
    subconsultas: list = field(default_factory=list)  # [(elemento, [[consultas]], n evidencias, mejor similitud)]
    avisos: list = field(default_factory=list)        # elementos sin evidencias por encima del umbral

    @property
    def mejor_similitud(self):
        return self.evidencias[0].similitud if self.evidencias else 0.0


class Buscador:
    """Carga el índice y el modelo de embeddings una sola vez y atiende muchas búsquedas."""

    def __init__(self):
        config = cargar_config()
        self.cfg = config["recuperacion"]
        self.prefijo = config["embeddings"]["prefijo_consulta"]
        self.coleccion, self.modelo = cargar_indice()

    def candidatos(self, consultas, n):
        """Hasta n fragmentos por consulta, fusionados por id con su mejor similitud y
        ordenados de mayor a menor. Devuelve (candidatos, segundos_embedding, segundos_busqueda)."""
        inicio = time.perf_counter()
        vectores = self.modelo.encode([self.prefijo + c for c in consultas],
                                      normalize_embeddings=True, convert_to_numpy=True)
        t_embedding = time.perf_counter() - inicio

        inicio = time.perf_counter()
        resultado = self.coleccion.query(query_embeddings=vectores, n_results=n,
                                         include=["documents", "metadatas", "distances"])
        t_busqueda = time.perf_counter() - inicio

        mejores = {}
        for i, consulta in enumerate(consultas):
            for id_, texto, meta, distancia in zip(resultado["ids"][i], resultado["documents"][i],
                                                    resultado["metadatas"][i], resultado["distances"][i]):
                similitud = 1 - distancia   # ChromaDB en espacio coseno devuelve 1 - similitud
                if id_ not in mejores or similitud > mejores[id_].similitud:
                    mejores[id_] = Evidencia(id_, texto, meta, similitud, consulta)
        ordenados = sorted(mejores.values(), key=lambda e: e.similitud, reverse=True)
        return ordenados, t_embedding, t_busqueda

    def diversificar(self, candidatos):
        """En orden de similitud, como máximo max_por_fuente por fuente, hasta top_k."""
        elegidas, por_fuente = [], {}
        for evidencia in candidatos:
            if por_fuente.get(evidencia.fuente_id, 0) < self.cfg["max_por_fuente"]:
                elegidas.append(evidencia)
                por_fuente[evidencia.fuente_id] = por_fuente.get(evidencia.fuente_id, 0) + 1
                if len(elegidas) == self.cfg["top_k"]:
                    break
        return elegidas

    @staticmethod
    def alternar(listas):
        """Intercala listas de candidatos (1.º de cada lista, 2.º de cada lista…), sin repetir."""
        vistos, resultado = set(), []
        for fila in range(max((len(l) for l in listas), default=0)):
            for lista in listas:
                if fila < len(lista) and lista[fila].id not in vistos:
                    vistos.add(lista[fila].id)
                    resultado.append(lista[fila])
        return resultado

    def por_elementos(self, subconsultas):
        """Recuperación con una cuota de evidencias por elemento (ver la cabecera del módulo).
        subconsultas: [(elemento, [[consultas de un aspecto], ...])].
        Devuelve (evidencias, resumen por elemento, avisos, segundos_embedding, segundos_busqueda)."""
        umbral, max_fuente, top_k = (self.cfg["umbral_abstencion"], self.cfg["max_por_fuente_comparacion"],
                                     self.cfg["top_k"])
        cuota = max(self.cfg["min_por_subconsulta"], top_k // len(subconsultas))
        elegidas, por_fuente, vistos, resumen, avisos, restantes = [], {}, set(), [], [], []
        t_embedding = t_busqueda = 0.0

        def admitir(evidencia):
            if evidencia.id in vistos or por_fuente.get(evidencia.fuente_id, 0) >= max_fuente:
                return False
            vistos.add(evidencia.id)
            por_fuente[evidencia.fuente_id] = por_fuente.get(evidencia.fuente_id, 0) + 1
            elegidas.append(evidencia)
            return True

        por_elemento, mejor_elemento = [], {}   # fragmento -> (similitud, elemento) con el que más se parece
        for elemento, aspectos in subconsultas:
            listas = []
            for consultas in aspectos:
                candidatos, t_e, t_b = self.candidatos(consultas, self.cfg["n_candidatos"])
                t_embedding, t_busqueda = t_embedding + t_e, t_busqueda + t_b
                listas.append(candidatos)
                for c in candidatos:
                    if c.id not in mejor_elemento or c.similitud > mejor_elemento[c.id][0]:
                        mejor_elemento[c.id] = (c.similitud, elemento)
            por_elemento.append((elemento, aspectos, listas))

        for elemento, aspectos, listas in por_elemento:
            candidatos = sorted({c.id: c for l in listas for c in l}.values(), key=lambda e: e.similitud, reverse=True)
            utiles = self.alternar([[c for c in l if c.similitud >= umbral and mejor_elemento[c.id][1] == elemento]
                                    for l in listas])
            for c in utiles:
                c.elemento = elemento
            n = 0
            for c in utiles:
                if n == cuota:
                    break
                n += admitir(c)
            restantes += utiles
            mejor = candidatos[0].similitud if candidatos else 0.0
            resumen.append((elemento, aspectos, n, mejor))
            if not utiles:
                avisos.append(f"No hay textos sobre «{elemento}» por encima del umbral de similitud "
                              f"(mejor similitud {mejor:.3f}, umbral {umbral}).")

        for c in sorted(restantes, key=lambda e: e.similitud, reverse=True):
            if len(elegidas) >= top_k:
                break
            admitir(c)
        return elegidas, resumen, avisos, t_embedding, t_busqueda

    def buscar(self, pregunta, usar_llm=True, interpretacion=None):
        """Recupera las evidencias de una pregunta. Si se pasa la interpretación (ya hecha por
        el router), no se vuelve a llamar al LLM. Con usar_llm=False se busca solo con la
        pregunta original (útil para comparar)."""
        if usar_llm:
            interpretacion = interpretacion or interpretar(pregunta)
            consultas, origen = interpretacion.consultas, interpretacion.origen
            t_interpretar = interpretacion.latencia_s
            aviso = f" ({interpretacion.motivo})" if interpretacion.motivo else ""
        else:
            consultas, origen, t_interpretar, aviso = [pregunta], "pregunta_original", 0.0, ""

        umbral = self.cfg["umbral_abstencion"]
        subconsultas = interpretacion.subconsultas if usar_llm else []
        if len(subconsultas) >= 2:
            evidencias, resumen, avisos, t_embedding, t_busqueda = self.por_elementos(subconsultas)
            mejor = max((x[3] for x in resumen), default=0.0)
        else:
            candidatos, t_embedding, t_busqueda = self.candidatos(consultas, self.cfg["n_candidatos"])
            evidencias, resumen, avisos = self.diversificar(candidatos), [], []
            mejor = evidencias[0].similitud if evidencias else 0.0

        sin_evidencia = mejor < umbral or not evidencias
        motivo = (f"La mejor similitud ({mejor:.3f}) es menor que el umbral de abstención ({umbral})."
                  if sin_evidencia else "") + aviso
        return ResultadoBusqueda(pregunta, consultas, origen, evidencias, sin_evidencia, motivo.strip(),
                                 {"interpretar": t_interpretar, "embedding": t_embedding,
                                  "busqueda": t_busqueda}, resumen, avisos)
