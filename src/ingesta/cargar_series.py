"""Normalización y carga de las series brutas en DuckDB.

Uso (desde la raíz del proyecto, después de los scripts de descarga):
    python -m src.ingesta.cargar_series

Lee SOLO archivos locales de datos/series/brutos/ y datos/fuentes.csv (no descarga
nada) y reconstruye db/economica.duckdb desde cero, para que la base sea siempre
reproducible a partir de los brutos.

Reglas de normalización:
- Los valores ausentes se descartan: un ausente no es un cero.
- Nombres, definiciones y unidades se toman de los metadatos de cada fuente, en el
  idioma en que la fuente los publica (no se traducen a mano).
- La unidad en español (unidad_es) es una traducción revisada a mano que está en
  config.yaml (series.unidades_es); es la que se envía al LLM.
- El año base se extrae de la unidad (p. ej. 'constant 2015 US$' -> 2015).
- Las series mensuales o trimestrales de FRED se cargan como media anual de los años
  completos.
- De la serie mensual del IPCA de Eurostat solo se carga el mes indicado en config
  (diciembre), con el año de ese mes: es otro indicador, distinto de la tasa media anual.
- Los agregados de Eurostat (zona euro, UE) son ámbitos propios (ESTAT_<código>), con la
  composición que indica la etiqueta de Eurostat.
- Maddison: todos los países y las regiones; los estados desaparecidos (URSS,
  Checoslovaquia, Yugoslavia) son agregados con su composición declarada.
- FMI, World Economic Outlook: SOLO los años observados. Cada serie país-indicador trae
  LATEST_ACTUAL_ANNUAL_DATA (el «Estimates Start After» del FMI); los años posteriores son
  estimaciones o proyecciones y no se cargan. Una comprobación lo verifica en la base.
- Los ámbitos que no están en el Banco Mundial toman el nombre en español de la lista de
  códigos del FMI (CL_COUNTRY) o, si no lo tiene, el de la fuente.
- Si falta el archivo bruto de una serie (su descarga falló), se avisa y se carga el resto.
Al final se ejecutan comprobaciones de calidad y se imprime un resumen.
"""

import csv
import json
import math
import re
import sys
import xml.etree.ElementTree as ET

import duckdb
import pandas as pd

from src.config import cargar_config, ruta
from src.ingesta.comun import relativa
from src.ingesta.esquema import crear_esquema

# Vocabulario de periodicidad de las fuentes -> valor normalizado.
FRECUENCIAS = {"Annual": "anual"}


def anio_base_de(unidad):
    """Año (o periodo) base que aparece en el texto de la unidad, o None si no hay."""
    encontrado = re.search(r"\b(1[89]\d\d|20\d\d)(?:\s*-\s*(1[89]\d\d|20\d\d))?", unidad)
    return encontrado.group(0).replace(" ", "") if encontrado else None


def leer_json(ruta_archivo):
    with open(ruta_archivo, encoding="utf-8") as archivo:
        return json.load(archivo)


AVISOS = []   # brutos que faltan y otros avisos de la carga; se repiten al final


def avisar(texto):
    AVISOS.append(texto)
    print(f"AVISO: {texto}")


def existe(archivo):
    """True si el archivo bruto está; si no, avisa (su descarga falló) y la serie se omite."""
    if archivo.exists():
        return True
    avisar(f"falta {relativa(archivo)}: se omite (revisa la descarga)")
    return False


# --------------------------------------------------------------------------- fuentes

def leer_fuentes():
    """Filas de fuentes.csv de tipo 'serie' (los archivos de los que salen valores)."""
    with open(ruta(cargar_config()["rutas"]["inventario_fuentes"]), encoding="utf-8") as archivo:
        filas = [f for f in csv.DictReader(archivo) if f["tipo"] == "serie"]
    return [{
        "fuente_id": f["fuente_id"], "nombre": f["titulo"], "institucion": f["autor_institucion"],
        "url": f["url"], "fecha_descarga": f["fecha_descarga"], "licencia": f["licencia"] or None,
    } for f in filas]


# ---------------------------------------------------------------------- Banco Mundial

def leer_banco_mundial(carpeta, cfg):
    indicadores, ambitos, observaciones = [], {}, []

    # Ámbitos: nombre en español, alias con códigos ISO; nombre en inglés se añade luego.
    excluidos = set()      # agregados sin composición descargada: se omiten sus datos
    for registro in leer_json(carpeta / "ambitos.json")[1]:
        codigo = registro["id"]
        es_agregado = codigo in cfg["agregados"]
        composicion = None
        if es_agregado:
            if not existe(carpeta / f"composicion_{codigo}.json"):
                excluidos.add(codigo)
                continue
            miembros = leer_json(carpeta / f"composicion_{codigo}.json")[1]
            nombres = ", ".join(sorted(m["name"].strip() for m in miembros))
            composicion = (
                f"Agregado del Banco Mundial ({codigo}). Composición según la API del Banco "
                f"Mundial (/region/{codigo}/country), vigente en la fecha de descarga: "
                f"{len(miembros)} economías: {nombres}. El método de agregación depende del "
                "indicador y figura en la definición de cada indicador del Banco Mundial."
            )
        ambitos[codigo] = {
            "ambito_id": codigo, "nombre": registro["name"].strip(),
            "tipo": "agregado" if es_agregado else "pais",
            "alias": [registro["name"].strip(), codigo, registro["iso2Code"]],
            "composicion_y_metodo": composicion,
        }

    for codigo, clasificacion in cfg["indicadores"].items():
        archivos = [carpeta / f"{prefijo}_{codigo}.json" for prefijo in ("indicador", "serie", "datos")]
        if not all(existe(a) for a in archivos):
            continue
        indicador = leer_json(carpeta / f"indicador_{codigo}.json")[1][0]
        variable = leer_json(carpeta / f"serie_{codigo}.json")["source"][0]["concept"][0]["variable"][0]
        meta = {m["id"]: m["value"] for m in variable["metatype"]}
        unidad = meta["Unitofmeasure"]
        indicadores.append({
            "indicador_id": codigo,
            "nombre": indicador["name"],
            "definicion": (f"{indicador['sourceNote'].strip()} Método de agregación del Banco "
                           f"Mundial para agregados: {meta.get('Aggregationmethod', 'no indicado en los metadatos')}."),
            "unidad": unidad,
            "anio_base": anio_base_de(unidad),
            "tipo_medida": clasificacion["tipo_medida"],
            "precios": clasificacion["precios"],
            "frecuencia": FRECUENCIAS[meta["Periodicity"]],
            "fuente_id": f"BM_{codigo}",
        })

        archivo = carpeta / f"datos_{codigo}.json"
        for numero, registro in enumerate(leer_json(archivo)[1], 1):
            ambito_id = registro["countryiso3code"]
            if ambito_id in excluidos:
                continue
            if ambito_id not in ambitos:
                raise ValueError(f"{archivo.name}, registro {numero}: ámbito desconocido {ambito_id}")
            nombre_en = registro["country"]["value"].strip()
            if nombre_en not in ambitos[ambito_id]["alias"]:
                ambitos[ambito_id]["alias"].append(nombre_en)
            if registro["value"] is None:
                continue  # ausente: se descarta, no se convierte en cero
            observaciones.append({
                "indicador_id": codigo, "ambito_id": ambito_id, "fuente_id": f"BM_{codigo}",
                "anio": int(registro["date"]), "valor": float(registro["value"]),
                "archivo_origen": relativa(archivo), "fila_origen": f"registro {numero}",
            })
    return indicadores, ambitos, observaciones


# --------------------------------------------------------------------------- Maddison

def leer_maddison(archivo, cfg, nombres_es):
    """Todos los países de 'Full data' y las regiones y el mundo de 'Regional data', desde
    cfg['anio_inicio']. Devuelve (indicadores, ámbitos {id: ámbito}, observaciones)."""
    fuente_id = f"MPD{cfg['version']}"
    libro = pd.read_excel(archivo, sheet_name=None, header=None)

    # Unidades descritas en la hoja Notes: 'GDP pc' -> 'Real GDP per capita in 2011$'.
    notas = {str(fila[0]).strip(): str(fila[1]).strip()
             for fila in libro["Notes"].itertuples(index=False) if pd.notna(fila[1])}
    texto_pib, texto_pob = notas["GDP pc"], notas["Population"]
    anio_pib = anio_base_de(texto_pib)
    if not anio_pib or "thousands" not in texto_pob:
        raise ValueError(f"Unidades de Maddison inesperadas: {texto_pib!r}, {texto_pob!r}")

    cita = f"Maddison Project Database {cfg['version']} (Bolt y van Zanden)"
    comun = {"tipo_medida": "nivel", "frecuencia": "anual", "fuente_id": fuente_id}
    indicadores = [
        {**comun, "indicador_id": "MPD_GDPPC", "nombre": f"{texto_pib} ({cita})",
         "definicion": (f"{texto_pib}, según la hoja Notes del Excel. Las fuentes de cada país y "
                        "periodo se listan en la hoja Sources; los datos históricos son "
                        "estimaciones de distintos autores."),
         "unidad": f"dólares internacionales de {anio_pib} ({anio_pib}$)",
         "anio_base": anio_pib, "precios": "real"},
        {**comun, "indicador_id": "MPD_POP", "nombre": f"{texto_pob} ({cita})",
         "definicion": f"{texto_pob}, según la hoja Notes del Excel.",
         "unidad": "miles de habitantes", "anio_base": None, "precios": "no_aplica"},
    ]

    # Países: todos los de la hoja 'Full data'.
    observaciones, ambitos, miembros_region = [], {}, {}
    datos = libro["Full data"]
    cabecera = list(datos.iloc[0])
    datos = datos.iloc[1:].set_axis(cabecera, axis=1)
    # El índice se conserva al filtrar, así que sigue apuntando a la fila del Excel.
    datos = datos[datos["year"] >= cfg["anio_inicio"]]
    for indice, fila in datos.iterrows():
        codigo, nombre_en = fila["countrycode"], str(fila["country"]).strip()
        if codigo not in ambitos:
            miembros_region.setdefault(str(fila["region"]).strip(), set()).add(nombre_en)
            desaparecido = cfg["estados_desaparecidos"].get(codigo)
            ambitos[codigo] = {
                "ambito_id": codigo, "nombre": nombres_es.get(codigo, nombre_en),
                "tipo": "agregado" if desaparecido else "pais",
                "alias": list(dict.fromkeys([nombres_es.get(codigo, nombre_en), codigo, nombre_en])),
                "composicion_y_metodo": (" ".join(desaparecido.split()) + f" Fuente: {cita}."
                                         if desaparecido else None),
            }
        for columna, indicador_id in (("gdppc", "MPD_GDPPC"), ("pop", "MPD_POP")):
            if pd.isna(fila[columna]):
                continue
            observaciones.append({
                "indicador_id": indicador_id, "ambito_id": codigo,
                "fuente_id": fuente_id, "anio": int(fila["year"]), "valor": float(fila[columna]),
                # indice 0 es la fila 1 del Excel (cabecera)
                "archivo_origen": relativa(archivo), "fila_origen": f"hoja Full data, fila {indice + 1}",
            })

    # Regiones y mundo: hoja 'Regional data'. Fila 1: títulos de bloque; fila 2: nombres de
    # columna. Bloque 1: PIB por habitante de cada región; después 'World GDP pc'; bloque 3:
    # población de cada región, en el mismo orden, y 'World Population'. Las regiones de la
    # población se emparejan por posición: el Excel escribe 'Sub Saharan SSA' en esa columna.
    regional = libro["Regional data"]
    titulos, columnas = list(regional.iloc[0]), list(regional.iloc[1])
    col_pib_mundo = next(i for i, t in enumerate(titulos) if str(t).strip() == "World GDP pc")
    col_pob_mundo = next(i for i, c in enumerate(columnas) if str(c).strip() == "World Population")
    regiones = [(i, str(c).strip()) for i, c in enumerate(columnas[:col_pib_mundo]) if pd.notna(c) and i > 0]
    col_pob_inicio = col_pob_mundo - len(regiones)
    desconocidas = [r for _, r in regiones if r not in cfg["regiones"]]
    if desconocidas or set(miembros_region) - set(cfg["regiones"]):
        raise ValueError(f"Regiones de Maddison sin ámbito en config.yaml (maddison.regiones): "
                         f"{desconocidas or sorted(set(miembros_region) - set(cfg['regiones']))}")
    columnas_ambito = [(col_pib_mundo, col_pob_mundo, cfg["ambito_mundo"])]
    for k, (col, region) in enumerate(regiones):
        pob = col_pob_inicio + k
        if str(columnas[pob]).split()[0] != region.split()[0]:
            raise ValueError(f"Columna de población {pob + 1} ({columnas[pob]!r}) no corresponde a {region!r}")
        columnas_ambito.append((col, pob, cfg["regiones"][region][0]))
    anios_ambito = {}
    for indice in range(2, len(regional)):
        anio = regional.iat[indice, 0]
        if pd.isna(anio) or anio < cfg["anio_inicio"]:
            continue
        for col_pib, col_pob, ambito_id in columnas_ambito:
            for col, indicador_id in ((col_pib, "MPD_GDPPC"), (col_pob, "MPD_POP")):
                valor = regional.iat[indice, col]
                if pd.isna(valor):
                    continue
                if indicador_id == "MPD_GDPPC":
                    anios_ambito.setdefault(ambito_id, []).append(int(anio))
                observaciones.append({
                    "indicador_id": indicador_id, "ambito_id": ambito_id,
                    "fuente_id": fuente_id, "anio": int(anio), "valor": float(valor),
                    "archivo_origen": relativa(archivo),
                    "fila_origen": f"hoja Regional data, fila {indice + 1}, columna {col + 1}",
                })

    descripcion = str(titulos[1]).strip()
    def anios_de(ambito_id):
        return ", ".join(map(str, anios_ambito.get(ambito_id, [])))
    ambitos[cfg["ambito_mundo"]] = {
        "ambito_id": cfg["ambito_mundo"], "nombre": f"Mundo (Maddison {cfg['version']})",
        "tipo": "agregado", "alias": ["Mundo", "World", cfg["ambito_mundo"]],
        "composicion_y_metodo": (
            f"Agregado mundial de la {cita}, hoja 'Regional data' (columnas 'World GDP pc' y "
            f"'World Population'). Descripción de la hoja: '{descripcion}'. "
            f"Regiones que lo forman: {', '.join(r for _, r in regiones)}. No es el mismo agregado que el "
            f"'Mundo' del Banco Mundial (WLD). Años con dato desde {cfg['anio_inicio']}: "
            f"{anios_de(cfg['ambito_mundo'])}."
        ),
    }
    for _, region in regiones:
        ambito_id, nombre = cfg["regiones"][region]
        paises = sorted(miembros_region.get(region, []))
        ambitos[ambito_id] = {
            "ambito_id": ambito_id, "nombre": nombre, "tipo": "agregado",
            "alias": [nombre, region, ambito_id],
            "composicion_y_metodo": (
                f"Región '{region}' de la {cita}, hoja 'Regional data'. Descripción de la hoja: "
                f"'{descripcion}'. Países de la región según la columna 'region' de la hoja "
                f"'Full data': {len(paises)} economías: {', '.join(paises)}. No es el mismo "
                f"agregado que las regiones del Banco Mundial. Años con dato desde "
                f"{cfg['anio_inicio']}: {anios_de(ambito_id)}."
            ),
        }
    return indicadores, ambitos, observaciones


# ------------------------------------------------------------------------------- FRED

def leer_fred(carpeta, cfg):
    indicadores, observaciones = [], []
    for serie, clasificacion in cfg["series"].items():
        if not (existe(carpeta / f"{serie}_metadatos.xlsx") and existe(carpeta / f"{serie}.csv")):
            continue
        readme = pd.read_excel(carpeta / f"{serie}_metadatos.xlsx", sheet_name="README", header=None)
        fila = next(f for f in readme.itertuples(index=False) if str(f[0]).strip() == serie)
        # Formato: "<título>, <unidad>, <frecuencia>, <ajuste estacional>"
        titulo, unidad, frecuencia, ajuste = [p.strip() for p in str(fila[1]).rsplit(", ", 3)]
        actualizado = str(fila[2]).strip() if pd.notna(fila[2]) else ""
        por_anio = cfg["observaciones_por_anio"][frecuencia]
        indicador_id = f"{serie}.MEDIA_ANUAL"
        indicadores.append({
            "indicador_id": indicador_id,
            "nombre": f"{titulo} (media anual)",
            "definicion": (f"Media anual calculada a partir de la serie {serie} de FRED "
                           f"({titulo}; {frecuencia}, {ajuste}). Solo se incluyen años con las "
                           f"{por_anio} observaciones completas. {actualizado}."),
            "unidad": unidad, "anio_base": anio_base_de(unidad),
            "tipo_medida": clasificacion["tipo_medida"], "precios": clasificacion["precios"],
            "frecuencia": "anual", "fuente_id": f"FRED_{serie}",
        })

        archivo = carpeta / f"{serie}.csv"
        datos = pd.read_csv(archivo, dtype=str, keep_default_na=False)
        datos["linea"] = datos.index + 2           # línea del CSV (la 1 es la cabecera)
        datos = datos[~datos[serie].isin(["", "."])]   # '.' es el ausente de FRED
        datos["valor"] = pd.to_numeric(datos[serie])  # cualquier otro texto -> error
        datos["anio"] = pd.to_datetime(datos["observation_date"]).dt.year
        for anio, grupo in datos.groupby("anio"):
            if len(grupo) != por_anio:
                continue  # año incompleto (p. ej. el año en curso)
            observaciones.append({
                "indicador_id": indicador_id, "ambito_id": clasificacion["ambito"],
                "fuente_id": f"FRED_{serie}", "anio": int(anio), "valor": float(grupo["valor"].mean()),
                "archivo_origen": relativa(archivo),
                "fila_origen": (f"media de {por_anio} observaciones, líneas "
                                f"{grupo['linea'].min()}-{grupo['linea'].max()} del CSV"),
            })
    return indicadores, observaciones


# -------------------------------------------------------------------------------- FMI

XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"


def leer_lista_codigos(archivo):
    """Lista de códigos SDMX del FMI -> {código: {idioma: nombre}}."""
    return {codigo.get("id"): {n.get(XML_LANG): n.text.strip() for n in codigo if n.tag.endswith("}Name")}
            for codigo in ET.parse(archivo).getroot().iter() if codigo.tag.endswith("}Code")}


def leer_sdmx(archivo):
    """XML SDMX 2.1 StructureSpecificData del FMI.

    Devuelve (atributos del DataSet, series, grupos). Cada serie es (atributos, [(año,
    valor)]); los grupos son los atributos de los elementos Group (metadatos por indicador,
    o por país e indicador, como LATEST_ACTUAL_ANNUAL_DATA).
    """
    raiz = ET.parse(archivo).getroot()
    dataset = next(e for e in raiz if e.tag.endswith("}DataSet"))
    series, grupos = [], []
    for elemento in dataset:
        if elemento.tag.endswith("Series"):
            series.append((dict(elemento.attrib),
                           [(o.get("TIME_PERIOD"), o.get("OBS_VALUE")) for o in elemento]))
        elif elemento.tag.endswith("Group"):
            grupos.append(dict(elemento.attrib))
    return dataset.attrib, series, grupos


def indicador_fmi(indicador_id, grupo, unidades, clasificacion, fuente_id, definicion):
    """Fila de la tabla indicadores con el nombre y la unidad que da el FMI."""
    if grupo.get("UNIT"):
        unidad = unidades[grupo["UNIT"]]["en"]
    else:   # LUR no trae UNIT: se deja constancia en lugar de inventarla
        unidad = f"{grupo['SERIES_NAME']} (sin atributo UNIT en la API; STATISTICAL_MEASURES = {grupo.get('STATISTICAL_MEASURES')})"
    return {"indicador_id": indicador_id, "nombre": f"{grupo['SERIES_NAME']} (FMI)",
            "definicion": definicion, "unidad": unidad, "anio_base": None,
            "tipo_medida": clasificacion["tipo_medida"], "precios": clasificacion["precios"],
            "frecuencia": "anual", "fuente_id": fuente_id}


def primer_anio(etiqueta):
    """'2025' -> 2025; 'FY2024/25' -> 2024. En los ejercicios fiscales se toma el primer año:
    según el país, el FMI asigna el ejercicio t/t+1 al año t o al t+1 (p. ej. Puerto Rico:
    FY(t-1/t) = CY(t)), y quedarse con el primero nunca deja entrar una estimación."""
    return int(re.search(r"(\d{4})", etiqueta).group(1))


def leer_weo(archivo, cfg, nombres):
    """World Economic Outlook: solo años observados de cada país. Devuelve (indicadores,
    ámbitos nuevos {código: nombre en inglés}, observaciones, últimos años observados)."""
    atributos, series, grupos = leer_sdmx(archivo)
    unidades = leer_lista_codigos(archivo.parent / "unidades.xml")
    grupos_ind = {g["INDICATOR"]: g for g in grupos if "COUNTRY" not in g}
    ultimo = {(g["COUNTRY"], g["INDICATOR"]): g.get("LATEST_ACTUAL_ANNUAL_DATA")
              for g in grupos if "COUNTRY" in g}
    edicion = atributos.get("PUBLICATION_DATE", "")[:10]
    patron = re.compile(cfg["patron_grupos"])

    indicadores = []
    for codigo, clasificacion in cfg["indicadores"].items():
        indicadores.append(indicador_fmi(
            f"WEO.{codigo}", grupos_ind[codigo], unidades, clasificacion, "FMI_WEO",
            f"{grupos_ind[codigo]['SERIES_NAME']}. World Economic Outlook del FMI, edición publicada el "
            f"{edicion}. Solo se cargan los años observados de cada país: hasta el último año que el "
            "FMI marca como dato real (LATEST_ACTUAL_ANNUAL_DATA, «Estimates Start After»); las "
            "estimaciones y proyecciones posteriores no se cargan. Si el país publica por ejercicio "
            "fiscal, se toma el primer año del ejercicio. Las fuentes y definiciones nacionales "
            "figuran en los atributos de cada serie en el XML."))

    ambitos, observaciones, limites, omitidas, grupos_excluidos = {}, [], [], [], set()
    for serie, obs in series:
        pais, indicador = serie["COUNTRY"], serie["INDICATOR"]
        if patron.match(pais):
            grupos_excluidos.add(pais)
            continue
        if not ultimo.get((pais, indicador)):
            omitidas.append(f"{pais}-{indicador}")
            continue          # sin último año observado no se puede separar dato y proyección
        limite = primer_anio(ultimo[(pais, indicador)])
        limites.append({"indicador_id": f"WEO.{indicador}", "ambito_id": pais, "ultimo_observado": limite})
        ambitos[pais] = nombres.get(pais, {}).get("en", pais)
        for anio, valor in obs:
            if int(anio) > limite or valor is None or not math.isfinite(float(valor)):
                continue
            observaciones.append({
                "indicador_id": f"WEO.{indicador}", "ambito_id": pais, "fuente_id": "FMI_WEO",
                "anio": int(anio), "valor": float(valor), "archivo_origen": relativa(archivo),
                "fila_origen": f"serie COUNTRY={pais} INDICATOR={indicador}, TIME_PERIOD={anio}",
            })
    print(f"WEO: {len(grupos_excluidos)} grupos de países excluidos ({', '.join(sorted(grupos_excluidos))})")
    if omitidas:
        avisar(f"WEO: series sin LATEST_ACTUAL_ANNUAL_DATA, no se cargan: {', '.join(omitidas)}")
    return indicadores, ambitos, observaciones, limites


def leer_hpd(archivo, cfg, nombres, patron_grupos):
    """Historical Public Debt Database desde cfg['anio_inicio']. Devuelve (indicador,
    ámbitos nuevos {código: nombre en inglés}, observaciones)."""
    atributos, series, grupos = leer_sdmx(archivo)
    unidades = leer_lista_codigos(archivo.parent / "unidades.xml")
    grupos_ind = [g for g in grupos if "COUNTRY" not in g]
    if len(grupos_ind) != 1:
        raise ValueError(f"{archivo.name}: se esperaba un solo indicador y hay {len(grupos_ind)}")
    patron = re.compile(patron_grupos)
    indicador = indicador_fmi(
        cfg["indicador_id"], grupos_ind[0], unidades, cfg, "FMI_HPD",
        f"{grupos_ind[0]['SERIES_NAME']}. Historical Public Debt Database del FMI "
        f"({atributos.get('SHORT_SOURCE_CITATION', '')}). Recopilación de fuentes históricas; "
        "la base termina en 2015.")
    ambitos, observaciones = {}, []
    for serie, obs in series:
        pais = serie["COUNTRY"]
        if patron.match(pais):
            continue
        ambitos[pais] = nombres.get(pais, {}).get("en", pais)
        for anio, valor in obs:
            if int(anio) < cfg["anio_inicio"] or valor is None or not math.isfinite(float(valor)):
                continue
            observaciones.append({
                "indicador_id": cfg["indicador_id"], "ambito_id": pais, "fuente_id": "FMI_HPD",
                "anio": int(anio), "valor": float(valor), "archivo_origen": relativa(archivo),
                "fila_origen": f"serie COUNTRY={pais} INDICATOR={serie['INDICATOR']}, TIME_PERIOD={anio}",
            })
    return indicador, ambitos, observaciones


# --------------------------------------------------------------------------- Eurostat

def celdas_jsonstat(datos):
    """Recorre los valores de un JSON-stat 2.0 de Eurostat.

    Los valores vienen en un diccionario {índice plano: valor}. El índice plano recorre
    las dimensiones (datos["id"], con tamaños datos["size"]) en orden, como las filas
    de una tabla: la última dimensión (el tiempo) es la que cambia más deprisa.
    Devuelve (índice plano, {dimensión: código}, valor, estado).
    """
    if not isinstance(datos["value"], dict):
        raise ValueError("Formato JSON-stat no previsto: 'value' no es un diccionario")
    codigos = []
    for dimension in datos["id"]:
        indice = datos["dimension"][dimension]["category"]["index"]   # código -> posición
        codigos.append(sorted(indice, key=indice.get))
    for plano, valor in datos["value"].items():
        resto, posiciones = int(plano), []
        for tamano in reversed(datos["size"]):
            resto, posicion = divmod(resto, tamano)
            posiciones.insert(0, posicion)
        celda = {d: codigos[k][p] for k, (d, p) in enumerate(zip(datos["id"], posiciones))}
        yield int(plano), celda, valor, datos.get("status", {}).get(plano)


def describir_agregado_eurostat(geo, etiqueta, conjuntos):
    """Texto de composicion_y_metodo a partir de la etiqueta que publica Eurostat."""
    if re.search(r"EA\d+-\d{4}", etiqueta):
        composicion = ("composición cambiante: cada año incluye los países que formaban "
                       "parte de la zona euro ese año (la etiqueta enumera las ampliaciones)")
    else:
        composicion = ("composición fija: los países actuales que indica la etiqueta, en "
                       "todos los años de la serie, también en los años anteriores a que "
                       "entraran")
    return (f"Agregado de Eurostat ({geo}): '{etiqueta}'. {composicion.capitalize()}. "
            f"Valores calculados por Eurostat, no por este proyecto, en: {', '.join(conjuntos)}. "
            "No es el mismo agregado que la zona euro (EMU) o la Unión Europea (EUU) del "
            "Banco Mundial.")


def leer_eurostat(carpeta, cfg):
    indicadores, observaciones = [], []
    paises, agregados = {}, {}      # alias de países; geo -> (etiqueta, conjuntos)
    for conjunto, definicion in cfg["conjuntos"].items():
        archivo = carpeta / f"{conjunto}.json"
        datos = leer_json(archivo)
        etiquetas = {d: datos["dimension"][d]["category"]["label"] for d in datos["id"]}
        fuente_id = f"EUROSTAT_{conjunto}"

        # La respuesta debe contener exactamente lo que se pidió.
        for dimension, codigo in definicion["filtros"].items():
            if list(etiquetas[dimension]) != [codigo]:
                raise ValueError(f"{archivo.name}: {dimension} = {list(etiquetas[dimension])}, "
                                 f"se esperaba solo {codigo}")
        if set(etiquetas["geo"]) != set(definicion["geo"]):
            raise ValueError(f"{archivo.name}: ámbitos {list(etiquetas['geo'])}, "
                             f"se esperaban {definicion['geo']}")

        conceptos = ", ".join(etiquetas[d][c] for d, c in definicion["filtros"].items()
                              if d != "unit")
        mes = definicion.get("mes")
        metadatos = next((a["href"] for a in datos["extension"]["annotation"]
                          if a["type"] == "ESMS_HTML"), "")
        unidad = etiquetas["unit"][definicion["filtros"]["unit"]]
        indicadores.append({
            "indicador_id": definicion["indicador_id"],
            "nombre": (f"{conceptos}, {unidad}" + (f", dato del mes {mes}" if mes else "")
                       + " (Eurostat)"),
            "definicion": (f"{' '.join(definicion['nota'].split())} Conjunto {conjunto} de "
                           f"Eurostat: '{datos['label']}'. Metadatos: {metadatos}"),
            "unidad": unidad, "anio_base": anio_base_de(unidad),
            "tipo_medida": definicion["tipo_medida"], "precios": definicion["precios"],
            "frecuencia": "anual", "fuente_id": fuente_id,
        })

        for plano, celda, valor, estado in celdas_jsonstat(datos):
            geo, tiempo = celda["geo"], celda["time"]
            if mes:
                anio, _, mes_dato = tiempo.partition("-")
                if mes_dato != mes:
                    continue               # solo el mes elegido (diciembre)
            else:
                anio = tiempo
            if valor is None:
                continue                   # ausente: se descarta, no se convierte en cero
            if geo in cfg["paises"]:
                ambito_id = cfg["paises"][geo]
                paises.setdefault(ambito_id, {geo, etiquetas["geo"][geo]})
            else:
                ambito_id = f"ESTAT_{geo}"
                agregados.setdefault(geo, (etiquetas["geo"][geo], set()))[1].add(conjunto)
            observaciones.append({
                "indicador_id": definicion["indicador_id"], "ambito_id": ambito_id,
                "fuente_id": fuente_id, "anio": int(anio), "valor": float(valor),
                "archivo_origen": relativa(archivo),
                "fila_origen": (f"valor {plano} del JSON-stat (geo={geo}, time={tiempo})"
                                + (f", estado '{estado}'" if estado else "")),
            })

    ambitos = {f"ESTAT_{geo}": {
        "ambito_id": f"ESTAT_{geo}", "nombre": etiqueta, "tipo": "agregado",
        "alias": [etiqueta, geo],
        "composicion_y_metodo": describir_agregado_eurostat(geo, etiqueta, sorted(conjuntos)),
    } for geo, (etiqueta, conjuntos) in agregados.items()}
    return indicadores, ambitos, paises, observaciones


# ------------------------------------------------------------------- comprobaciones

COMPROBACIONES = {
    "duplicados en la clave única": """
        SELECT count(*) FROM (SELECT indicador_id, ambito_id, fuente_id, anio
                              FROM observaciones GROUP BY ALL HAVING count(*) > 1)""",
    "valores no numéricos o no finitos": """
        SELECT count(*) FROM observaciones WHERE valor IS NULL OR NOT isfinite(valor)""",
    "indicadores sin unidad, tipo_medida o precios": """
        SELECT count(*) FROM indicadores
        WHERE coalesce(trim(unidad), '') = '' OR tipo_medida IS NULL OR precios IS NULL""",
    "observaciones con indicador inexistente": """
        SELECT count(*) FROM observaciones o ANTI JOIN indicadores i USING (indicador_id)""",
    "observaciones con ámbito inexistente": """
        SELECT count(*) FROM observaciones o ANTI JOIN ambitos a USING (ambito_id)""",
    "observaciones con fuente inexistente": """
        SELECT count(*) FROM observaciones o ANTI JOIN fuentes f USING (fuente_id)""",
    "indicadores con fuente inexistente": """
        SELECT count(*) FROM indicadores i ANTI JOIN fuentes f USING (fuente_id)""",
    "observaciones de años futuros": """
        SELECT count(*) FROM observaciones WHERE anio > year(current_date)""",
    # Requisito crítico: del WEO solo entran datos observados. Se comprueba contra la tabla
    # temporal weo_ultimo_observado (último año real de cada país e indicador, leído del XML):
    # ninguna observación puede ser posterior ni pertenecer a una serie sin ese dato.
    "WEO: años posteriores al último observado (estimaciones o proyecciones)": """
        SELECT count(*) FROM observaciones o
        LEFT JOIN weo_ultimo_observado u USING (indicador_id, ambito_id)
        WHERE o.fuente_id = 'FMI_WEO' AND (u.ultimo_observado IS NULL OR o.anio > u.ultimo_observado)""",
}


def comprobar(conexion):
    print("\nComprobaciones")
    errores = 0
    for descripcion, consulta in COMPROBACIONES.items():
        n = conexion.execute(consulta).fetchone()[0]
        print(f"  {'OK   ' if n == 0 else 'FALLO'} {descripcion}: {n}")
        errores += n
    return errores == 0


def resumen(conexion, inicios):
    """Imprime recuentos y huecos. `inicios`: indicador_id -> año desde el que se pidieron datos."""
    print("\nObservaciones por fuente e indicador")
    print(conexion.execute("""
        SELECT fuente_id, indicador_id, count(*) AS n, count(DISTINCT ambito_id) AS ambitos,
               min(anio) AS desde, max(anio) AS hasta
        FROM observaciones GROUP BY ALL ORDER BY fuente_id, indicador_id""").df().to_string(index=False))

    print("\nHuecos relevantes (series que empiezan después del año pedido o con años intermedios vacíos)")
    conexion.register("inicios", pd.DataFrame(list(inicios.items()), columns=["indicador_id", "pedido"]))
    huecos = conexion.execute("""
        WITH por_ambito AS (SELECT indicador_id, ambito_id, min(anio) AS desde, max(anio) AS hasta,
                                   count(*) AS n
                            FROM observaciones GROUP BY ALL)
        -- Los ámbitos con el mismo hueco se agrupan en una sola línea.
        SELECT p.indicador_id, i.pedido AS pedido_desde, p.desde,
               (p.hasta - p.desde + 1) - p.n AS anios_vacios_intermedios,
               string_agg(p.ambito_id, ', ' ORDER BY p.ambito_id) AS ambitos
        FROM por_ambito p JOIN inicios i USING (indicador_id)
        WHERE p.desde > i.pedido OR (p.hasta - p.desde + 1) > p.n
        GROUP BY ALL ORDER BY p.indicador_id, p.desde""").df()
    conexion.unregister("inicios")
    print(huecos.to_string(index=False))

    sin_datos = conexion.execute("""
        SELECT i.indicador_id, string_agg(a.ambito_id, ', ' ORDER BY a.ambito_id) AS ambitos_sin_datos
        FROM indicadores i JOIN ambitos a ON a.ambito_id IN (
            SELECT DISTINCT ambito_id FROM observaciones o2
            JOIN indicadores i2 USING (indicador_id) WHERE i2.fuente_id LIKE 'BM_%')
        WHERE i.fuente_id LIKE 'BM_%' AND NOT EXISTS (
            SELECT 1 FROM observaciones o WHERE o.indicador_id = i.indicador_id
                                            AND o.ambito_id = a.ambito_id)
        GROUP BY ALL ORDER BY 1""").df()
    if not sin_datos.empty:
        print("\nÁmbitos del Banco Mundial sin ningún dato para el indicador")
        print(sin_datos.to_string(index=False))


# ------------------------------------------------------------------------------ main

def ambitos_de_fuente(ambitos, nuevos, nombres_es, fuente):
    """Añade los ámbitos de una fuente que aún no existen ({código: nombre en la fuente}),
    con el nombre en español del FMI si lo hay, y el nombre de la fuente como alias."""
    for codigo, nombre_fuente in nuevos.items():
        if codigo in ambitos:
            if nombre_fuente not in ambitos[codigo]["alias"]:
                ambitos[codigo]["alias"].append(nombre_fuente)
            continue
        nombre = nombres_es.get(codigo, nombre_fuente)
        ambitos[codigo] = {"ambito_id": codigo, "nombre": nombre, "tipo": "pais",
                           "alias": list(dict.fromkeys([nombre, codigo, nombre_fuente])),
                           "composicion_y_metodo": None}
        if codigo not in nombres_es:
            avisar(f"{fuente}: el ámbito {codigo} no tiene nombre en español en CL_COUNTRY; se usa '{nombre_fuente}'")


def main():
    config = cargar_config()
    cfg = config["series"]
    brutos = ruta(config["rutas"]["series_brutos"])

    fuentes = leer_fuentes()
    ids_fuentes = {f["fuente_id"] for f in fuentes}
    ind_bm, ambitos, obs_bm = leer_banco_mundial(brutos / "banco_mundial", cfg["banco_mundial"])

    # Nombres en español de la lista de códigos del FMI (para los ámbitos fuera del Banco Mundial).
    lista_paises = brutos / "fmi" / "paises.xml"
    nombres_fmi = leer_lista_codigos(lista_paises) if existe(lista_paises) else {}
    nombres_es = {c: n["es"] for c, n in nombres_fmi.items() if n.get("es")}

    archivo_mpd = brutos / "maddison" / cfg["maddison"]["archivo"]
    ind_mpd, obs_mpd = [], []
    if existe(archivo_mpd):
        ind_mpd, ambitos_mpd, obs_mpd = leer_maddison(archivo_mpd, cfg["maddison"], nombres_es)
        # Los países de Maddison usan el mismo código ISO3 que el Banco Mundial: si ya existen,
        # su nombre de Maddison se añade como alias; si no, son ámbitos nuevos.
        for codigo, ambito in ambitos_mpd.items():
            if codigo in ambitos:
                for alias in ambito["alias"]:
                    if alias not in ambitos[codigo]["alias"]:
                        ambitos[codigo]["alias"].append(alias)
            else:
                ambitos[codigo] = ambito

    ind_fred, obs_fred = leer_fred(brutos / "fred", cfg["fred"])

    ind_fmi, obs_fmi, limites_weo = [], [], []
    for clave in ("weo", "hpd"):
        archivo = brutos / "fmi" / f"{clave}.xml"
        if not (existe(archivo) and existe(brutos / "fmi" / "unidades.xml")):
            continue
        if f"FMI_{clave.upper()}" not in ids_fuentes:
            avisar(f"{relativa(archivo)} no está registrado en fuentes.csv: se omite")
            continue
        if clave == "weo":
            indicadores_weo, nuevos, observaciones, limites_weo = leer_weo(archivo, cfg["fmi"]["weo"], nombres_fmi)
            ind_fmi += indicadores_weo
        else:
            indicador, nuevos, observaciones = leer_hpd(archivo, cfg["fmi"]["hpd"], nombres_fmi,
                                                        cfg["fmi"]["weo"]["patron_grupos"])
            ind_fmi.append(indicador)
        ambitos_de_fuente(ambitos, nuevos, nombres_es, f"FMI {clave.upper()}")
        obs_fmi += observaciones

    ind_est, agregados_est, alias_est, obs_est = leer_eurostat(brutos / "eurostat", cfg["eurostat"])
    # Los países de Eurostat usan su propio código (p. ej. EL): se añade como alias. Los
    # agregados de Eurostat son ámbitos propios.
    for codigo, nombres in alias_est.items():
        for nombre in sorted(nombres):
            if nombre not in ambitos[codigo]["alias"]:
                ambitos[codigo]["alias"].append(nombre)
    ambitos |= agregados_est

    indicadores = ind_bm + ind_mpd + ind_fred + ind_fmi + ind_est
    faltan = [i["indicador_id"] for i in indicadores if i["indicador_id"] not in cfg["unidades_es"]]
    if faltan:
        sys.exit(f"Falta la unidad en español (series.unidades_es) de: {', '.join(faltan)}")
    for i in indicadores:
        i["unidad_es"] = cfg["unidades_es"][i["indicador_id"]]

    tablas = {
        "fuentes": pd.DataFrame(fuentes),
        "indicadores": pd.DataFrame(indicadores),
        "ambitos": pd.DataFrame(list(ambitos.values())),
        "observaciones": pd.DataFrame(obs_bm + obs_mpd + obs_fred + obs_fmi + obs_est),
    }

    base = ruta(config["rutas"]["base_duckdb"])
    base.unlink(missing_ok=True)  # se reconstruye siempre desde los brutos
    with duckdb.connect(str(base)) as conexion:
        crear_esquema(conexion)
        for nombre, tabla in tablas.items():  # orden: primero las tablas referenciadas
            conexion.register("tabla_nueva", tabla)
            columnas = ", ".join(tabla.columns)
            conexion.execute(f"INSERT INTO {nombre} ({columnas}) SELECT {columnas} FROM tabla_nueva")
            conexion.unregister("tabla_nueva")
            print(f"{nombre}: {len(tabla)} filas")
        # Tabla temporal (no se guarda en la base) para la comprobación del WEO.
        conexion.execute("CREATE TEMP TABLE weo_ultimo_observado (indicador_id VARCHAR, "
                         "ambito_id VARCHAR, ultimo_observado INTEGER)")
        if limites_weo:
            conexion.register("limites", pd.DataFrame(limites_weo))
            conexion.execute("INSERT INTO weo_ultimo_observado SELECT indicador_id, ambito_id, "
                             "ultimo_observado FROM limites")
            conexion.unregister("limites")
        correcto = comprobar(conexion)
        # Año desde el que se pidió cada indicador (FRED, FMI y Eurostat: se descarga la serie
        # completa, así que se compara con su primer año).
        inicios = {i["indicador_id"]: cfg["banco_mundial"]["anio_inicio"] for i in ind_bm}
        inicios |= {i["indicador_id"]: cfg["maddison"]["anio_inicio"] for i in ind_mpd}
        inicios |= {i["indicador_id"]: int(tablas["observaciones"].query(
            "indicador_id == @i['indicador_id']")["anio"].min()) for i in ind_fred + ind_fmi + ind_est}
        resumen(conexion, inicios)
    if AVISOS:
        print(f"\nAvisos de la carga ({len(AVISOS)}):")
        for aviso in AVISOS:
            print(f"  - {aviso}")
    if not correcto:
        sys.exit("Hay comprobaciones fallidas: revisa los datos antes de usar la base.")
    print(f"\nBase creada en {relativa(base)}")


if __name__ == "__main__":
    main()
