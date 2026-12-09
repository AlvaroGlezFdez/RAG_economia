# La memoria económica: RAG híbrido sobre historia económica (1900–actualidad)

Trabajo individual · Aprendizaje Automático · UAX · Curso 2026–2027

---

## 1. Problema y alcance

### Problema

Un instituto de investigación económica quiere que sus investigadores y estudiantes accedan, mediante un asistente conversacional, a más de un siglo de conocimiento económico que hoy está fragmentado: los documentos históricos explican las decisiones de política económica y sus consecuencias, mientras que las bases estadísticas miden la evolución de los indicadores. Una misma pregunta puede necesitar ambos tipos de información.

En una demostración previa, un asistente genérico dio respuestas convincentes pero no verificables y mezcló magnitudes nominales y reales. Por tanto, el objetivo no es un chatbot que redacte bien, sino un sistema que **muestre las evidencias que respaldan cada afirmación** y que **reconozca cuándo los datos no permiten responder**.

### Usuarios

- Estudiantes que preguntan por hechos e instituciones (p. ej., qué fue Bretton Woods).
- Investigadores que necesitan cifras y comparaciones entre países o periodos (p. ej., la evolución del desempleo en dos crisis).

### Alcance temporal y temático

Desde 1900 hasta la actualidad. Hitos que deben estar cubiertos (anexo 2 del enunciado):

- Patrón oro, Primera Guerra Mundial y economía de entreguerras.
- Gran Depresión, Bretton Woods y reconstrucción de posguerra.
- Crisis del petróleo, estanflación y crisis de deuda latinoamericana.
- Globalización, integración europea y creación del euro.
- Crisis financiera de 2008, crisis de deuda europea y consecuencias económicas de la pandemia de COVID-19.

### Indicadores y escala geográfica

PIB nominal, PIB real, crecimiento del PIB, PIB por habitante, inflación, desempleo, deuda pública y comercio exterior, referidos a países, continentes, regiones, áreas económicas o al conjunto del mundo, y comparaciones entre territorios o periodos. En los resultados agregados hay que identificar los territorios incluidos y el método de agregación.

### Tipos de pregunta

| Tipo | Ejemplo | Mecanismo previsto |
|---|---|---|
| Cualitativa | ¿Qué factores contribuyeron a la Gran Depresión? | Recuperación semántica de textos (ChromaDB) + LLM |
| Cuantitativa | ¿Cómo evolucionó el desempleo en España entre 2008 y 2015? | Consulta SQL reproducible sobre las series (DuckDB) |
| Mixta | ¿Qué diferencias existen entre las crisis de 1929 y 2008? | Ambas rutas; los cálculos se hacen con código, no con el LLM |
| Abstención | ¿Cuál será el PIB de España en 2030? | Detectar la falta de evidencia y responder con la frase fijada |
| Parcial | Compara el desempleo de España en 1933 y en 2013 | Responder lo que esté respaldado y declarar lo que falte |

### Requisitos del enunciado que condicionan el diseño

1. **Abstención (requisito prioritario).** Si la evidencia es insuficiente, la aplicación responde exactamente: «No dispongo de evidencia suficiente para responder». Si solo puede justificar una parte, la distingue de lo que desconoce. Toda afirmación debe poder verificarse en las fuentes citadas.
2. **Un único LLM** en todo el flujo, local o por API. Si es por API, solo interpreta la pregunta y redacta la respuesta a partir de las evidencias que le pasa la aplicación.
3. **Sin recuperación externa al responder.** Quedan excluidas las llamadas a APIs para recuperar información, la búsqueda web y las herramientas de navegación del LLM. Toda descarga es ingesta previa.
4. **Cifras reproducibles.** Las consultas cuantitativas se resuelven con código o consultas reproducibles, identificando indicador, país, periodo, unidades y, cuando proceda, año base. No se admiten cifras generadas sin respaldo en los datos.
5. **Formatos obligatorios (anexo 1).** PDF (informes, artículos, documentos históricos), TXT (discursos, transcripciones, documentos de política económica), descargas de fuentes como Banco Mundial, FRED o Eurostat (conservando URL de origen y fecha de descarga), CSV y Excel (series históricas) y bases de datos (persistencia relacional o vectorial con metadatos).
6. **Heterogeneidad de las fuentes.** Las fuentes pueden usar definiciones, unidades, años base y metodologías distintas; el sistema no debe compararlas como si fueran equivalentes ni elegir en silencio una cifra cuando dos fuentes discrepan.

### Entregables y evaluación

- Aplicación conversacional que se ejecuta en directo y responde cinco preguntas desconocidas de antemano (se observan la recuperación de evidencias, la latencia y la capacidad de abstenerse).
- Repositorio de GitHub con el código, las instrucciones de ejecución y la configuración del LLM.
- Esta documentación técnica: diagrama de arquitectura, justificación de decisiones, inventario de fuentes, procesos de ingesta, recuperación y generación, pruebas y limitaciones.
- Plantilla Excel con las cinco respuestas de la demostración y sus referencias (o la indicación de evidencia insuficiente).

Se evalúan la exactitud, la fidelidad a las fuentes, la relevancia y la completitud de las respuestas que puedan sustentarse.

### Fuera de alcance

- Predicciones o proyecciones (no hay evidencia sobre el futuro).
- Preguntas ajenas a la historia económica o anteriores a 1900.
- Cualquier dato que no se haya incorporado previamente al sistema.

## 2. Arquitectura (diagrama y descripción)

_Pendiente: diagrama del flujo completo (ingesta → DuckDB / ChromaDB → enrutado → recuperación → LLM → respuesta con referencias) y descripción de cada componente._

## 3. Inventario de fuentes

El inventario completo, con una fila por archivo descargado (datos y metadatos), está en `datos/fuentes.csv`. Cada fila guarda la URL exacta de la descarga y la fecha. Esta sección resume las fuentes de **series**; los documentos de texto se añadirán más adelante.

### 3.1 Series económicas

| Fuente | Qué se usa | URL de descarga | Fecha | Periodo cargado | Licencia |
|---|---|---|---|---|---|
| Banco Mundial, World Development Indicators (API v2) | 6 indicadores × 13 países y 6 agregados | `https://api.worldbank.org/v2/country/<ámbitos>/indicator/<código>?format=json&per_page=20000&date=1960:2026` | 2026-12-09 | 1960–2025 | CC BY 4.0 (campo `License_Type` de los metadatos) |
| Maddison Project Database 2023 (Bolt y van Zanden, Universidad de Groningen) | PIB por habitante y población de los 13 países y del mundo | `https://dataverse.nl/api/access/datafile/421302` (`mpd2023_web.xlsx`) | 2026-12-09 | 1900–2022 | CC BY 4.0 |
| FRED, Federal Reserve Bank of St. Louis | UNRATE, CPIAUCNS y GDPC1 (EE. UU.) | `https://fred.stlouisfed.org/graph/fredgraph.csv?id=<serie>` | 2026-12-09 | 1913–2025 según la serie | Términos de uso de FRED ("This data may be copyrighted") |

**Indicadores del Banco Mundial.** NY.GDP.MKTP.KD.ZG (crecimiento del PIB real, % anual), NY.GDP.PCAP.KD (PIB por habitante, US$ constantes de 2015), NY.GDP.MKTP.CD (PIB, US$ corrientes), FP.CPI.TOTL.ZG (inflación, IPC, % anual), SL.UEM.TOTL.ZS (desempleo, % de la población activa, estimación modelada de la OIT) y GC.DOD.TOTL.GD.ZS (deuda del gobierno central, % del PIB).

**Ámbitos.** Países: ESP, GRC, PRT, ITA, DEU, FRA, USA, GBR, JPN, CHN, ARG, MEX y BRA. Agregados del Banco Mundial: EMU (zona euro), EUU (Unión Europea), ECS (Europa y Asia central), EAS (Asia oriental y Pacífico), SAS (Asia meridional) y WLD (mundo). Maddison añade su propio agregado mundial (`MPD_WLD`).

**Por qué estas fuentes.** El Banco Mundial cubre todos los indicadores del anexo 2 con una única metodología y documenta, en su API, la definición, la unidad, el método de agregación y la composición de cada agregado. Maddison es la referencia académica para el PIB por habitante histórico y es la única de las tres que llega a 1900 para casi todos los países. FRED aporta series largas de EE. UU. (el IPC empieza en 1913) para el periodo de entreguerras y la Gran Depresión.

### 3.2 Limitaciones conocidas de las series

- **Banco Mundial.**
  - Empieza en 1960 y el crecimiento del PIB, en 1961, porque necesita el año anterior.
  - El desempleo son estimaciones modeladas de la OIT y empieza en 1991 en todos los ámbitos: no hay desempleo de España anterior a 1991.
  - La deuda del gobierno central es muy incompleta. No hay ningún dato de Grecia, Francia, Japón, Argentina, China, la zona euro, la UE, ECS, EAS ni el mundo; España tiene 18 años vacíos entre 1970 y 2024; Alemania, Italia y Portugal solo tienen uno o dos años. Además, es deuda del gobierno central, no deuda pública de las administraciones públicas.
  - La inflación empieza tarde en varios ámbitos: Argentina en 2018, Brasil y el mundo en 1981, China y EAS en 1987, ECS en 1992.
  - Método de agregación de los agregados: la inflación usa la **mediana**, el PIB en US$ corrientes una suma con relleno de huecos ("gap-filled total") y el resto una media ponderada.
  - La composición de los agregados es la vigente en la fecha de descarga.
- **Maddison.**
  - La última versión es la de 2023 y termina en 2022.
  - Las cifras están en dólares internacionales de 2011, que no son comparables directamente con los US$ constantes de 2015 del Banco Mundial.
  - El agregado mundial solo tiene dato en 1900, 1920, 1940, cada diez años entre 1950 y 2010, y anual desde 2015.
  - China tiene 37 años vacíos entre 1900 y 1950.
  - Los datos anteriores a 1950 son estimaciones históricas de distintos autores (hoja Sources).
  - Política de citas (hoja Notes): si se muestran en un gráfico o se usan para menos de 12 países, hay que citar los trabajos originales.
- **FRED.**
  - Solo cubre EE. UU.
  - Las series mensuales y trimestrales se cargan como media anual calculada por nosotros, y solo de los años completos. En los CSV descargados, el dato de octubre de 2025 está vacío tanto en UNRATE como en CPIAUCNS, por lo que 2025 no se carga para el desempleo ni para el IPC.

### 3.3 Documentos de texto

**Wikipedia en español (fuente secundaria, CC BY-SA 4.0).** Son 25 artículos, de dos a tres por hito del anexo 2, descargados el 2026-12-09 con `src/ingesta/descargar_wikipedia.py`. Suman unas 122.000 palabras tras la limpieza.

- **Títulos:** los títulos exactos se comprobaron con la API, resolviendo las redirecciones; por ejemplo, «Crisis de la deuda soberana europea» redirige a «Crisis del euro». La lista está en `config.yaml` y cada artículo se etiqueta con el hito para el que se eligió.
- **Trazabilidad:** cada artículo se registra en `datos/fuentes.csv` con el **enlace permanente a la revisión descargada** (`oldid`), de modo que el texto citado se puede consultar exactamente como estaba.
- **Bruto y texto limpio:** la respuesta de la API se guarda sin tocar en `datos/documentos/brutos/wikipedia/` y el texto limpio en `datos/documentos/txt/wikipedia/`. La limpieza elimina las secciones sin contenido útil (Referencias, Notas, Bibliografía y sus variantes, Enlaces externos, Véase también, Para leer más...) y las secciones vacías, y se puede repetir sin volver a descargar (`--sin-descarga`).
- **Limitaciones:** Wikipedia es una fuente secundaria y su calidad es desigual. Algunos artículos son breves: «Crisis del petróleo de 1979» tiene 325 palabras y «Recesión por la pandemia de COVID-19», 647. Por eso se complementa con fuentes primarias e institucionales (pendientes de aprobación).

## 4. Modelo de datos e ingesta

### 4.1 Modelo de datos (DuckDB)

```mermaid
erDiagram
    FUENTES ||--o{ INDICADORES : define
    FUENTES ||--o{ OBSERVACIONES : documenta
    INDICADORES ||--o{ OBSERVACIONES : mide
    AMBITOS ||--o{ OBSERVACIONES : localiza
    FUENTES {
        varchar fuente_id PK
        varchar nombre
        varchar institucion
        varchar url
        date fecha_descarga
        varchar licencia
    }
    INDICADORES {
        varchar indicador_id PK
        varchar nombre
        varchar definicion
        varchar unidad
        varchar anio_base
        varchar tipo_medida "nivel | tasa"
        varchar precios "real | nominal | no_aplica"
        varchar frecuencia
        varchar fuente_id FK
    }
    AMBITOS {
        varchar ambito_id PK
        varchar nombre
        varchar tipo "pais | agregado"
        varchar_list alias
        varchar composicion_y_metodo
    }
    OBSERVACIONES {
        varchar indicador_id FK
        varchar ambito_id FK
        varchar fuente_id FK
        integer anio
        double valor
        varchar archivo_origen
        varchar fila_origen
    }
```

El esquema está en `src/ingesta/esquema.py`. Restricciones principales:

- **Clave única de `observaciones`:** `(indicador_id, ambito_id, fuente_id, anio)`. Incluye la fuente, de modo que si la misma magnitud llega de dos fuentes se guardan las dos.
- **`valor`:** `DOUBLE NOT NULL CHECK (isfinite(valor))`. Un valor ausente no se carga, nunca se convierte en cero.
- **`tipo_medida` y `precios`:** son `NOT NULL` y solo admiten los valores permitidos (restricción `CHECK`). Así cada cifra lleva siempre si es un nivel o una tasa, y si está en términos reales, nominales o no aplica.
- **`anio_base`:** es texto porque algunas bases son periodos (el IPC de EE. UU. tiene base 1982-1984=100).
- **`composicion_y_metodo`:** un agregado no puede guardarse sin ella (restricción `CHECK`).
- **Procedencia:** cada observación apunta a su archivo bruto y a su posición en él (registro del JSON, hoja y fila del Excel, o líneas del CSV que forman una media).

Identificadores: para el Banco Mundial se usa el código original (NY.GDP.PCAP.KD), para Maddison `MPD_GDPPC` y `MPD_POP`, y para FRED `<serie>.MEDIA_ANUAL`, porque lo que se guarda no es la serie original sino su media anual.

Contenido a 2026-12-09: 10 fuentes de datos, 11 indicadores, 20 ámbitos y 9.108 observaciones.

### 4.2 Proceso de ingesta

```mermaid
flowchart LR
    A[API Banco Mundial] -->|descargar_banco_mundial.py| B[(datos/series/brutos)]
    C[Excel Maddison] -->|descargar_maddison.py| B
    D[CSV/XLSX FRED] -->|descargar_fred.py| B
    A & C & D -.->|URL y fecha| F[datos/fuentes.csv]
    B -->|cargar_series.py| G[(db/economica.duckdb)]
    F -->|cargar_series.py| G
    G -->|read_only=True| H[Aplicación]
```

1. **Descarga** (`src/ingesta/descargar_*.py`). Cada respuesta se guarda en `datos/series/brutos/` **tal cual**, sin modificarla, y se registra en `datos/fuentes.csv` con su URL y fecha. Junto a los datos se descargan los metadatos: del Banco Mundial, la definición en español, los metadatos WDI (unidad, periodicidad, método de agregación, licencia) y la lista de miembros de cada agregado; de FRED, el XLSX cuya hoja README da el título, la unidad, la frecuencia y el ajuste estacional; de Maddison, el propio Excel, cuya hoja Notes describe la unidad. Si el servidor corta la conexión, la descarga se reintenta.
2. **Normalización y carga** (`src/ingesta/cargar_series.py`). Lee solo archivos locales y reconstruye la base desde cero cada vez, para que sea reproducible a partir de los brutos:
   - Nombres, definiciones y unidades se copian de los metadatos de cada fuente, en el idioma en que se publican; no se escriben ni se traducen a mano.
   - El año base se extrae del texto de la unidad (por ejemplo, `constant 2015 US$` da 2015 y `Index 1982-1984=100` da 1982-1984).
   - `tipo_medida` y `precios` no los da ninguna fuente: son una clasificación nuestra, declarada en `config.yaml`.
   - Los valores ausentes se descartan. En FRED se calcula la media anual solo de los años con todas sus observaciones (12 mensuales o 4 trimestrales).
   - Los países de Maddison usan el mismo código ISO3 que los del Banco Mundial y añaden su nombre como alias; el mundo de Maddison es un ámbito distinto (`MPD_WLD`), porque su composición y su método no son los del `WLD` del Banco Mundial.
3. **Comprobaciones.** Al terminar la carga se verifica que no hay duplicados en la clave única, que todos los valores son finitos, que cada indicador tiene unidad, `tipo_medida` y `precios`, y que todas las claves foráneas existen. Si alguna comprobación falla, el script termina con error. Después imprime las observaciones por fuente e indicador, el rango de años y los huecos.

Para reproducir la base:

```powershell
python -m src.ingesta.descargar_banco_mundial
python -m src.ingesta.descargar_maddison
python -m src.ingesta.descargar_fred
python -m src.ingesta.cargar_series
```

## 5. Indexación (troceado y embeddings)

_Pendiente: extracción de texto, estrategia de troceado, metadatos de procedencia y modelo de embeddings elegido, con su justificación._

## 6. Recuperación y abstención

_Pendiente: búsqueda semántica en ChromaDB, valor de top_k, umbral de abstención y cómo se calibraron._

## 7. Generación (LLM y prompt)

_Pendiente: LLM elegido y su configuración, prompt del sistema, formato de las citas y qué se envía exactamente al modelo._

## 8. Enrutado de preguntas y cálculos

_Pendiente: cómo se clasifica la pregunta (cualitativa, cuantitativa, mixta) y cómo se hacen los cálculos reproducibles en SQL/Python._

## 9. Interfaz

_Pendiente: descripción de la interfaz conversacional y de cómo muestra las evidencias y referencias._

## 10. Evaluación y resultados

_Pendiente: métricas, resultados sobre `pruebas/preguntas_validacion.csv` y análisis de errores._

## 11. Limitaciones y mejoras

_Pendiente: limitaciones conocidas del corpus, de los datos y del sistema, y propuestas de mejora._

## 12. Registro de decisiones

| Fecha | Decisión | Alternativas | Justificación |
|---|---|---|---|
| 2026-12-09 | Almacenamiento híbrido: **DuckDB** para las cifras (series económicas) y **ChromaDB** para los textos (fragmentos con embeddings y metadatos de procedencia). La aplicación abre DuckDB siempre con `read_only=True`. | **Cifras:** SQLite; leer CSV/Excel con pandas en cada consulta (como el `rag.py` de ejemplo). **Textos:** FAISS. | **DuckDB frente a SQLite.** Ambas son bases embebidas en un único fichero, sin servidor, y ambas permiten abrirse en solo lectura. La diferencia es el tipo de carga: SQLite está orientada a transacciones (muchas escrituras pequeñas, fila a fila), mientras que DuckDB es un motor analítico de almacenamiento columnar pensado para leer y agregar columnas enteras. Las consultas cuantitativas de este proyecto son de ese segundo tipo: recorrer series temporales (desempleo 2008–2015), agregar (medias, máximos) y comparar países o periodos (tasas de variación con funciones de ventana como `LAG`). Además, DuckDB carga directamente CSV, Excel y DataFrames de pandas, y aplica tipos estrictos: un valor mal formateado (p. ej. `"3,1"` en una columna numérica) produce un error en la ingesta, mientras que SQLite, por su tipado dinámico, lo guardaría como texto sin avisar. Con el volumen de datos de este trabajo el rendimiento no es el argumento decisivo; lo son las funciones analíticas y la calidad del dato. **Reproducibilidad.** El enunciado exige que las cifras salgan de código o consultas reproducibles. Con DuckDB cada respuesta numérica procede de una consulta SQL concreta sobre un fichero regenerable con los scripts de ingesta: la misma consulta devuelve siempre el mismo resultado, puede mostrarse junto a la respuesta y el cálculo nunca pasa por el LLM. Abrirla en `read_only=True` garantiza que la aplicación no puede modificar los datos. **ChromaDB frente a FAISS.** FAISS solo guarda vectores en memoria; habría que persistir por separado los textos y su procedencia. ChromaDB guarda en disco vectores, textos y metadatos (fuente, página, URL) juntos, lo que simplifica citar cada evidencia. |
| 2026-12-09 | **Separar bruto y normalizado.** Los archivos descargados se guardan sin tocar en `datos/series/brutos/` y la base DuckDB se reconstruye siempre desde ellos con `cargar_series.py`. | Normalizar al descargar y guardar solo el resultado; insertar directamente en la base desde la API. | Si la normalización tiene un error, se corrige y se vuelve a cargar sin descargar de nuevo; los datos de origen no cambian. Cualquier cifra de la base se puede contrastar con el archivo original, porque cada observación guarda `archivo_origen` y `fila_origen`. Además, la carga no depende de que las APIs estén disponibles ni de que hayan revisado sus datos entre dos ejecuciones, y en el momento de responder no se llama a ninguna API. |
| 2026-12-09 | **`tipo_medida` (nivel/tasa) y `precios` (real/nominal/no_aplica) como atributos obligatorios** de cada indicador, con `NOT NULL` y `CHECK` en el esquema. | Deducirlos del nombre del indicador cuando hagan falta; no guardarlos. | El enunciado cuenta que el asistente previo mezcló magnitudes nominales y reales. Con estos atributos, el código puede impedir operaciones sin sentido (sumar tasas, comparar un PIB nominal con uno real) y la respuesta puede declararlos junto a la cifra. No los da ninguna fuente, así que se declaran en `config.yaml`, donde son visibles y revisables, y la base rechaza un indicador sin ellos. |
| 2026-12-09 | **Conservar varias fuentes de la misma magnitud sin elegir una en silencio.** `fuente_id` forma parte de la clave única de `observaciones`, y el mundo de Maddison es un ámbito distinto del mundo del Banco Mundial. | Quedarse con una fuente "preferida"; promediar las fuentes. | Dos fuentes pueden dar cifras distintas por razones legítimas (año base, PPA o tipo de cambio, revisiones, composición del agregado). Por ejemplo, el PIB por habitante de España en 2000 es de 24.107 US$ constantes de 2015 según el Banco Mundial y de 26.995 dólares internacionales de 2011 según Maddison. Elegir una sin avisar ocultaría esa diferencia; promediarlas mezclaría unidades. Se guardan ambas, cada una con su unidad y su año base, y la aplicación deberá mostrarlas por separado. |
| 2026-12-09 | **Medias anuales de FRED solo con años completos.** | Promediar los meses disponibles. | Una media de 11 meses no es la media anual y se presentaría como si lo fuera. Por eso quedan fuera el año en curso y 2025 en UNRATE y CPIAUCNS, que no tienen dato de octubre. |
