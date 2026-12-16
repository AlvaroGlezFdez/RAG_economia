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
Al final se ejecutan comprobaciones de calidad y se imprime un resumen.
"""

import csv
import json
import re
import sys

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
    for registro in leer_json(carpeta / "ambitos.json")[1]:
        codigo = registro["id"]
        es_agregado = codigo in cfg["agregados"]
        composicion = None
        if es_agregado:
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
        indicador = leer_json(carpeta / f"indicador_{codigo}.json")[1][0]
        variable = leer_json(carpeta / f"serie_{codigo}.json")["source"][0]["concept"][0]["variable"][0]
        meta = {m["id"]: m["value"] for m in variable["metatype"]}
        unidad = meta["Unitofmeasure"]
        indicadores.append({
            "indicador_id": codigo,
            "nombre": indicador["name"],
            "definicion": (f"{indicador['sourceNote'].strip()} Método de agregación del Banco "
                           f"Mundial para agregados: {meta['Aggregationmethod']}."),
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

def leer_maddison(archivo, cfg, paises):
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

    observaciones = []
    datos = libro["Full data"]
    cabecera = list(datos.iloc[0])
    datos = datos.iloc[1:].set_axis(cabecera, axis=1)
    # El índice se conserva al filtrar, así que sigue apuntando a la fila del Excel.
    datos = datos[datos["countrycode"].isin(paises) & (datos["year"] >= cfg["anio_inicio"])]
    nombres_maddison = {}
    for indice, fila in datos.iterrows():
        nombres_maddison[fila["countrycode"]] = str(fila["country"]).strip()
        for columna, indicador_id in (("gdppc", "MPD_GDPPC"), ("pop", "MPD_POP")):
            if pd.isna(fila[columna]):
                continue
            observaciones.append({
                "indicador_id": indicador_id, "ambito_id": fila["countrycode"],
                "fuente_id": fuente_id, "anio": int(fila["year"]), "valor": float(fila[columna]),
                # indice 0 es la fila 1 del Excel (cabecera)
                "archivo_origen": relativa(archivo), "fila_origen": f"hoja Full data, fila {indice + 1}",
            })

    # Mundo: hoja Regional data. Fila 1: títulos de bloque; fila 2: nombres de columna.
    regional = libro["Regional data"]
    titulos, columnas = list(regional.iloc[0]), list(regional.iloc[1])
    col_pib = next(i for i, t in enumerate(titulos) if str(t).strip() == "World GDP pc")
    col_pob = next(i for i, c in enumerate(columnas) if str(c).strip() == "World Population")
    regiones = [str(c).strip() for c in columnas[1:col_pib] if pd.notna(c)]
    anios_mundo = []
    for indice in range(2, len(regional)):
        anio = regional.iat[indice, 0]
        if pd.isna(anio) or anio < cfg["anio_inicio"]:
            continue
        for col, indicador_id in ((col_pib, "MPD_GDPPC"), (col_pob, "MPD_POP")):
            valor = regional.iat[indice, col]
            if pd.isna(valor):
                continue
            if indicador_id == "MPD_GDPPC":
                anios_mundo.append(int(anio))
            observaciones.append({
                "indicador_id": indicador_id, "ambito_id": cfg["ambito_mundo"],
                "fuente_id": fuente_id, "anio": int(anio), "valor": float(valor),
                "archivo_origen": relativa(archivo),
                "fila_origen": f"hoja Regional data, fila {indice + 1}, columna {col + 1}",
            })

    mundo = {
        "ambito_id": cfg["ambito_mundo"], "nombre": f"Mundo (Maddison {cfg['version']})",
        "tipo": "agregado", "alias": ["Mundo", "World", cfg["ambito_mundo"]],
        "composicion_y_metodo": (
            f"Agregado mundial de la {cita}, hoja 'Regional data' (columnas 'World GDP pc' y "
            f"'World Population'). Descripción de la hoja: '{str(titulos[1]).strip()}'. "
            f"Regiones que lo forman: {', '.join(regiones)}. No es el mismo agregado que el "
            f"'Mundo' del Banco Mundial (WLD). Años con dato desde {cfg['anio_inicio']}: "
            f"{', '.join(map(str, anios_mundo))}."
        ),
    }
    return indicadores, mundo, nombres_maddison, observaciones


# ------------------------------------------------------------------------------- FRED

def leer_fred(carpeta, cfg):
    indicadores, observaciones = [], []
    for serie, clasificacion in cfg["series"].items():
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

def main():
    config = cargar_config()
    cfg = config["series"]
    brutos = ruta(config["rutas"]["series_brutos"])

    fuentes = leer_fuentes()
    ind_bm, ambitos, obs_bm = leer_banco_mundial(brutos / "banco_mundial", cfg["banco_mundial"])
    ind_mpd, mundo_mpd, nombres_mpd, obs_mpd = leer_maddison(
        brutos / "maddison" / cfg["maddison"]["archivo"], cfg["maddison"], cfg["banco_mundial"]["paises"])
    ind_fred, obs_fred = leer_fred(brutos / "fred", cfg["fred"])
    ind_est, agregados_est, alias_est, obs_est = leer_eurostat(brutos / "eurostat", cfg["eurostat"])

    # Los países de Maddison y Eurostat usan el mismo código ISO3 que el Banco Mundial:
    # se añaden sus nombres (y el código de Eurostat, p. ej. EL) como alias. El mundo de
    # Maddison y los agregados de Eurostat son ámbitos propios.
    alias_nuevos = [(codigo, {nombre}) for codigo, nombre in nombres_mpd.items()]
    for codigo, nombres in alias_nuevos + list(alias_est.items()):
        for nombre in sorted(nombres):
            if nombre not in ambitos[codigo]["alias"]:
                ambitos[codigo]["alias"].append(nombre)
    ambitos[mundo_mpd["ambito_id"]] = mundo_mpd
    ambitos |= agregados_est

    indicadores = ind_bm + ind_mpd + ind_fred + ind_est
    faltan = [i["indicador_id"] for i in indicadores if i["indicador_id"] not in cfg["unidades_es"]]
    if faltan:
        sys.exit(f"Falta la unidad en español (series.unidades_es) de: {', '.join(faltan)}")
    for i in indicadores:
        i["unidad_es"] = cfg["unidades_es"][i["indicador_id"]]

    tablas = {
        "fuentes": pd.DataFrame(fuentes),
        "indicadores": pd.DataFrame(indicadores),
        "ambitos": pd.DataFrame(list(ambitos.values())),
        "observaciones": pd.DataFrame(obs_bm + obs_mpd + obs_fred + obs_est),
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
        correcto = comprobar(conexion)
        # Año desde el que se pidió cada indicador (FRED y Eurostat: se descarga la serie
        # completa, así que se compara con su primer año).
        inicios = {i["indicador_id"]: cfg["banco_mundial"]["anio_inicio"] for i in ind_bm}
        inicios |= {i["indicador_id"]: cfg["maddison"]["anio_inicio"] for i in ind_mpd}
        inicios |= {i["indicador_id"]: int(tablas["observaciones"].query(
            "indicador_id == @i['indicador_id']")["anio"].min()) for i in ind_fred + ind_est}
        resumen(conexion, inicios)
    if not correcto:
        sys.exit("Hay comprobaciones fallidas: revisa los datos antes de usar la base.")
    print(f"\nBase creada en {relativa(base)}")


if __name__ == "__main__":
    main()
