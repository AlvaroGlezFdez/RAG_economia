"""Generación de la respuesta con citas (segunda llamada al LLM por pregunta, más un
posible reintento).

Las evidencias se pasan a la API como bloques search_result con las citas activadas:
- cada fragmento de texto es un bloque (source = fragmento_id, title = cita legible);
- cada resultado numérico es un bloque (source = indicador·ámbitos·fuente, title legible),
  con una línea por unidad citable: metadatos, cada valor, cada cálculo y cada aviso. Las
  cifras van ya redondeadas por el código y con la unidad en español.
Así la API devuelve, en cada trozo de la respuesta, qué bloque lo respalda y el texto
literal citado (cited_text), y el código puede comprobar que las citas existen.

Las citas nativas tienden a ser literales: el modelo parafrasea un dato y a continuación
reproduce, dentro del trozo citado, la frase o la línea de datos de la fuente («creció un
2,7 % en 2019 Mundo, 2019: 2,7 % de variación anual [1]»). El prompt no lo evita, así que
con_marcas() quita del texto mostrado esas copias cuando repiten lo que se acaba de decir y
deja solo la marca [n]; el texto literal sigue en la lista de fuentes citadas (cited_text).
Si la copia de una línea de datos sí aporta la cifra, se reformula con una plantilla
(«España, 2009: 17,9 % de la población activa» -> «17,9 % de la población activa en 2009»);
las cifras no cambian. Al final se corrigen dos fallos de redacción con cifras (tasas_negativas:
«creció un -2,6 %» -> «cayó un 2,6 %»; contracciones: «a el 19,9 %» -> «al 19,9 %») y, ya en
generar(), se quita el primer párrafo si solo repite las suposiciones (quitar_suposiciones), que
la interfaz y la consola muestran aparte.

Si el modelo escribe una cifra en un trozo sin cita y esa cifra está en una línea de datos o de
cálculo (con su año en el trozo), enlazar_cifras() le pone la marca [n] de ese bloque.

Después, el verificador (verificar.py) comprueba los números y que haya citas. Si hay
números sin respaldo (o, con verificador.reintentar_si_cifras_sin_cita, cifras sin cita, o
frases copiadas en inglés de una fuente), se regenera UNA vez, añadiendo al mensaje qué
falla. Si siguen apareciendo números sin respaldo, la respuesta se muestra con un aviso visible.

Nunca se abstiene si hay datos válidos: si hay resultados numéricos y la respuesta llega sin
citas o como abstención, se pide UNA vez que cite las líneas de datos; si tampoco lo hace, se
muestra una respuesta construida en código con los valores tal cual (respuesta_desde_datos).

generar() puede avisar del avance (parámetro progreso, lo usa la interfaz web): «redactar»
es la primera llamada al LLM y «verificar», la comprobación y el posible reintento.
"""

import re
import time
from dataclasses import dataclass, field

from src.config import cargar_config
from src.generacion.llm import ErrorLLM, llamar
from src.generacion.verificar import cifras_sin_cita, numeros, numeros_sin_respaldo, respaldado, valores_de
from src.recuperacion.consulta_numerica import catalogo, decimales_evidencia, numero

AVISO_SIN_VERIFICAR = "Atención: las siguientes cifras no se han podido verificar en las fuentes: {}."
APARTADO_NO_RESPONDIDO = "Lo que no se puede responder con las fuentes disponibles"


def abstencion():
    return cargar_config()["mensajes"]["abstencion"]


def prompt_sistema():
    return f"""Eres el asistente de «La memoria económica», un sistema de consulta sobre historia económica desde 1900. Escribes para un investigador, en un español natural y preciso, como en un buen informe de historia económica. Respondes usando SOLO la información de los resultados de búsqueda que recibes en el mensaje: fragmentos de documentos y resultados numéricos obtenidos de una base de datos.

Reglas:
1. Responde siempre en español, aunque las fuentes estén en inglés.
2. Usa solo la información de los resultados de búsqueda. No añadas conocimiento propio: ni fechas, ni cifras, ni nombres, ni explicaciones que no estén en ellos.
3. Cita siempre: cada afirmación y cada cifra debe ir en una frase con su cita; parafrasear no impide citar. No escribas referencias a mano («[1]», «(2-1)», nombres de documentos): el sistema añade las citas.
4. Redacta con tus palabras: la frase que lleva la cita es tuya, y la cita ya enlaza el texto exacto de la fuente. No copies frases de las fuentes (si están en inglés, la frase citada va en español) ni reproduzcas las líneas de datos: en lugar de «España, 2009: 17,9 % de la población activa», escribe «en 2009 el paro alcanzó el 17,9 % de la población activa». No repitas una idea ya escrita.
5. Cifras: escríbelas tal como vienen (ya están redondeadas), con su unidad, su periodo, su ámbito y, si lo tiene, su año base. Si son reales o nominales, indícalo; si los precios «no aplican», no menciones ni los precios ni el año base.
6. No hagas cálculos propios (restas, porcentajes, medias, comparaciones numéricas). Usa solo los cálculos que vienen hechos, en las líneas que empiezan por «Cálculo:», expresados como vienen y en positivo («2,7 puntos porcentuales menos que…»), sin dobles negaciones ni diferencias negativas. Una tasa negativa se expresa con el verbo y la cifra sin signo: «el PIB cayó un 2,6 % en 2009» o «se contrajo un 2,6 %», nunca «creció un -2,6 %» ni «cayó a un -2,6 %».
7. Si una misma magnitud aparece de varias fuentes o con varias definiciones, preséntalas por separado, cada una con su fuente y su definición, sin elegir una en silencio.
8. Si el mensaje indica suposiciones (qué agregado se usa para «Europa», qué indicador, qué periodo), tenlas en cuenta al redactar, pero no las repitas: el sistema ya las muestra aparte, encima de la respuesta. Empieza directamente por la respuesta.
9. Si solo puedes responder una parte, termina con un apartado breve titulado «{APARTADO_NO_RESPONDIDO}» con los datos que faltan. Omítelo si se ha respondido todo.
10. Solo si no puedes responder a ninguna parte de la pregunta, responde exactamente «{abstencion()}», sin añadir nada más.
11. Habla de la economía, no del sistema ni de tu proceso: no menciones las evidencias, los resultados de búsqueda, «las fuentes», las suposiciones o hipótesis «indicadas» o «de partida», los títulos o identificadores de los documentos, ni lo que has calculado o dejado de calcular.
12. Extensión: entre 150 y 250 palabras como máximo. Si la pregunta compara varios elementos (crisis, países, periodos), hasta 350 como máximo, con un apartado breve por elemento que recoja lo que los resultados dicen de sus causas, de la política económica aplicada y de sus consecuencias, y una síntesis final de las diferencias. Es un límite estricto: selecciona lo más relevante en lugar de enumerarlo todo. Sin introducción ni despedida. Puedes usar viñetas."""


@dataclass
class Fuente:
    numero: int
    cita: str
    url: str
    citado: list = field(default_factory=list)   # cited_text literal devuelto por la API
    source: str = ""        # id del bloque citado: fragmento_id o indicador·ámbitos·fuente


@dataclass
class RespuestaGenerada:
    texto: str                  # con marcas [1], [2]… (y el aviso de cifras sin verificar, si lo hay)
    fuentes: list               # Fuente, en el orden de las marcas
    abstencion: bool
    alertas: list
    latencia_s: float = 0.0
    coste_usd: float = 0.0
    tokens: dict = field(default_factory=dict)
    reintentos: int = 0         # regeneraciones pedidas por el verificador (0 o 1)
    latencias: dict = field(default_factory=dict)   # s: redactar (1.ª llamada), verificar (con el reintento)


@dataclass
class Borrador:
    """Una respuesta del LLM ya revisada por el verificador."""
    texto: str
    fuentes: list
    abstencion: bool
    sin_respaldo: list          # números que no aparecen en las evidencias ni en los cálculos
    sin_cita: list              # cifras escritas fuera de cualquier trozo citado
    sin_citas: bool = False     # la respuesta no tenía ninguna cita (se trata como abstención)
    en_ingles: list = field(default_factory=list)   # trozos citados copiados en inglés de la fuente


def bloques_evidencia(evidencias, resultados):
    """Bloques search_result y, en el mismo orden, sus datos (cita legible, URL)."""
    bloques, datos = [], []
    for e in evidencias:
        bloques.append({"type": "search_result", "source": e.id, "title": e.cita,
                        "content": [{"type": "text", "text": e.texto}], "citations": {"enabled": True}})
        datos.append({"cita": e.cita, "url": e.metadatos.get("url", ""), "numerico": False, "source": e.id})
    for r in resultados:
        bloques.append({"type": "search_result", "source": r.source, "title": r.titulo,
                        "content": [{"type": "text", "text": linea} for linea in r.lineas()],
                        "citations": {"enabled": True}})
        datos.append({"cita": r.titulo, "url": r.fuente["url"], "numerico": True, "source": r.source,
                      "lineas": r.lineas()})
    return bloques, datos


def mensaje_usuario(pregunta, suposiciones, no_disponible, elementos):
    partes = [f"Pregunta: {pregunta}"]
    if elementos:
        # Sin razonamiento interno (llm.razonamiento_comparar), el modelo a veces se saltaba la
        # política económica de un elemento; con el guion explícito los trata todos igual (memoria 7.9).
        # La síntesis tendía a aproximar cifras («superó el 20 %»), que el verificador rechaza.
        partes.append("La pregunta compara estos elementos: " + "; ".join(elementos) + ". Escribe un apartado "
                      "breve por elemento (dos o tres frases) con lo que digan los resultados de sus causas, la "
                      "política económica aplicada y sus consecuencias, con sus cifras principales (cada una en una frase con la cita de su línea de datos), y termina con "
                      "una síntesis de dos o tres frases sobre las diferencias, sin redondear ni aproximar cifras. "
                      "Máximo 350 palabras en total.")
    if suposiciones:
        partes.append("Suposiciones (ya se muestran aparte: tenlas en cuenta, pero no las repitas):\n"
                      + "\n".join(f"- {s}" for s in suposiciones))
    if no_disponible:
        partes.append("Datos no disponibles (inclúyelos en el apartado final):\n"
                      + "\n".join(f"- {s}" for s in no_disponible))
    return "\n\n".join(partes)


def mensaje_revision(sin_respaldo, sin_cita, en_ingles=()):
    partes = ["Revisión de una versión anterior de esta respuesta."]
    if sin_respaldo:
        partes.append(f"Contenía estas cifras, que no aparecen en los resultados de búsqueda ni en sus cálculos: "
                      f"{', '.join(sin_respaldo)}. Quítalas o, si de verdad están en un resultado, cítalo.")
    if sin_cita:
        partes.append(f"Estas cifras aparecían sin cita: {', '.join(sin_cita)}. Cada cifra debe ir en una frase "
                      "con la cita del resultado que la contiene.")
    if en_ingles:
        partes.append("Copiaba en inglés el texto de una fuente: " + "; ".join(f"«{t}»" for t in en_ingles)
                      + ". Redáctalo en español con tus palabras, con su cita.")
    partes.append("Escribe de nuevo la respuesta completa siguiendo todas las reglas.")
    return " ".join(partes)


MENSAJE_CITAR_CIFRAS = ("Revisión de una versión anterior de esta respuesta: no citaba ningún resultado (o decía que no "
                        "podía responder), aunque los resultados numéricos contienen datos para la pregunta. Escribe "
                        "la respuesta con esas cifras: cada cifra en una frase con la cita de la línea de datos que la "
                        "contiene. Sigue todas las reglas.")
AVISO_SIN_REDACTAR = ("Respuesta generada directamente desde los datos, sin redactar: el modelo no citó las cifras. "
                      "Los valores, la unidad, el año y la fuente salen tal cual de la base de datos.")


def respuesta_desde_datos(resultados):
    """Respuesta determinista, sin LLM, cuando hay cifras válidas pero el modelo no las cita ni
    tras el reintento: una viñeta por serie con sus valores (unidad, año y fuente), sus cálculos
    y sus avisos, cada una con su marca [n]. Si una serie tiene muchos años, se muestran los
    primeros y los últimos (verificador.valores_sin_redactar); la tabla completa está en las cifras."""
    maximo = cargar_config()["verificador"]["valores_sin_redactar"]
    lineas, fuentes = [AVISO_SIN_REDACTAR, ""], []
    for n, r in enumerate(resultados, start=1):
        ind, dec = r.indicador, decimales_evidencia(r.indicador)
        valores = [f"{numero(f['valor'], dec)} {ind['unidad_es']} en {f['anio']} ({f['ambito']})" for f in r.filas]
        if len(valores) > maximo:
            valores = valores[:maximo // 2] + ["…"] + valores[-(maximo - maximo // 2):]
        lineas.append(f"- **{ind['nombre']}** ({r.fuente['institucion']}): {'; '.join(valores)} [{n}]")
        lineas += [f"- {c.texto(exacto=False)} [{n}]" for c in r.calculos]
        lineas += [f"- Aviso: {a} [{n}]" for a in r.avisos]
        fuentes.append(Fuente(n, r.titulo, r.fuente["url"], citado=[l for l in r.lineas() if not l.startswith(("Indicador:", "Definición:", "Fuente:", "Ámbito "))],
                              source=r.source))
    return Borrador("\n".join(lineas), fuentes, False, [], [])


# Palabras muy frecuentes de cada idioma: bastan para saber si un trozo copiado está en inglés.
PALABRAS_INGLES = {"the", "of", "and", "to", "in", "was", "were", "is", "are", "for", "that", "with", "by",
                   "from", "these", "this", "which", "as", "on", "its", "their", "but", "has", "have"}
PALABRAS_ESPANOL = {"el", "la", "de", "que", "y", "en", "los", "las", "del", "se", "por", "un", "una", "con",
                    "su", "sus", "al", "es", "fue", "para", "como"}


def en_ingles(texto):
    """¿Está el trozo en inglés? Cuenta palabras frecuentes de cada idioma."""
    p = palabras(texto)
    ingles = sum(x in PALABRAS_INGLES for x in p)
    return ingles >= 3 and ingles > sum(x in PALABRAS_ESPANOL for x in p)


def copias_en_ingles(bloques_respuesta):
    """Trozos citados que copian en inglés el texto de la fuente (la regla 1 pide responder en
    español). Devuelve el principio de cada uno, para el reintento y la alerta."""
    copias = []
    for b in bloques_respuesta:
        if b.type != "text":
            continue
        citados = [c.cited_text for c in (b.citations or []) if c.type == "search_result_location"]
        if citados and en_ingles(b.text) and es_copia_literal(b.text, citados):
            copias.append(" ".join(b.text.split()[:10]) + "…")
    return copias


def palabras(texto):
    return re.findall(r"\w+", texto.lower())


def es_copia_literal(texto, citados):
    """El trozo reproduce el texto citado: al menos el 90 % de sus palabras están en él."""
    propias, fuente = palabras(texto), set(palabras(" ".join(citados)))
    return len(propias) >= 4 and sum(p in fuente for p in propias) >= 0.9 * len(propias)


def sobra(texto, citados, anterior, numerico):
    """¿Se puede quitar este trozo citado del texto mostrado? Solo si es una copia literal del
    texto citado que repite lo que la frase anterior ya dice:
    - va entre paréntesis justo después de la paráfrasis;
    - tiene cifras (líneas de datos) y todas ya están escritas en lo que va desde la penúltima
      marca [n] (la frase anterior, aunque ya lleve la marca de otra fuente);
    - no tiene cifras (texto, o la definición de un indicador) y al menos la mitad de sus
      palabras con contenido ya están en la frase anterior.
    Si el trozo aporta algo que no se ha escrito (p. ej., continúa la frase con la cifra), se
    mantiene: quitarlo dejaría la frase incompleta."""
    if not es_copia_literal(texto, citados):
        return False
    linea = anterior.rsplit("\n", 1)[-1]
    if linea.rstrip().endswith("("):
        return True
    # De una línea de datos cuentan el año y el valor (no el año base de la unidad: «… de 2015»).
    datos = patron_linea_datos().findall(texto)
    cifras = [n for _, anio, valor in datos for n in numeros(f"{anio} {valor.split()[0]}")] or numeros(texto)
    if numerico and cifras:
        return all(c in numeros("]".join(linea.rsplit("]", 2)[-2:])) for c in cifras)
    frase = re.split(r"[.!?]\s", linea.rstrip())[-1]
    contenido = [p for p in palabras(texto) if len(p) >= 4]
    ya_dicho = set(palabras(frase))
    return len(contenido) >= 3 and sum(p in ya_dicho for p in contenido) >= 0.5 * len(contenido)


def patron_linea_datos():
    """Expresión de las líneas de valores de consulta_numerica.lineas(): «Ámbito, año: valor
    unidad». Se construye con los nombres reales de los ámbitos (alguno lleva comas)."""
    nombres = sorted((a["nombre"] for a in catalogo()["ambitos"].values()), key=len, reverse=True)
    return re.compile(rf"({'|'.join(map(re.escape, nombres))}), (\d{{4}}): ([^;\n]+?)(?=\.\s|\.?\s*(?:;|\n|$))")


def separar_lineas(citado):
    """Cuando una cita abarca varias líneas de un resultado numérico, la API devuelve su texto
    pegado («… anualEstados Unidos, 2009: …»): se separan con «; » para mostrarlo."""
    nombres = sorted((a["nombre"] for a in catalogo()["ambitos"].values()), key=len, reverse=True)
    citado = re.sub(rf"(?<=\w)(?=(?:{'|'.join(map(re.escape, nombres))}), \d{{4}}: )", "; ", citado)
    return re.sub(r"(?<=\w)(?=Cálculo: )", "; ", citado)


def reformular(texto, anterior):
    """Reescribe las líneas de datos copiadas en un trozo citado de un resultado numérico:
    «España, 2009: 17,9 % …» -> «17,9 % … en 2009» (o «En 2009, 17,9 % …» a principio de
    frase; sin el año si la frase ya lo dice), con el ámbito entre paréntesis una sola vez si
    no aparece en los dos últimos párrafos; y quita el prefijo «Cálculo:». Las cifras no se tocan."""
    contexto = "\n\n".join(anterior.split("\n\n")[-2:])
    frase = re.split(r"[.:;!?]\s|\n", anterior)[-1]
    inicio_frase = anterior.rstrip(" ")[-1:] in ("", ".", "\n")

    def plantilla(m):
        nonlocal contexto
        ambito, anio, valor = m.groups()
        sufijo = "" if ambito in contexto else f" ({ambito})"
        contexto += ambito
        if anio in frase:
            return f"{valor}{sufijo}"
        if inicio_frase and m.start() == 0:
            return f"En {anio}, {valor}{sufijo}"
        return f"{valor} en {anio}{sufijo}"

    return re.sub(r"Cálculo:\s*", "", patron_linea_datos().sub(plantilla, texto))


def enlazar_cifras(texto, datos, indices, fuentes):
    """Cifras escritas en un trozo sin cita: si una cifra con decimales coincide con el valor de una
    línea de datos («Estados Unidos, 1932: 22,7 % …») o de cálculo cuyo año aparece en el trozo (o, si el trozo
    no tiene años, de un solo bloque numérico), se le pone la marca [n] de ese bloque (el primero,
    si la misma cifra viene de varias fuentes) al final de su oración o inciso, y la línea pasa a ser su texto citado. En las
    comparaciones largas el modelo escribe a veces una cifra en el texto de enlace, sin cita,
    aunque la tiene en una línea de datos (memoria 7.6). Devuelve (texto, cifras enlazadas)."""
    anios = set(re.findall(r"\b(?:19|20)\d{2}\b", texto))
    patron, enlazadas = patron_linea_datos(), []
    for token in dict.fromkeys(t for t in numeros(texto) if "," in t or "." in t):
        encontradas = {}                 # índice del bloque -> línea que contiene la cifra
        for i, d in enumerate(datos):
            for linea in d.get("lineas", []):
                for m in patron.finditer(linea):
                    if (not anios or m.group(2) in anios) and respaldado(token, valores_de([m.group(3).split()[0]])):
                        encontradas.setdefault(i, m.group(0))
                # Las líneas de cálculo («Cálculo: Entre 2000 y 2023, … subió un 25,0 %»): la cifra
                # es uno de sus números que no es un año.
                if linea.startswith("Cálculo:"):
                    anios_linea = set(re.findall(r"\b(?:19|20)\d{2}\b", linea))
                    cifras = [t for t in numeros(linea) if t not in anios_linea]
                    if (not anios or anios & anios_linea) and respaldado(token, valores_de(cifras)):
                        encontradas.setdefault(i, linea)
        # Sin años en el trozo, la cifra tiene que estar en un solo bloque; con el año, puede estar
        # en varios (la misma magnitud de otra fuente) y se cita el primero, en el orden del router.
        if not encontradas or (not anios and len(encontradas) > 1):
            continue
        i, linea = next(iter(encontradas.items()))
        if i not in indices:
            indices[i] = len(indices) + 1
            fuentes.append(Fuente(indices[i], datos[i]["cita"], datos[i]["url"], source=datos[i]["source"]))
        fuente = fuentes[indices[i] - 1]
        if linea not in fuente.citado:
            fuente.citado.append(linea)
        posicion = re.search(rf"(?<![\d.,]){re.escape(token)}(?![\d])", texto)
        if not posicion:
            continue
        fin = re.search(r"[,;:.()\n](?!\d)|$", texto[posicion.end():])
        corte = posicion.end() + fin.start()
        marca = f"[{indices[i]}]"
        if not texto[:corte].rstrip().endswith(marca):
            texto = texto[:corte].rstrip() + " " + marca + texto[corte:]
        enlazadas.append(token)
    return texto, enlazadas


def con_marcas(bloques_respuesta, datos):
    """Texto con marcas [n] tras cada trozo citado y la lista de fuentes citadas. Las copias
    literales que repiten la frase anterior se sustituyen por su marca (ver sobra()). Las cifras
    de los trozos sin cita que están en una sola línea de datos reciben su marca (enlazar_cifras()).
    Devuelve (texto, fuentes, cifras enlazadas por el código)."""
    indices, fuentes, partes, enlazadas = {}, [], [], []
    for bloque in bloques_respuesta:
        if bloque.type != "text":
            continue
        marcas = []
        for c in bloque.citations or []:
            if c.type != "search_result_location":
                continue
            i = c.search_result_index
            if i not in indices:
                indices[i] = len(indices) + 1
                fuentes.append(Fuente(indices[i], datos[i]["cita"], datos[i]["url"], source=datos[i]["source"]))
            fuente = fuentes[indices[i] - 1]
            citado = separar_lineas(c.cited_text)
            if citado not in fuente.citado:
                fuente.citado.append(citado)
            if f"[{indices[i]}]" not in marcas:
                marcas.append(f"[{indices[i]}]")
        texto = bloque.text
        if not bloque.citations:
            texto, nuevas = enlazar_cifras(texto, datos, indices, fuentes)
            enlazadas += nuevas
        citas = [c for c in bloque.citations or [] if c.type == "search_result_location"]
        punto = ""
        if citas and sobra(texto, [separar_lineas(c.cited_text) for c in citas], "".join(partes),
                           all(datos[c.search_result_index]["numerico"] for c in citas)):
            # Si la copia cerraba la frase, se conserva el punto: «… promedio [1].»
            if texto.rstrip().endswith(".") and "".join(partes).rstrip()[-1:] not in ".:;!?":
                punto = "."
            texto = ""
        elif citas and all(datos[c.search_result_index]["numerico"] for c in citas):
            texto = reformular(texto, "".join(partes))
        if marcas:
            sin_espacio = texto.rstrip()
            texto = sin_espacio + " " + "".join(marcas) + punto + texto[len(sin_espacio):]
        if partes and partes[-1][-1:] in ".:;!?" and texto[:1].isalnum():
            texto = " " + texto
        partes.append(texto)
    texto = "".join(partes)
    texto = re.sub(r"(\[\d+\])(?:\s*(?:y|,|;)?\s*\1)+", r"\1", texto)   # «[4] y [4]» -> «[4]»
    texto = re.sub(r"\(\s*((?:\[\d+\])+)\s*\)", r"\1", texto)    # «( [3])» -> «[3]»
    texto = re.sub(r"[ \t]+(\[\d+\])", r" \1", texto)               # un solo espacio antes de la marca
    texto = re.sub(r"(\[\d+\])\s*[;,]\s*(?=\[\d+\])", r"\1", texto)      # «[8]; [9]» -> «[8][9]»
    return contracciones(tasas_negativas(texto)), fuentes, enlazadas


# Verbos de aumento que, seguidos de una tasa negativa, dan «creció un -2,6 %»: se sustituyen
# por el verbo de caída y la cifra sin signo («cayó un 2,6 %»). La cifra no cambia. Solo con
# «un», «en un», «en» o nada entre el verbo y la cifra: «subió al -0,5 %» habla de un nivel, no
# de una variación, y se deja como está.
VERBOS_CAIDA = {"creció": "cayó", "crecieron": "cayeron", "aumentó": "cayó", "aumentaron": "cayeron",
                "subió": "cayó", "subieron": "cayeron", "avanzó": "cayó", "avanzaron": "cayeron",
                "se expandió": "se contrajo", "se expandieron": "se contrajeron"}


def tasas_negativas(texto):
    """«creció un -2,6 %» -> «cayó un 2,6 %» (respeta la mayúscula inicial)."""
    verbos = "|".join(sorted(map(re.escape, VERBOS_CAIDA), key=len, reverse=True))

    def cambio(m):
        verbo = VERBOS_CAIDA[m.group(1).lower()]
        return (verbo[0].upper() + verbo[1:] if m.group(1)[0].isupper() else verbo) + " un "

    return re.sub(rf"\b({verbos})(?:\s+en)?(?:\s+un)?\s+[-−]\s?(?=\d)", cambio, texto, flags=re.IGNORECASE)


def contracciones(texto):
    """«llegó a el 19,9 %» -> «llegó al 19,9 %» y «de el 26,1 %» -> «del 26,1 %». El modelo deja a
    veces la preposición suelta delante del artículo de la cifra. Solo delante de un número (con
    signo o sin él), para no tocar nombres propios como «El Salvador» o «El Cairo»."""
    def cambio(m):
        contraida = "al" if m.group(1).lower() == "a" else "del"
        return (contraida.capitalize() if m.group(1)[0].isupper() else contraida) + " "

    return re.sub(r"\b(a|de) el (?=[-−]?\d)", cambio, texto, flags=re.IGNORECASE)


def quitar_suposiciones(texto, suposiciones):
    """Quita el primer párrafo si solo repite las suposiciones, que la interfaz y la consola ya
    muestran aparte: no lleva ninguna cita [n] y al menos la mitad de sus palabras con contenido
    (4 letras o más) están en las suposiciones. El prompt ya pide no repetirlas (regla 8); esto
    cubre las veces que el modelo lo hace igualmente."""
    partes = texto.split("\n\n", 1)
    if not suposiciones or len(partes) < 2 or re.search(r"\[\d+\]", partes[0]):
        return texto
    contenido = [p for p in palabras(partes[0]) if len(p) >= 4]
    dichas = set(palabras(" ".join(suposiciones)))
    if len(contenido) >= 3 and sum(p in dichas for p in contenido) >= 0.5 * len(contenido):
        return partes[1].lstrip()
    return texto


def revisar(r, datos, textos_evidencia):
    """Pasa el verificador a una respuesta del LLM."""
    texto, fuentes, enlazadas = con_marcas(r.bloques, datos)
    texto_sin_marcas = r.texto.strip()
    if texto_sin_marcas.rstrip(".") == abstencion():
        return Borrador(abstencion(), [], True, [], [])
    if not fuentes:
        return Borrador(abstencion(), [], True, [], [], sin_citas=True)
    return Borrador(texto.strip(), fuentes, False, numeros_sin_respaldo(texto_sin_marcas, textos_evidencia),
                    [c for c in cifras_sin_cita(r.bloques) if c not in enlazadas],
                    en_ingles=copias_en_ingles(r.bloques))


def generar(pregunta, evidencias, resultados, suposiciones, no_disponible, elementos=(), progreso=None):
    """Llama al LLM con las evidencias, verifica la respuesta y, si tiene números sin
    respaldo, la regenera una vez. Si el LLM falla, devuelve la frase de abstención con una
    alerta (la aplicación muestra entonces las evidencias).
    progreso(paso, estado, datos): opcional; se llama al empezar y al terminar «redactar» y
    «verificar»."""
    avisar = progreso or (lambda *args: None)
    inicio = time.perf_counter()
    bloques, datos = bloques_evidencia(evidencias, resultados)
    pregunta_texto = {"type": "text", "text": mensaje_usuario(pregunta, suposiciones, no_disponible, elementos)}
    # Lo que el verificador acepta como respaldo: el texto y el título de cada bloque, las
    # líneas numéricas (redondeadas, como las recibe el LLM) y lo que dice el propio mensaje.
    textos = ([e.texto for e in evidencias] + [d["cita"] for d in datos]
              + [l for res in resultados for l in res.lineas()]
              + [pregunta] + list(suposiciones) + list(no_disponible) + list(elementos))
    # Las comparaciones tienen su propia configuración de effort y razonamiento (config.yaml).
    proposito = "comparar" if elementos else "generar"
    avisar("redactar", "inicio", {"evidencias": len(evidencias), "series": len(resultados)})
    try:
        r = llamar(proposito, prompt_sistema(), [{"role": "user", "content": bloques + [pregunta_texto]}])
    except ErrorLLM as error:
        avisar("redactar", "error", {"duracion_s": time.perf_counter() - inicio, "detalle": str(error)})
        return RespuestaGenerada(abstencion(), [], True, [f"LLM no disponible: {error}. Se muestran las "
                                                          "evidencias recuperadas sin redactar."],
                                 time.perf_counter() - inicio)
    t_redactar = time.perf_counter() - inicio
    avisar("redactar", "fin", {"duracion_s": t_redactar, "tokens_salida": r.tokens_salida})
    avisar("verificar", "inicio", {})
    coste, tokens = r.coste_usd, {"entrada": r.tokens_entrada, "salida": r.tokens_salida}
    borrador, alertas, reintentos = revisar(r, datos, textos), [], 0

    reintentar_sin_cita = cargar_config()["verificador"]["reintentar_si_cifras_sin_cita"]
    if resultados and (borrador.sin_citas or borrador.abstencion):
        # Hay cifras válidas de DuckDB: no se abstiene nunca. Se reintenta una vez pidiendo que
        # cite las líneas de datos; si tampoco, la respuesta la construye el código.
        reintentos = 1
        motivo = "sin ninguna cita" if borrador.sin_citas else "como abstención, con datos disponibles"
        segundo = None
        try:
            r2 = llamar("revisar", prompt_sistema(),
                        [{"role": "user", "content": bloques + [pregunta_texto,
                                                                {"type": "text", "text": MENSAJE_CITAR_CIFRAS}]}],
                        nota=f"reintento del verificador ({proposito}): respuesta {motivo}")
            coste += r2.coste_usd
            tokens = {"entrada": tokens["entrada"] + r2.tokens_entrada, "salida": tokens["salida"] + r2.tokens_salida}
            segundo = revisar(r2, datos, textos)
        except ErrorLLM as error:
            alertas.append(f"Verificador: el reintento falló ({error}).")
        if segundo and not segundo.abstencion:
            alertas.append(f"Verificador: la respuesta llegó {motivo}; en el reintento el modelo citó las cifras.")
            borrador = segundo
        else:
            alertas.append(f"Verificador: la respuesta llegó {motivo} y el reintento tampoco citó las cifras; "
                           "se muestran los datos sin redactar.")
            borrador = respuesta_desde_datos(resultados)
    elif borrador.sin_respaldo or (reintentar_sin_cita and borrador.sin_cita) or borrador.en_ingles:
        reintentos = 1
        motivo = (f"números sin respaldo {borrador.sin_respaldo}; " if borrador.sin_respaldo else "") + \
                 (f"cifras sin cita {borrador.sin_cita}; " if borrador.sin_cita else "") + \
                 (f"{len(borrador.en_ingles)} copia(s) en inglés" if borrador.en_ingles else "")
        revision = {"type": "text", "text": mensaje_revision(borrador.sin_respaldo,
                                                             borrador.sin_cita if reintentar_sin_cita else [],
                                                             borrador.en_ingles)}
        try:
            # La revisión es una corrección con instrucciones explícitas (qué cifras fallan): tiene su
            # propio effort y razonamiento en config.yaml (llm.razonamiento_revisar, memoria 7.9).
            r2 = llamar("revisar", prompt_sistema(), [{"role": "user", "content": bloques + [pregunta_texto, revision]}],
                        nota=f"reintento del verificador ({proposito}): {motivo}")
            coste += r2.coste_usd
            tokens = {"entrada": tokens["entrada"] + r2.tokens_entrada, "salida": tokens["salida"] + r2.tokens_salida}
            segundo = revisar(r2, datos, textos)
            # Se queda la nueva versión salvo que haya empeorado: abstención, sin citas, más
            # números sin respaldo o, con los mismos, más cifras sin cita y copias en inglés.
            mejor = (len(segundo.sin_respaldo), len(segundo.sin_cita) + len(segundo.en_ingles)) <= \
                    (len(borrador.sin_respaldo), len(borrador.sin_cita) + len(borrador.en_ingles))
            if not segundo.abstencion and mejor:
                if segundo.sin_respaldo:
                    resultado = "persisten números sin respaldo (se muestra el aviso)."
                elif reintentar_sin_cita and segundo.sin_cita:
                    resultado = "ya no hay números sin respaldo, pero quedan cifras sin cita."
                elif segundo.en_ingles:
                    resultado = "queda texto copiado en inglés."
                else:
                    resultado = "corregido."
                alertas.append(f"Verificador: reintento ({motivo.rstrip('; ')}); {resultado}")
                borrador = segundo
            else:
                alertas.append("Verificador: el reintento no mejoró la respuesta; se mantiene la primera versión.")
        except ErrorLLM as error:
            alertas.append(f"Verificador: el reintento falló ({error}); se mantiene la primera versión.")

    texto = quitar_suposiciones(borrador.texto, suposiciones)
    if borrador.sin_citas:
        alertas.append("La respuesta no tenía ninguna cita: se trata como abstención.")
    for numero in borrador.sin_respaldo:
        alertas.append(f"Número sin respaldo en las evidencias ni en los cálculos: {numero}")
    if borrador.sin_respaldo:
        texto += "\n\n" + AVISO_SIN_VERIFICAR.format(", ".join(borrador.sin_respaldo))
    for numero in borrador.sin_cita:
        alertas.append(f"Cifra sin cita en la respuesta: {numero}")
    for copia in borrador.en_ingles:
        alertas.append(f"Texto copiado en inglés de una fuente: «{copia}»")
    total = time.perf_counter() - inicio
    avisar("verificar", "fin", {"duracion_s": total - t_redactar, "reintentos": reintentos,
                                "sin_respaldo": len(borrador.sin_respaldo), "sin_cita": len(borrador.sin_cita)})
    return RespuestaGenerada(texto, borrador.fuentes, borrador.abstencion, alertas, total, coste, tokens,
                             reintentos, {"redactar": t_redactar, "verificar": total - t_redactar})
