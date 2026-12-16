"""Interpretación de la pregunta y router (una sola llamada al LLM).

Una única llamada devuelve un JSON con:
- consulta_es / consulta_en: la pregunta reformulada para buscar, en español y en inglés.
  La búsqueda es bilingüe por el sesgo de idioma detectado en el índice (memoria, 5.6).
- subconsultas: si la pregunta compara o enumera varios elementos (crisis, países,
  periodos), una consulta de búsqueda por elemento. Así cada elemento recupera sus propias
  evidencias: con una sola consulta, el elemento con más textos parecidos se lleva todas.
- tipo: cualitativa | cuantitativa | mixta | fuera_de_alcance. Decide las rutas.
- consultas_numericas: para la parte numérica, qué indicador, ámbitos, periodo y operación.
  El LLM solo puede elegir ids del catálogo cerrado de DuckDB, que va en el prompt; nunca
  escribe SQL. El código valida los ids (src/recuperacion/consulta_numerica.py).
- suposiciones: interpretaciones que la respuesta debe declarar (p. ej., «Europa» → ECS).
- no_disponible: lo que la pregunta pide y no existe en el catálogo (p. ej., Andorra).

Los campos están en CAMPOS (nombre -> esquema JSON). El esquema que se envía a la API, la
validación y la lista del prompt se construyen a partir de ese diccionario: para añadir un
campo basta con añadir una entrada.

Se usa la salida estructurada de la API (output_config.format con el esquema). Aun así se
valida la respuesta y se reintenta una vez si no es válida. Si el LLM no está disponible,
se usa la pregunta original como consulta, como pregunta cualitativa y sin ruta numérica.
"""

import json
import time
from dataclasses import dataclass, field
from datetime import date

from src.config import cargar_config
from src.generacion.llm import ErrorLLM, llamar
from src.recuperacion.consulta_numerica import OPERACIONES, catalogo

TIPOS = ("cualitativa", "cuantitativa", "mixta", "fuera_de_alcance")

CAMPOS = {
    "consulta_es": {"type": "string", "description":
                    "La pregunta reformulada en español como consulta de búsqueda: una frase breve y "
                    "explícita, sin pronombres ambiguos, con los términos económicos, lugares y fechas de "
                    "la pregunta; sin listas de indicadores."},
    "consulta_en": {"type": "string", "description":
                    "La misma consulta traducida al inglés, con la terminología económica habitual en inglés."},
    "subconsultas": {"type": "array", "description":
                     "Solo si el tipo es cualitativa o mixta (las cuantitativas no buscan textos) y la "
                     "pregunta compara o enumera varios elementos (dos crisis, varios países, varios "
                     "periodos): consultas por elemento, en el orden de la pregunta, como máximo 6 en total. "
                     "Cada consulta trata SOLO de su elemento y del aspecto que la pregunta quiere comparar. "
                     "Si la pregunta pide diferencias entre episodios sin concretar el aspecto, crea dos "
                     "entradas por elemento, con el mismo «elemento»: una sobre sus causas y consecuencias y "
                     "otra sobre la política económica aplicada. Lista vacía si hay un solo elemento.",
                     "items": {"type": "object", "additionalProperties": False,
                               "required": ["elemento", "consulta_es", "consulta_en"],
                               "properties": {
                                   "elemento": {"type": "string",
                                                "description": "Nombre corto del elemento, p. ej. «crisis de 1929»."},
                                   "consulta_es": {"type": "string"},
                                   "consulta_en": {"type": "string"}}}},
    "tipo": {"type": "string", "enum": list(TIPOS), "description":
             "cualitativa: se responde con textos (causas, contexto, políticas, interpretaciones). "
             "cuantitativa: se responde con cifras de la base de datos. "
             "mixta: necesita textos (causas, contexto, explicación) y además cifras del catálogo; por "
             "ejemplo, comparar dos crisis o episodios históricos, que se explican con textos y se miden "
             "con indicadores. Si solo pide la evolución o la comparación de cifras, es cuantitativa. "
             "fuera_de_alcance: no trata de historia económica desde 1900, o pide una predicción "
             "o una cifra de un año futuro. Una pregunta de historia económica que pide un país o un "
             "dato que no está en el catálogo NO es fuera_de_alcance: clasifícala por su tipo."},
    "consultas_numericas": {"type": "array", "description":
                            "Solo si el tipo es cuantitativa o mixta; si no, lista vacía. Una entrada por "
                            "indicador. Usa solo ids del catálogo.",
                            "items": {"type": "object", "additionalProperties": False,
                                      "required": ["indicador_id", "ambito_ids", "anio_inicio", "anio_fin",
                                                   "operacion"],
                                      "properties": {
                                          "indicador_id": {"type": "string"},
                                          "ambito_ids": {"type": "array", "items": {"type": "string"}},
                                          "anio_inicio": {"type": "integer"},
                                          "anio_fin": {"type": "integer"},
                                          "operacion": {"type": "string", "enum": list(OPERACIONES)}}}},
    "suposiciones": {"type": "array", "items": {"type": "string"}, "description":
                     "Cada interpretación que hayas tenido que hacer (un agregado elegido para «Europa», un "
                     "periodo para «los años setenta», un indicador entre varios), escrita para el usuario."},
    "no_disponible": {"type": "array", "items": {"type": "string"}, "description":
                      "Lo que la pregunta pide y no está en el catálogo (un país, un indicador o un periodo "
                      "sin datos), explicado en una frase. Lista vacía si todo existe."},
}

ESQUEMA = {"type": "object", "properties": CAMPOS, "required": list(CAMPOS), "additionalProperties": False}


def texto_catalogo():
    """Catálogo cerrado para el prompt: ids, nombre, unidad, real/nominal, nivel/tasa, alias y años."""
    cat = catalogo()
    alias = cargar_config()["consulta_numerica"]["alias_indicadores"]
    lineas = ["INDICADORES (indicador_id | nombre | unidad | precios | tipo de medida | alias | ámbitos con datos):"]
    for i, ind in cat["indicadores"].items():
        cobertura = sorted((a, d, h) for (ii, a), (d, h) in cat["cobertura"].items() if ii == i)
        ambitos = ", ".join(f"{a} {d}-{h}" for a, d, h in cobertura)
        lineas.append(f"- {i} | {ind['nombre']} | {ind['unidad']} | {ind['precios']} | {ind['tipo_medida']} | "
                      f"{'; '.join(alias.get(i, []))} | {ambitos}")
    lineas.append("\nÁMBITOS (ambito_id | nombre | tipo | alias):")
    for a, amb in cat["ambitos"].items():
        lineas.append(f"- {a} | {amb['nombre']} | {amb['tipo']} | {'; '.join(amb['alias'] or [])}")
    return "\n".join(lineas)


def indicadores_anteriores_a(anio):
    """Indicadores con algún dato anterior a un año, con su nombre y su primer año (del
    catálogo, no escrito a mano)."""
    cat, primeros = catalogo(), {}
    for (i, _), (desde, _) in cat["cobertura"].items():
        if desde < anio:
            primeros[i] = min(desde, primeros.get(i, desde))
    return [f"{i} ({cat['indicadores'][i]['nombre']}, desde {d})" for i, d in sorted(primeros.items())]


def prompt_sistema():
    return f"""Eres el módulo de interpretación y enrutado de un sistema de consulta sobre historia económica desde 1900. Año actual: {date.today().year}.
Tu única tarea es analizar la pregunta del usuario y devolver el JSON pedido. No respondas a la pregunta ni añadas datos, cifras o hechos que no estén en ella.

Consultas de búsqueda (consulta_es, consulta_en):
- Conserva el significado, los lugares y las fechas de la pregunta; no amplíes su alcance ni añadas hechos.
- Si la pregunta usa siglas o nombres coloquiales, escribe también el nombre completo.

Tipo de pregunta y consultas numéricas:
- Las cifras salen de una base de datos con el catálogo de abajo. Solo puedes usar indicador_id y ambito_id que aparezcan en él, escritos exactamente igual. No inventes ids.
- Si la pregunta pide un indicador, un país o un periodo que no está en el catálogo, no lo sustituyas por otro: explícalo en no_disponible y no crees consulta numérica para él.
- Si un término es ambiguo («Europa», «Asia», «la zona euro»), elige el ámbito más razonable del catálogo y anótalo en suposiciones (por ejemplo: «Europa se interpreta como el agregado ECS, Europa y Asia central, del Banco Mundial»).
- Si hay varios indicadores para lo mismo (por ejemplo, inflación del Banco Mundial y de Eurostat), elige el más adecuado; el sistema añadirá los demás por su cuenta.
- operacion: valores (las cifras de cada año), variacion_entre_anios (cambio entre el primer y el último año), crecimiento_acumulado (crecimiento total de un periodo a partir de tasas anuales), comparar_ambitos (dos o más ámbitos en el mismo periodo).
- Si la pregunta no da periodo, usa el que se deduzca de ella y anótalo en suposiciones.
- Si la pregunta compara dos años concretos (no un periodo), usa variacion_entre_anios con esos dos años: así solo se leen esos años.
- Elige un indicador cuyos años con datos (columna final del catálogo) cubran el periodo pedido; si hay varios, el que mejor lo cubra. Para cualquier año anterior a 1960 usa solo estos indicadores, los únicos con datos tan antiguos: {'; '.join(indicadores_anteriores_a(1960))}. Por ejemplo, para el PIB anterior a 1947 solo existe el PIB real por habitante de Maddison (MPD_GDPPC).
- Si la pregunta trata de periodos separados (por ejemplo, dos crisis), crea una consulta por periodo, no una que los abarque todos.
- Las predicciones o cifras de años futuros son fuera_de_alcance.

Devuelve solo el JSON pedido, con estos campos:
{chr(10).join(f"- {nombre}: {esquema.get('description', '')}" for nombre, esquema in CAMPOS.items())}

{texto_catalogo()}"""


@dataclass
class Interpretacion:
    pregunta: str
    campos: dict            # un valor por cada clave de CAMPOS
    origen: str             # "llm" o "pregunta_original"
    motivo: str = ""        # por qué se usó la pregunta original, si es el caso
    latencia_s: float = 0.0
    tokens: dict = field(default_factory=dict)

    @property
    def consultas(self):
        """Consultas de búsqueda distintas (si coinciden, solo una)."""
        return list(dict.fromkeys(c for c in (self.campos["consulta_es"], self.campos["consulta_en"]) if c))

    @property
    def subconsultas(self):
        """[(elemento, [[consultas de un aspecto], ...])] de los elementos que compara la pregunta,
        en su orden. Vacía si la pregunta no compara al menos dos elementos."""
        elementos = {}
        for s in self.campos["subconsultas"]:
            consultas = list(dict.fromkeys(c for c in (s["consulta_es"], s["consulta_en"]) if c.strip()))
            if consultas:
                elementos.setdefault(s["elemento"].strip(), []).append(consultas)
        return list(elementos.items()) if len(elementos) >= 2 else []

    @property
    def tipo(self):
        return self.campos["tipo"]


def validar_valor(valor, esquema, nombre):
    """Validación del subconjunto de JSON Schema que usa CAMPOS (string, integer, array,
    object y enum). Lanza ValueError explicando qué falla."""
    tipos = {"string": str, "integer": int, "array": list, "object": dict}
    if not isinstance(valor, tipos[esquema["type"]]) or isinstance(valor, bool):
        raise ValueError(f"{nombre} debería ser {esquema['type']}")
    if "enum" in esquema and valor not in esquema["enum"]:
        raise ValueError(f"{nombre} = {valor!r} no está entre {esquema['enum']}")
    if esquema["type"] == "array":
        for i, elemento in enumerate(valor):
            validar_valor(elemento, esquema["items"], f"{nombre}[{i}]")
    if esquema["type"] == "object":
        for clave in esquema["required"]:
            if clave not in valor:
                raise ValueError(f"falta {nombre}.{clave}")
            validar_valor(valor[clave], esquema["properties"][clave], f"{nombre}.{clave}")


def validar(texto):
    datos = json.loads(texto)
    validar_valor(datos, ESQUEMA, "respuesta")
    # Una pregunta fuera de alcance puede venir sin consultas de búsqueda: no se va a buscar.
    if datos["tipo"] != "fuera_de_alcance":
        for nombre in ("consulta_es", "consulta_en"):
            if not datos[nombre].strip():
                raise ValueError(f"{nombre} está vacío")
    return {nombre: datos[nombre] for nombre in CAMPOS}


def por_defecto(pregunta):
    """Interpretación sin LLM: la pregunta original, solo por la ruta de textos."""
    return {"consulta_es": pregunta, "consulta_en": pregunta, "subconsultas": [], "tipo": "cualitativa",
            "consultas_numericas": [], "suposiciones": [], "no_disponible": []}


def interpretar(pregunta):
    """Una llamada al LLM (más un reintento si el JSON no es válido)."""
    inicio = time.perf_counter()
    mensajes = [{"role": "user", "content": pregunta}]
    motivo, tokens = "", {"entrada": 0, "salida": 0, "coste_usd": 0.0}
    for _ in range(2):
        try:
            respuesta = llamar("interpretar", prompt_sistema(), mensajes, esquema=ESQUEMA)
        except ErrorLLM as error:
            motivo = f"LLM no disponible: {error}"
            break   # un fallo de la API no se arregla repitiendo (el SDK ya reintenta)
        tokens["entrada"] += respuesta.tokens_entrada
        tokens["salida"] += respuesta.tokens_salida
        tokens["coste_usd"] += respuesta.coste_usd
        try:
            campos = validar(respuesta.texto)
        except ValueError as error:   # json.JSONDecodeError también es ValueError
            motivo = f"JSON no válido: {error}"
            continue
        return Interpretacion(pregunta, campos, "llm", latencia_s=time.perf_counter() - inicio, tokens=tokens)
    return Interpretacion(pregunta, por_defecto(pregunta), "pregunta_original", motivo,
                          time.perf_counter() - inicio, tokens)
