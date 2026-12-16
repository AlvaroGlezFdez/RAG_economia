"""Troceado de los documentos en fragmentos de frases enteras.

Uso (desde la raíz del proyecto):
    python -m src.indexacion.trocear     # genera datos/procesados/fragmentos.jsonl

Lee los documentos de texto registrados en datos/fuentes.csv (Wikipedia, PDF y
discursos) y los parte en fragmentos para el índice vectorial:

1. Extracción. Los TXT se leen enteros. Los PDF, página a página y solo dentro del
   rango de config.yaml, con el número de página del archivo PDF (desde 1). En
   Wikipedia se conserva la sección de cada párrafo ("Gran Depresión › Causas").
2. Limpieza (solo PDF; los TXT ya están limpios). Se quitan las cabeceras y pies
   repetidos, los números de página sueltos y las líneas que no son prosa (restos de
   tablas); se unen las palabras partidas con guion a final de línea y se normalizan
   los espacios.
3. Frases. Divisor pysbd en el idioma del documento (columna idioma de fuentes.csv),
   que respeta abreviaturas y números ("EE. UU.", "1.200 millones", "U.S.", "e.g.").
4. Agrupación. Se añaden frases enteras mientras el texto que se va a convertir en
   vector (prefijo + cabecera + fragmento) quepa en el límite de tokens del modelo,
   contado con su propio tokenizer. Una frase que no cabe sola se parte por subfrases.
   Cada fragmento repite la última frase del anterior (solapamiento). En Wikipedia un
   fragmento no cruza secciones; en los PDF puede cruzar páginas y guarda el rango.
"""

import json
import logging
import os
import re
import time
import unicodedata
from functools import lru_cache

import pandas as pd
import pysbd
from pypdf import PdfReader

from src.config import cargar_config, ruta
from src.ingesta.cobertura import HITOS_EN_NOTAS, TIPOS_TEXTO
from src.ingesta.descargar_documentos import paginas_a_indexar

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")   # aviso inofensivo en Windows
logging.getLogger("pypdf").setLevel(logging.ERROR)

SEPARADOR_SECCION = " › "
# Separadores para partir una frase demasiado larga, del más al menos natural.
SEPARADORES_SUBFRASE = ["; ", ": ", ", ", " "]
# Número de página suelto: "12", "xiv", "Page 3", "Page 3 of 40".
NUMERO_PAGINA = re.compile(r"((page|página|p\.)\s*)?(\d{1,4}|[ivxlcdm]{1,7})(\s*(of|de)\s*\d+)?",
                           re.IGNORECASE)
FIN_DE_FRASE = re.compile(r"[.!?:;…\"”’»)]$")
# Cifras de estilo antiguo de la fuente de P12 (informe de la FCIC), que pypdf extrae
# como glifos de uso privado. Equivalencias deducidas del propio texto: el índice
# ("Chapter U+F644 Before Our Very Eyes" es el capítulo 1), "55U+F642 of the industry"
# (%) y "U+F6533 trillion" ($).
GLIFOS_USO_PRIVADO = {0xF643 + i: str(i) for i in range(10)} | {0xF642: "%", 0xF653: "$"}


# ----------------------------------------------------------------- modelo y tokens

def cargar_modelo(solo_local=False):
    """Modelo de embeddings de config.yaml, guardado en la caché local (rutas.cache_modelos).

    solo_local=True impide cualquier conexión: se usa al consultar el índice.
    """
    from sentence_transformers import SentenceTransformer   # importación lenta: solo si hace falta
    from transformers.utils import logging as registro_hf
    registro_hf.set_verbosity_error()    # sin avisos de "secuencia más larga que el máximo"
    config = cargar_config()
    return SentenceTransformer(config["embeddings"]["modelo"],
                               cache_folder=str(ruta(config["rutas"]["cache_modelos"])),
                               local_files_only=solo_local)


def contar_tokens(tokenizer, texto):
    """Tokens que ve el modelo, incluidos los especiales de inicio y fin (<s>, </s>)."""
    return len(tokenizer(texto, add_special_tokens=True)["input_ids"])


def contar_lote(tokenizer, textos, especiales=False):
    """Tokens de varios textos a la vez con el tokenizer rápido del modelo (mismo
    vocabulario y mismas reglas; en lote es varias veces más rápido). El tokenizer tiene
    activado el relleno (padding) hasta la secuencia más larga del lote: se cuentan solo
    los tokens reales, los que tienen 1 en la máscara de atención."""
    return [sum(c.attention_mask) for c in tokenizer.backend_tokenizer.encode_batch(
        textos, add_special_tokens=especiales)]


def texto_para_embedding(cabecera, texto, prefijo):
    """Lo que se convierte en vector: prefijo de pasaje + cabecera de contexto + texto."""
    return f"{prefijo}{cabecera}\n{texto}"


def cabecera_de(doc, seccion=None):
    """'[título · institución · año · sección]' (solo se usa para el embedding)."""
    partes = [doc["titulo"], doc["autor_institucion"], doc["anio"], seccion]
    return "[" + " · ".join(str(p) for p in partes if p) + "]"


# -------------------------------------------------------------------------- frases

@lru_cache(maxsize=None)
def segmentador(idioma):
    return pysbd.Segmenter(language=idioma, clean=False)


def dividir_frases(texto, idioma, abreviaturas):
    """Divide un párrafo en frases con pysbd y une las que se cortaron tras una abreviatura
    de la lista `abreviaturas` (casos que pysbd no conoce, como "Sr." o "EE.UU.")."""
    frases = []
    for frase in (f.strip() for f in segmentador(idioma).segment(texto)):
        if not frase:
            continue
        if frases and frases[-1].split()[-1] in abreviaturas:
            frases[-1] = f"{frases[-1]} {frase}"
        else:
            frases.append(frase)
    return frases


def partir_frase(frase, cabe):
    """Parte una frase que no cabe en trozos que sí caben, por ';', ':', ',' o espacios."""
    if cabe(frase):
        return [frase]
    for separador in SEPARADORES_SUBFRASE:
        trozos = frase.split(separador)
        if len(trozos) > 1:
            break
    else:
        raise ValueError(f"Una sola palabra no cabe en el límite de tokens: {frase[:80]}")
    partes, actual = [], ""
    for trozo in trozos:
        candidato = f"{actual}{separador}{trozo}" if actual else trozo
        if actual and not cabe(candidato):
            partes.append(actual + separador.strip())   # conserva la coma o el punto y coma
            actual = trozo
        else:
            actual = candidato
    partes.append(actual)
    return [p for parte in partes for p in partir_frase(parte, cabe)]


# ------------------------------------------------------------------------ extracción

def normalizar_caracteres(texto):
    """Arregla caracteres que algunos documentos extraen mal:
    - caracteres de control usados como comillas (Windows-1252, p. ej. \\x92 = ’);
    - glifos del área de uso privado de Unicode (ver GLIFOS_USO_PRIVADO); los que no
      tienen equivalencia conocida (viñetas, adornos) se eliminan;
    - ligaduras (ﬁ -> fi), guiones blandos y espacios de ancho cero.
    """
    texto = "".join(bytes([ord(c)]).decode("cp1252", errors="ignore") if 0x80 <= ord(c) <= 0x9F
                    else c for c in texto)
    texto = texto.translate(GLIFOS_USO_PRIVADO)
    texto = re.sub(r"[-­​-‍⁠﻿]", "", texto)
    return unicodedata.normalize("NFKC", texto)


def proporcion_letras(texto):
    caracteres = [c for c in texto if not c.isspace()]
    return sum(c.isalpha() for c in caracteres) / len(caracteres) if caracteres else 0.0


def clave_linea(linea):
    """Forma de comparar líneas entre páginas: sin números (el número de página cambia)."""
    return re.sub(r"\d+", "#", linea).casefold()


def paginas_pdf(archivo, rango, cfg):
    """{página del archivo: texto limpio} para las páginas del rango."""
    lector = PdfReader(archivo)
    numeros = paginas_a_indexar(rango, len(lector.pages))
    lineas = {n: [" ".join(l.split()) for l in
                  normalizar_caracteres(lector.pages[n - 1].extract_text() or "").splitlines()]
              for n in numeros}

    # Cabeceras y pies: líneas que se repiten en muchas páginas del mismo documento.
    apariciones = pd.Series([c for n in numeros for c in {clave_linea(l) for l in lineas[n] if l}])
    minimo = max(3, cfg["repeticion_cabecera_pie"] * len(numeros))
    repetidas = set(apariciones.value_counts().loc[lambda s: s >= minimo].index)

    paginas = {}
    for n in numeros:
        conservadas = [l for l in lineas[n] if l
                       and clave_linea(l) not in repetidas
                       and not NUMERO_PAGINA.fullmatch(l)
                       # resto de tabla: varias "palabras" y pocas letras
                       and not (len(l.split()) > 1
                                and proporcion_letras(l) < cfg["min_proporcion_letras"])]
        texto = "\n".join(conservadas)
        texto = re.sub(r"(\w)-\n([a-záéíóúüñ])", r"\1\2", texto)   # palabra partida con guion
        paginas[n] = " ".join(texto.split())
    return paginas


def es_prosa(frase, cfg):
    return (len(frase.split()) >= cfg["min_palabras_frase"]
            and proporcion_letras(frase) >= cfg["min_proporcion_letras"])


def frases_pdf(paginas, idioma, cfg):
    """[(frase, primera página, última página)]. Una frase sin punto final al terminar la
    página continúa en la siguiente si esta es consecutiva (rango "12–13")."""
    frases, anterior = [], None
    for n, texto in paginas.items():
        nuevas = [(f, n, n) for f in dividir_frases(texto, idioma, cfg["abreviaturas_extra"][idioma])
                  if es_prosa(f, cfg)] if texto else []
        if (nuevas and frases and anterior == n - 1
                and not FIN_DE_FRASE.search(frases[-1][0])):
            frase, desde, _ = frases.pop()           # la frase sigue en esta página
            nuevas[0] = (f"{frase} {nuevas[0][0]}", desde, n)
        frases += nuevas
        anterior = n
    return frases


def secciones_wikipedia(archivo, titulo):
    """[(sección, [párrafos])] de un TXT de Wikipedia. Los encabezados son líneas que
    empiezan por '#' ('#' = sección, '##' = subsección...); la primera línea es el título."""
    bloques, pila, parrafos = [], [], []
    seccion = titulo                     # la introducción no tiene encabezado
    for linea in normalizar_caracteres(archivo.read_text(encoding="utf-8")).splitlines()[1:]:
        encabezado = re.match(r"^(#+) (.+)$", linea)
        if encabezado:
            if parrafos:
                bloques.append((seccion, parrafos))
            nivel = len(encabezado.group(1))
            pila = [(n, t) for n, t in pila if n < nivel] + [(nivel, encabezado.group(2).strip())]
            seccion = SEPARADOR_SECCION.join([titulo] + [t for _, t in pila])
            parrafos = []
        elif linea.strip():
            parrafos.append(linea.strip())
    if parrafos:
        bloques.append((seccion, parrafos))
    return bloques


def texto_discurso(archivo):
    """Párrafos de un discurso: lo que sigue a la línea '---' del encabezado."""
    _, _, texto = normalizar_caracteres(archivo.read_text(encoding="utf-8")).partition("\n---\n")
    return [linea.strip() for linea in texto.splitlines() if linea.strip()]


# ------------------------------------------------------------------------ agrupación

def agrupar(frases, cabecera, tokenizer, limite, prefijo, solapamiento):
    """Agrupa frases [(texto, pág. inicial, pág. final)] en fragmentos que caben en
    `limite` tokens contando el prefijo y la cabecera. Devuelve [(texto, desde, hasta, n_tokens)].

    El tokenizer del modelo separa primero por espacios, así que los tokens de un texto
    son la suma de los de sus palabras: se cuentan una vez por frase y se suman. Al final
    se vuelve a medir cada fragmento completo, que es el número que se guarda.
    """
    if not frases:
        return []
    # Tokens fijos de cada fragmento: prefijo, cabecera y especiales de inicio y fin.
    base = contar_lote(tokenizer, [prefijo + cabecera], especiales=True)[0]

    def cabe(texto):
        return base + contar_lote(tokenizer, [texto])[0] < limite

    # Frases que no caben solas -> subfrases (con las páginas de la frase original).
    unidades = []
    for (texto, desde, hasta), n in zip(frases, contar_lote(tokenizer, [f[0] for f in frases])):
        trozos = [texto] if base + n < limite else partir_frase(texto, cabe)
        unidades += [(trozo, desde, hasta) for trozo in trozos]
    unidades = list(zip(unidades, contar_lote(tokenizer, [u[0] for u in unidades])))

    grupos, actual, suma = [], [], base
    for unidad, n in unidades:
        if actual and suma + n >= limite:
            grupos.append(actual)
            solape = actual[-solapamiento:] if solapamiento else []
            suma_solape = base + sum(m for _, m in solape)
            # Si el solapamiento no deja sitio a la frase nueva, se prescinde de él.
            actual, suma = (solape, suma_solape) if solape and suma_solape + n < limite else ([], base)
        actual.append((unidad, n))
        suma += n
    grupos.append(actual)

    textos = [" ".join(u[0] for u, _ in grupo) for grupo in grupos]
    medidos = contar_lote(tokenizer, [texto_para_embedding(cabecera, t, prefijo) for t in textos],
                          especiales=True)
    if max(medidos) >= limite:   # no debería ocurrir: el modelo truncaría el fragmento
        raise RuntimeError(f"Fragmento de {max(medidos)} tokens con límite {limite}: {cabecera}")
    return [(texto, grupo[0][0][1], grupo[-1][0][2], n)
            for texto, grupo, n in zip(textos, grupos, medidos)]


# --------------------------------------------------------------------------- documentos

def documentos():
    """Documentos de texto de fuentes.csv con los datos que necesita el troceado."""
    config = cargar_config()
    fuentes = pd.read_csv(ruta(config["rutas"]["inventario_fuentes"]), dtype=str).fillna("")
    pdf = {d["id"]: d for d in config["documentos"]["pdf"]["documentos"]}
    discursos = {d["id"]: d for d in config["documentos"]["discursos"]["documentos"]}
    for fila in fuentes[fuentes["tipo"].isin(TIPOS_TEXTO)].to_dict("records"):
        fid = fila["fuente_id"]
        if fid in pdf:
            clase, anio = "pdf", pdf[fid]["anio"]
        elif fid in discursos:
            clase, anio = "discurso", int(discursos[fid]["fecha"][:4])
        else:
            clase, anio = "wikipedia", None
        yield {**fila, "clase": clase, "anio": anio,
               "paginas": pdf[fid]["paginas"] if clase == "pdf" else None,
               "hitos": HITOS_EN_NOTAS.match(fila["notas"]).group(1).split(", ")}


def generar_fragmentos(modelo):
    """Lista de fragmentos (diccionarios) de todo el corpus, en orden determinista."""
    config = cargar_config()
    cfg = config["troceado"]
    tokenizer, limite = modelo.tokenizer, modelo.max_seq_length   # el límite lo da el modelo
    prefijo = config["embeddings"]["prefijo_pasaje"]
    solape = cfg["solapamiento_frases"]

    fragmentos = []
    for doc in documentos():
        archivo, idioma = ruta(doc["archivo"]), doc["idioma"]
        abreviaturas = cfg["abreviaturas_extra"][idioma]
        if doc["clase"] == "pdf":
            frases = frases_pdf(paginas_pdf(archivo, doc["paginas"], cfg), idioma, cfg)
            bloques = [(None, frases)]
        elif doc["clase"] == "discurso":
            bloques = [(None, [(f, None, None) for p in texto_discurso(archivo)
                               for f in dividir_frases(p, idioma, abreviaturas)])]
        else:   # Wikipedia: un bloque por sección, para que ningún fragmento las cruce
            bloques = [(seccion, [(f, None, None) for p in parrafos
                                  for f in dividir_frases(p, idioma, abreviaturas)])
                       for seccion, parrafos in secciones_wikipedia(archivo, doc["titulo"])]

        posiciones = {}   # posición del fragmento dentro de su página (o del documento)
        for seccion, frases in bloques:
            # En la cabecera, la sección sin el título del artículo (ya está al principio).
            sub = seccion.split(SEPARADOR_SECCION, 1)[1] if seccion and SEPARADOR_SECCION in seccion else None
            cabecera = cabecera_de(doc, sub)
            for texto, desde, hasta, n_tokens in agrupar(frases, cabecera, tokenizer, limite,
                                                         prefijo, solape):
                pagina = desde or 0
                posiciones[pagina] = posiciones.get(pagina, 0) + 1
                fragmentos.append({
                    "fragmento_id": f"{doc['fuente_id']}-p{pagina:03d}-{posiciones[pagina]:03d}",
                    "fuente_id": doc["fuente_id"], "titulo": doc["titulo"],
                    "autor_institucion": doc["autor_institucion"], "tipo": doc["tipo"],
                    "anio": doc["anio"], "hitos": ", ".join(doc["hitos"]), "idioma": idioma,
                    "pagina": (None if desde is None else
                               str(desde) if desde == hasta else f"{desde}–{hasta}"),
                    "seccion": seccion, "url": doc["url"],
                    "fecha_descarga": doc["fecha_descarga"], "n_tokens": n_tokens,
                    "cabecera": cabecera, "texto": texto,
                })
    return fragmentos


def guardar_fragmentos(fragmentos):
    destino = ruta(cargar_config()["rutas"]["fragmentos"])
    destino.parent.mkdir(parents=True, exist_ok=True)
    with open(destino, "w", encoding="utf-8") as archivo:
        for fragmento in fragmentos:
            archivo.write(json.dumps(fragmento, ensure_ascii=False) + "\n")
    return destino


def main():
    inicio = time.perf_counter()
    modelo = cargar_modelo()
    fragmentos = generar_fragmentos(modelo)
    destino = guardar_fragmentos(fragmentos)
    tokens = pd.Series([f["n_tokens"] for f in fragmentos])
    print(f"{len(fragmentos)} fragmentos -> {destino.relative_to(ruta()).as_posix()} "
          f"({time.perf_counter() - inicio:.1f} s). Tokens: media {tokens.mean():.1f}, "
          f"máximo {tokens.max()} (límite del modelo {modelo.max_seq_length}).")


if __name__ == "__main__":
    main()
