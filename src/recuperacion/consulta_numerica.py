"""Ruta numérica: cifras de DuckDB con consultas parametrizadas y cálculos deterministas.

El LLM nunca escribe SQL. El router (src/generacion/interpretar.py) solo elige, de un
catálogo cerrado, un indicador, uno o varios ámbitos, un periodo y una operación; este
módulo valida esos ids, construye la consulta con parámetros (?) sobre la base abierta en
solo lectura y hace los cálculos en Python:

- valores: las observaciones del periodo.
- variacion_entre_anios: entre el primer y el último año. Para un nivel, variación
  porcentual ((fin / inicio) - 1) * 100; para una tasa, diferencia en puntos porcentuales.
- crecimiento_acumulado: compone las tasas de variación anuales, producto de (1 + g/100),
  nunca sumándolas. Solo para tasas que son variaciones (consulta_numerica.tasas_de_variacion);
  para un nivel equivale a la variación porcentual entre los dos años.
- comparar_ambitos: los valores de cada ámbito y, en el primer y el último año con dato en
  todos ellos, la diferencia en puntos porcentuales (tasas) o el cociente en % (niveles)
  del primer ámbito respecto a cada uno de los demás.

Los cálculos usan siempre el valor exacto. En los bloques de evidencia que recibe el LLM las
cifras van redondeadas por el código (consulta_numerica.decimales_evidencia: 1 decimal en
tasas y resultados de cálculos, 0 en importes) y con la unidad en español (unidad_es); la
tabla de auditoría conserva el valor exacto.

Antes de calcular se comprueba que las unidades y la definición son compatibles; si no lo
son, no se calcula y se explica por qué. Nunca se interpola: si falta un año se declara
(«sin dato para 1933; la serie empieza en 1991»). Si la misma magnitud viene de varias
fuentes (consulta_numerica.magnitudes), se devuelven todas, cada una por separado.
"""

import math
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache

import duckdb

from src.config import cargar_config, ruta

OPERACIONES = ("valores", "variacion_entre_anios", "crecimiento_acumulado", "comparar_ambitos")

# Textos que acompañan a cada cifra para que no se malinterprete.
PRECIOS = {"real": "real (a precios constantes, descontada la inflación)",
           "nominal": "nominal (a precios corrientes, incluye la inflación)",
           "no_aplica": "no aplica (es una tasa o una proporción, no un importe)"}
MEDIDAS = {"nivel": "nivel (magnitud)", "tasa": "tasa (porcentaje)"}

SQL_OBSERVACIONES = """
SELECT o.anio, o.valor, o.fuente_id, o.archivo_origen, o.fila_origen
FROM observaciones AS o
WHERE o.indicador_id = ? AND o.ambito_id = ? AND o.anio BETWEEN ? AND ?
ORDER BY o.anio"""

SQL_COBERTURA = """
SELECT min(anio), max(anio), count(*)
FROM observaciones
WHERE indicador_id = ? AND ambito_id = ?"""


# ----------------------------------------------------------------- base y catálogo

def abrir_base():
    """Conexión a DuckDB en solo lectura: la aplicación no puede modificar los datos."""
    return duckdb.connect(str(ruta(cargar_config()["rutas"]["base_duckdb"])), read_only=True)


@lru_cache(maxsize=1)
def catalogo():
    """Indicadores, ámbitos y fuentes de la base, más la cobertura (años) de cada par
    indicador-ámbito. Se lee una vez; es lo único que el router puede elegir."""
    con = abrir_base()
    try:
        indicadores = {fila[0]: dict(zip(
            ["indicador_id", "nombre", "definicion", "unidad", "unidad_es", "anio_base", "tipo_medida",
             "precios", "fuente_id"], fila)) for fila in con.execute(
            "SELECT indicador_id, nombre, definicion, unidad, unidad_es, anio_base, tipo_medida, precios, "
            "fuente_id FROM indicadores ORDER BY indicador_id").fetchall()}
        ambitos = {fila[0]: dict(zip(["ambito_id", "nombre", "tipo", "alias", "composicion_y_metodo"], fila))
                   for fila in con.execute("SELECT ambito_id, nombre, tipo, alias, composicion_y_metodo "
                                           "FROM ambitos ORDER BY tipo DESC, ambito_id").fetchall()}
        fuentes = {fila[0]: dict(zip(["fuente_id", "nombre", "institucion", "url", "fecha_descarga"], fila))
                   for fila in con.execute("SELECT fuente_id, nombre, institucion, url, fecha_descarga "
                                           "FROM fuentes").fetchall()}
        cobertura = {(i, a): (desde, hasta) for i, a, desde, hasta in con.execute(
            "SELECT indicador_id, ambito_id, min(anio), max(anio) FROM observaciones GROUP BY ALL").fetchall()}
    finally:
        con.close()
    return {"indicadores": indicadores, "ambitos": ambitos, "fuentes": fuentes, "cobertura": cobertura}


def resumen_composicion(texto):
    """Composición de un agregado sin la lista completa de países (la del mundo tiene 217)."""
    if not texto:
        return ""
    inicio, fin = texto.find("economías: "), texto.find(". El método")
    if inicio != -1 and fin != -1:
        return texto[:inicio + len("economías")] + texto[fin:]
    return texto


# ----------------------------------------------------------------- formato de cifras

def numero(valor, decimales=None):
    """Formato español: punto de miles y coma decimal.
    Sin decimales indicados: el valor guardado (decimales_tabla), sin ceros sobrantes.
    Con decimales indicados (evidencias para el LLM): redondeado y con decimales fijos
    («1,0 %», no «1 %»), para que se vea la precisión."""
    fijo = decimales is not None
    if decimales is None:
        decimales = cargar_config()["consulta_numerica"]["decimales_tabla"]
    texto = f"{round(valor, decimales) + 0.0:,.{decimales}f}"   # + 0.0: sin «-0,0»
    if "." in texto and not fijo:
        texto = texto.rstrip("0").rstrip(".")
    texto = texto.replace(",", "_").replace(".", ",").replace("_", ".")
    return "0" if texto in ("-0", "") else texto


def decimales_evidencia(indicador):
    """Decimales con que el LLM recibe los valores de un indicador."""
    cfg = cargar_config()["consulta_numerica"]
    return cfg["decimales_por_indicador"].get(indicador["indicador_id"],
                                              cfg["decimales_evidencia"][indicador["tipo_medida"]])


def decimales_calculo():
    """Los resultados de los cálculos son siempre porcentajes o puntos porcentuales."""
    return cargar_config()["consulta_numerica"]["decimales_evidencia"]["tasa"]


# ----------------------------------------------------------------- resultados

@dataclass
class Calculo:
    """Resultado de un cálculo. La frase lleva {} donde va el resultado; el detalle es la
    operación con los valores exactos, que solo se muestra en la tabla de auditoría (con los
    valores redondeados, «2,7 − 1,8 = 0,8» parecería un error)."""
    frase: str
    resultado: float
    detalle: str = ""

    def texto(self, exacto=True):
        if exacto:
            return self.frase.format(numero(self.resultado)) + (f" ({self.detalle})" if self.detalle else "")
        return self.frase.format(numero(self.resultado, decimales_calculo()))


@dataclass
class ConsultaNumerica:
    indicador_id: str
    ambito_ids: list
    anio_inicio: int
    anio_fin: int
    operacion: str
    origen: str = "router"        # "router" o "misma magnitud, otra fuente"


@dataclass
class ResultadoNumerico:
    consulta: ConsultaNumerica
    indicador: dict = field(default_factory=dict)
    fuente: dict = field(default_factory=dict)
    filas: list = field(default_factory=list)       # {ambito_id, ambito, anio, valor}
    calculos: list = field(default_factory=list)    # Calculo
    avisos: list = field(default_factory=list)      # lo que falta o no se puede calcular
    sql: list = field(default_factory=list)         # consultas ejecutadas, con sus parámetros
    sin_datos: bool = False

    @property
    def source(self):
        """Identificador del bloque search_result: indicador·ámbitos·fuente."""
        return f"{self.consulta.indicador_id}·{'+'.join(self.consulta.ambito_ids)}·{self.fuente.get('fuente_id', '?')}"

    @property
    def titulo(self):
        ambitos = ", ".join(catalogo()["ambitos"].get(a, {}).get("nombre", a) for a in self.consulta.ambito_ids)
        periodo = (str(self.consulta.anio_inicio) if self.consulta.anio_inicio == self.consulta.anio_fin
                   else f"{self.consulta.anio_inicio}–{self.consulta.anio_fin}")
        return (f"{self.indicador.get('nombre', self.consulta.indicador_id)} — {ambitos}, periodo consultado "
                f"{periodo} ({self.fuente.get('institucion', '?')})")

    def tabla(self):
        """Filas con todo lo necesario para auditar cada cifra."""
        cat, ind = catalogo(), self.indicador
        return [{"ámbito": f["ambito"], "año": f["anio"], "valor": f["valor"], "unidad": ind["unidad_es"],
                 "unidad en la fuente": ind["unidad"], "año base": ind["anio_base"] or "", "precios": ind["precios"],
                 "composición y método": resumen_composicion(cat["ambitos"][f["ambito_id"]]["composicion_y_metodo"]),
                 "fuente": self.fuente["institucion"], "url": self.fuente["url"],
                 "fecha de descarga": str(self.fuente["fecha_descarga"])} for f in self.filas]

    def lineas(self):
        """Contenido del bloque search_result, una línea por unidad citable, con las cifras
        redondeadas y la unidad en español."""
        ind, cat = self.indicador, catalogo()
        cabecera = [f"Indicador: {ind['nombre']} ({ind['indicador_id']}). Unidad: {ind['unidad_es']}. "
                    f"Año base: {ind['anio_base'] or 'no aplica'}. Precios: {PRECIOS[ind['precios']]}. "
                    f"Tipo de medida: {MEDIDAS[ind['tipo_medida']]}.",
                    f"Definición: {ind['definicion']}",
                    f"Fuente: {self.fuente['institucion']} — {self.fuente['nombre']}. URL: {self.fuente['url']}. "
                    f"Fecha de descarga: {self.fuente['fecha_descarga']}."]
        for a in self.consulta.ambito_ids:
            ambito = cat["ambitos"][a]
            if ambito["tipo"] == "agregado":
                cabecera.append(f"Ámbito {ambito['nombre']} ({a}), agregado: "
                                f"{resumen_composicion(ambito['composicion_y_metodo'])}")
        dec = decimales_evidencia(ind)
        valores = [f"{f['ambito']}, {f['anio']}: {numero(f['valor'], dec)} {ind['unidad_es']}" for f in self.filas]
        return (cabecera + valores + [f"Cálculo: {c.texto(exacto=False)}" for c in self.calculos]
                + [f"Aviso: {a}" for a in self.avisos])


# ----------------------------------------------------------------- validación

def validar_consulta(datos):
    """Comprueba los ids y la operación contra el catálogo. Devuelve (ConsultaNumerica, error)."""
    cat = catalogo()
    indicador = datos.get("indicador_id", "")
    ambitos = list(dict.fromkeys(datos.get("ambito_ids") or []))
    if indicador not in cat["indicadores"]:
        return None, f"El indicador '{indicador}' no existe en la base de datos: sin datos."
    invalidos = [a for a in ambitos if a not in cat["ambitos"]]
    if invalidos or not ambitos:
        return None, f"Ámbito no disponible en la base de datos ({', '.join(invalidos) or 'ninguno'}): sin datos."
    if datos.get("operacion") not in OPERACIONES:
        return None, f"Operación desconocida '{datos.get('operacion')}'."
    inicio, fin = int(datos["anio_inicio"]), int(datos["anio_fin"])
    return ConsultaNumerica(indicador, ambitos, min(inicio, fin), max(inicio, fin), datos["operacion"]), ""


def ampliar_con_otras_fuentes(consultas):
    """Añade, para cada consulta, los demás indicadores de la misma magnitud (otra fuente u
    otra definición), con el mismo ámbito o, si esa fuente no lo tiene, uno equivalente.
    Devuelve (consultas ampliadas, suposiciones declaradas)."""
    cfg, cat = cargar_config()["consulta_numerica"], catalogo()
    grupos = list(cfg["magnitudes"].values())
    equivalentes = cfg["ambitos_equivalentes"]
    resultado, suposiciones, vistas = list(consultas), [], {_clave(c) for c in consultas}
    for c in consultas:
        hermanos = next((g for g in grupos if c.indicador_id in g), [])
        for otro in hermanos:
            if otro == c.indicador_id:
                continue
            ambitos = []
            for a in c.ambito_ids:
                candidatos = [a] + next((g for g in equivalentes if a in g and g != [a]), [])
                elegido = next((x for x in candidatos if (otro, x) in cat["cobertura"]), None)
                if elegido:
                    ambitos.append(elegido)
                    if elegido != a:
                        suposiciones.append(f"Para {otro} se usa el ámbito {elegido} "
                                            f"({cat['ambitos'][elegido]['nombre']}) en lugar de {a}: "
                                            "es la misma región en otra fuente, con composición o método distintos.")
            if not ambitos:
                continue
            operacion = c.operacion if (c.operacion != "comparar_ambitos" or len(ambitos) > 1) else "valores"
            nueva = ConsultaNumerica(otro, list(dict.fromkeys(ambitos)), c.anio_inicio, c.anio_fin,
                                     operacion, "misma magnitud, otra fuente")
            if _clave(nueva) not in vistas:
                vistas.add(_clave(nueva))
                resultado.append(nueva)
    return resultado, list(dict.fromkeys(suposiciones))


def _clave(c):
    return (c.indicador_id, tuple(c.ambito_ids), c.anio_inicio, c.anio_fin, c.operacion)


# ----------------------------------------------------------------- ejecución

def ejecutar(con, consulta):
    """Ejecuta una consulta validada y hace su cálculo. Devuelve ResultadoNumerico."""
    cat = catalogo()
    ind = cat["indicadores"][consulta.indicador_id]
    r = ResultadoNumerico(consulta, ind, cat["fuentes"][ind["fuente_id"]])
    anio_actual = date.today().year

    # variación y crecimiento acumulado solo necesitan los extremos, pero se leen todos los
    # años del periodo para poder componer tasas y declarar los huecos.
    series = {}
    for a in consulta.ambito_ids:
        parametros = [consulta.indicador_id, a, consulta.anio_inicio, consulta.anio_fin]
        filas = con.execute(SQL_OBSERVACIONES, parametros).fetchall()
        r.sql.append({"sql": " ".join(SQL_OBSERVACIONES.split()), "parametros": parametros})
        nombre = cat["ambitos"][a]["nombre"]
        series[a] = {anio: valor for anio, valor, *_ in filas}
        if consulta.operacion in ("variacion_entre_anios",):
            filas = [f for f in filas if f[0] in (consulta.anio_inicio, consulta.anio_fin)]
        r.filas += [{"ambito_id": a, "ambito": nombre, "anio": anio, "valor": valor} for anio, valor, *_ in filas]
        r.avisos += avisos_de_cobertura(con, consulta, a, nombre, set(series[a]), anio_actual, r)

    if not r.filas:
        r.sin_datos = True
        return r
    calcular(r, series)
    return r


def avisos_de_cobertura(con, consulta, ambito, nombre, anios, anio_actual, r):
    """Declara los años pedidos que faltan, sin interpolar."""
    parametros = [consulta.indicador_id, ambito]
    desde, hasta, total = con.execute(SQL_COBERTURA, parametros).fetchone()
    r.sql.append({"sql": " ".join(SQL_COBERTURA.split()), "parametros": parametros})
    if not total:
        return [f"No hay ningún dato de este indicador para {nombre}."]
    avisos = []
    if consulta.anio_fin > anio_actual:
        avisos.append(f"{consulta.anio_fin} es un año futuro: no hay datos observados y el sistema no hace "
                      f"predicciones. Último año disponible para {nombre}: {hasta}.")
    elif consulta.anio_fin > hasta:
        avisos.append(f"Sin datos para {nombre} después de {hasta} (último año disponible: {hasta}).")
    if consulta.anio_inicio < desde:
        avisos.append(f"Sin datos para {nombre} antes de {desde} (la serie empieza en {desde}).")
    huecos = [a for a in range(max(consulta.anio_inicio, desde), min(consulta.anio_fin, hasta) + 1)
              if a not in anios]
    if huecos and consulta.operacion != "variacion_entre_anios":
        avisos.append(f"Años sin dato para {nombre} dentro del periodo: {', '.join(map(str, huecos))}.")
    if consulta.operacion == "variacion_entre_anios":
        faltan = [a for a in (consulta.anio_inicio, consulta.anio_fin) if a not in anios and desde <= a <= hasta]
        if faltan:
            avisos.append(f"Sin dato para {nombre} en {', '.join(map(str, faltan))}.")
    return avisos


def sentido(cambio):
    """Verbo para un cambio, para no escribir «una variación de −3 %» ni dobles negaciones."""
    return "subió" if cambio > 0 else "bajó" if cambio < 0 else "no cambió:"


def calcular(r, series):
    """Añade a r.calculos (o a r.avisos, si no se puede calcular) el cálculo de la operación."""
    c, ind = r.consulta, r.indicador
    cfg = cargar_config()["consulta_numerica"]
    es_tasa = ind["tipo_medida"] == "tasa"
    nombres = {a: catalogo()["ambitos"][a]["nombre"] for a in c.ambito_ids}
    if ind["precios"] == "nominal" and c.operacion != "valores":
        r.avisos.append("Indicador a precios corrientes (nominal): su variación incluye el efecto de los "
                        "precios y del tipo de cambio, no es crecimiento real.")

    if c.operacion in ("variacion_entre_anios", "crecimiento_acumulado"):
        for a, serie in series.items():
            if c.operacion == "crecimiento_acumulado" and es_tasa:
                if c.indicador_id not in cfg["tasas_de_variacion"]:
                    r.avisos.append(f"No se calcula un crecimiento acumulado: {ind['nombre']} es una proporción, "
                                    "no una tasa de variación anual, y componerla no tiene sentido.")
                    return
                anios = list(range(c.anio_inicio + 1, c.anio_fin + 1)) or [c.anio_inicio]
                faltan = [x for x in anios if x not in serie]
                if faltan:
                    r.avisos.append(f"No se calcula el crecimiento acumulado de {nombres[a]}: faltan las tasas "
                                    f"de {', '.join(map(str, faltan))} y no se interpola.")
                    continue
                factor = math.prod(1 + serie[x] / 100 for x in anios)
                r.calculos.append(Calculo(
                    f"Entre {c.anio_inicio} y {c.anio_fin}, el crecimiento acumulado de {nombres[a]} fue del {{}} % "
                    f"(se componen las tasas anuales de {anios[0]} a {anios[-1]}, sin sumarlas)",
                    (factor - 1) * 100, "producto de (1 + tasa/100), menos 1"))
            else:
                if c.anio_inicio not in serie or c.anio_fin not in serie:
                    continue   # el aviso de años sin dato ya lo explica
                v0, v1 = serie[c.anio_inicio], serie[c.anio_fin]
                if es_tasa:
                    r.calculos.append(Calculo(
                        f"Entre {c.anio_inicio} y {c.anio_fin}, la tasa de {nombres[a]} {sentido(v1 - v0)} {{}} "
                        "puntos porcentuales", abs(v1 - v0), f"{numero(v1)} − {numero(v0)}"))
                elif v0 == 0 or (v0 < 0) != (v1 < 0):
                    r.avisos.append(f"{nombres[a]}: no se calcula la variación porcentual (valor inicial nulo o "
                                    "cambio de signo).")
                else:
                    cambio = (v1 / v0 - 1) * 100
                    r.calculos.append(Calculo(
                        f"Entre {c.anio_inicio} y {c.anio_fin}, el valor de {nombres[a]} {sentido(cambio)} un {{}} %",
                        abs(cambio), f"{numero(v1)} / {numero(v0)} − 1"))

    elif c.operacion == "comparar_ambitos" and len(series) > 1:
        comunes = sorted(set.intersection(*(set(s) for s in series.values())))
        if not comunes:
            r.avisos.append("No hay ningún año con dato en todos los ámbitos: no se pueden comparar.")
            return
        base, *otros = c.ambito_ids
        for anio in dict.fromkeys([comunes[0], comunes[-1]]):
            for a in otros:
                vb, v = series[base][anio], series[a][anio]
                if es_tasa:
                    comparacion = "más que" if vb >= v else "menos que"
                    r.calculos.append(Calculo(
                        f"En {anio}, {nombres[base]} tuvo {{}} puntos porcentuales {comparacion} {nombres[a]}",
                        abs(vb - v), f"{numero(vb)} − {numero(v)}"))
                elif v != 0:
                    r.calculos.append(Calculo(f"En {anio}, {nombres[base]} equivalía al {{}} % de {nombres[a]}",
                                              vb / v * 100, f"{numero(vb)} / {numero(v)}"))
        if not es_tasa and len(comunes) > 1:
            for a in c.ambito_ids:
                v0, v1 = series[a][comunes[0]], series[a][comunes[-1]]
                if v0 > 0 and v1 > 0:
                    cambio = (v1 / v0 - 1) * 100
                    r.calculos.append(Calculo(
                        f"Entre {comunes[0]} y {comunes[-1]}, el valor de {nombres[a]} {sentido(cambio)} un {{}} %",
                        abs(cambio), f"{numero(v1)} / {numero(v0)} − 1"))


def ejecutar_todas(con, datos_router):
    """Valida las consultas del router, añade las otras fuentes de la misma magnitud y las
    ejecuta. Devuelve (resultados, avisos de consultas inválidas, suposiciones añadidas)."""
    validas, errores = [], []
    for datos in datos_router:
        consulta, error = validar_consulta(datos)
        if consulta:
            validas.append(consulta)
        else:
            errores.append(error)
    ampliadas, suposiciones = ampliar_con_otras_fuentes(validas)
    resultados = [ejecutar(con, c) for c in ampliadas]
    sustitutas, sustituciones = sustituir_sin_datos(validas, resultados)
    resultados += [ejecutar(con, c) for c in sustitutas]
    return resultados, errores, suposiciones + sustituciones


def sustituir_sin_datos(consultas, resultados):
    """Si un ámbito pedido no tiene ningún dato en el periodo pedido, ni del indicador elegido ni
    de las otras fuentes de su misma magnitud (p. ej., no hay PIB en dólares del Banco Mundial
    para Kazajistán, ni PIB real de EE. UU. de FRED antes de 1947), prueba
    en orden los indicadores relacionados de consulta_numerica.sustitutos y usa el primero que
    tenga datos de ese ámbito. Es otra magnitud, no el mismo dato: se declara en los supuestos.
    Si el periodo pedido es posterior a la serie, se usa su último año disponible.
    Devuelve (consultas nuevas, suposiciones)."""
    cfg, cat = cargar_config()["consulta_numerica"], catalogo()
    grupos = list(cfg["magnitudes"].values())
    nuevas, suposiciones = [], []
    for c in consultas:
        magnitud = next((g for g in grupos if c.indicador_id in g), [c.indicador_id])
        con_datos = {f["ambito_id"] for r in resultados if r.consulta.indicador_id in magnitud for f in r.filas}
        for a in c.ambito_ids:
            if a in con_datos:
                continue
            for otro in cfg["sustitutos"].get(c.indicador_id, []):
                cobertura = cat["cobertura"].get((otro, a))
                if not cobertura or c.anio_fin < cobertura[0]:
                    continue
                desde, hasta = max(c.anio_inicio, cobertura[0]), min(c.anio_fin, cobertura[1])
                if desde > hasta:                    # lo pedido es posterior a la serie
                    desde = hasta = cobertura[1]
                operacion = "valores"
                if desde < hasta and c.operacion in ("variacion_entre_anios", "crecimiento_acumulado"):
                    operacion = ("crecimiento_acumulado" if otro in cfg["tasas_de_variacion"]
                                 else "variacion_entre_anios")
                nuevas.append(ConsultaNumerica(otro, [a], desde, hasta, operacion,
                                               "sustituto: sin datos del indicador pedido"))
                periodo = str(desde) if desde == hasta else f"{desde}–{hasta}"
                cambio = "" if (desde, hasta) == (c.anio_inicio, c.anio_fin) else \
                    f" (periodo {periodo}, el disponible más cercano al pedido)"
                ind = cat["indicadores"]
                pedido = str(c.anio_inicio) if c.anio_inicio == c.anio_fin else f"{c.anio_inicio}–{c.anio_fin}"
                hueco = ("" if not any(cat["cobertura"].get((i, a)) for i in magnitud)
                         else f" en el periodo pedido ({pedido})")
                suposiciones.append(
                    f"No hay datos de «{ind[c.indicador_id]['nombre']}» para {cat['ambitos'][a]['nombre']}{hueco} en "
                    f"ninguna fuente; en su lugar se usa «{ind[otro]['nombre']}» "
                    f"({cat['fuentes'][ind[otro]['fuente_id']]['institucion']}){cambio}, que mide otra magnitud.")
                break
    return nuevas, suposiciones
