"""Esquema de la base DuckDB de series económicas (db/economica.duckdb).

Cuatro tablas:
- fuentes: de dónde sale cada archivo de datos (URL y fecha de descarga).
- indicadores: qué se mide, en qué unidad (la de la fuente y su traducción) y con qué año base. tipo_medida (nivel/tasa)
  y precios (real/nominal/no_aplica) son obligatorios para no mezclar magnitudes.
- ambitos: países y agregados. Un agregado debe documentar su composición y método.
- observaciones: un valor por indicador, ámbito, fuente y año, con su procedencia
  (archivo y fila de origen).

La clave única de observaciones incluye fuente_id: si la misma magnitud viene de dos
fuentes se guardan las dos, y la aplicación debe mostrar ambas en vez de elegir una.
"""

ESQUEMA = """
CREATE TABLE fuentes (
    fuente_id       VARCHAR PRIMARY KEY,
    nombre          VARCHAR NOT NULL,
    institucion     VARCHAR NOT NULL,
    url             VARCHAR NOT NULL,
    fecha_descarga  DATE    NOT NULL,
    licencia        VARCHAR
);

CREATE TABLE indicadores (
    indicador_id  VARCHAR PRIMARY KEY,
    nombre        VARCHAR NOT NULL,
    definicion    VARCHAR NOT NULL,
    unidad        VARCHAR NOT NULL,   -- tal como la publica la fuente
    unidad_es     VARCHAR NOT NULL,   -- en español (config.yaml: series.unidades_es)
    anio_base     VARCHAR,          -- texto: puede ser un periodo, p. ej. '1982-1984'
    tipo_medida   VARCHAR NOT NULL CHECK (tipo_medida IN ('nivel', 'tasa')),
    precios       VARCHAR NOT NULL CHECK (precios IN ('real', 'nominal', 'no_aplica')),
    frecuencia    VARCHAR NOT NULL,
    fuente_id     VARCHAR NOT NULL REFERENCES fuentes (fuente_id)
);

CREATE TABLE ambitos (
    ambito_id             VARCHAR PRIMARY KEY,
    nombre                VARCHAR NOT NULL,
    tipo                  VARCHAR NOT NULL CHECK (tipo IN ('pais', 'agregado')),
    alias                 VARCHAR[],
    composicion_y_metodo  VARCHAR,
    -- Un agregado sin composición documentada no se puede interpretar.
    CHECK (tipo = 'pais' OR composicion_y_metodo IS NOT NULL)
);

CREATE TABLE observaciones (
    indicador_id    VARCHAR NOT NULL REFERENCES indicadores (indicador_id),
    ambito_id       VARCHAR NOT NULL REFERENCES ambitos (ambito_id),
    fuente_id       VARCHAR NOT NULL REFERENCES fuentes (fuente_id),
    anio            INTEGER NOT NULL,
    valor           DOUBLE  NOT NULL CHECK (isfinite(valor)),
    archivo_origen  VARCHAR NOT NULL,
    fila_origen     VARCHAR NOT NULL,
    UNIQUE (indicador_id, ambito_id, fuente_id, anio)
);
"""


def crear_esquema(conexion):
    """Crea las cuatro tablas en una base DuckDB vacía."""
    conexion.execute(ESQUEMA)
