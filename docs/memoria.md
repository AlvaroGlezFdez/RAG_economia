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

El inventario completo, con una fila por archivo descargado (datos, metadatos y documentos), está en `datos/fuentes.csv`. Cada fila guarda la URL exacta de la descarga, la fecha, la licencia y la columna `en_repo` (`si`/`no`), que indica si el archivo se sube a git (ver la sección 12), y la columna `idioma` (`es`/`en`), que en los documentos decide el idioma del divisor de frases (sección 5). Las secciones 3.1 y 3.2 resumen las fuentes de **series**; la 3.3, los **documentos de texto**.

### 3.1 Series económicas

| Fuente | Qué se usa | URL de descarga | Fecha | Periodo cargado | Licencia |
|---|---|---|---|---|---|
| Banco Mundial, World Development Indicators (API v2) | 6 indicadores × 13 países y 6 agregados | `https://api.worldbank.org/v2/country/<ámbitos>/indicator/<código>?format=json&per_page=20000&date=1960:2026` | 2026-12-09 | 1960–2025 | CC BY 4.0 (campo `License_Type` de los metadatos) |
| Maddison Project Database 2023 (Bolt y van Zanden, Universidad de Groningen) | PIB por habitante y población de los 13 países y del mundo | `https://dataverse.nl/api/access/datafile/421302` (`mpd2023_web.xlsx`) | 2026-12-09 | 1900–2022 | CC BY 4.0 |
| FRED, Federal Reserve Bank of St. Louis | UNRATE, CPIAUCNS y GDPC1 (EE. UU.) | `https://fred.stlouisfed.org/graph/fredgraph.csv?id=<serie>` | 2026-12-09 | 1913–2025 según la serie | Términos de uso de FRED ("This data may be copyrighted") |
| Eurostat (API de difusión, JSON-stat 2.0) | Deuda bruta de las AA. PP. (`gov_10dd_edpt1`) e IPCA (`prc_hicp_ainr` y `prc_hicp_minr`) | `https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/<conjunto>?format=JSON&lang=EN&<filtros>` | 2026-12-09 | Deuda 1995–2025; IPCA 1997–2025 | CC BY 4.0 (política de reutilización de Eurostat) |

**Indicadores del Banco Mundial.** NY.GDP.MKTP.KD.ZG (crecimiento del PIB real, % anual), NY.GDP.PCAP.KD (PIB por habitante, US$ constantes de 2015), NY.GDP.MKTP.CD (PIB, US$ corrientes), FP.CPI.TOTL.ZG (inflación, IPC, % anual), SL.UEM.TOTL.ZS (desempleo, % de la población activa, estimación modelada de la OIT) y GC.DOD.TOTL.GD.ZS (deuda del gobierno central, % del PIB).

**Ámbitos.** Países: ESP, GRC, PRT, ITA, DEU, FRA, USA, GBR, JPN, CHN, ARG, MEX y BRA. Agregados del Banco Mundial: EMU (zona euro), EUU (Unión Europea), ECS (Europa y Asia central), EAS (Asia oriental y Pacífico), SAS (Asia meridional) y WLD (mundo). Maddison añade su propio agregado mundial (`MPD_WLD`).

**Por qué estas fuentes.** El Banco Mundial cubre todos los indicadores del anexo 2 con una única metodología y documenta, en su API, la definición, la unidad, el método de agregación y la composición de cada agregado. Maddison es la referencia académica para el PIB por habitante histórico y es la única de las tres que llega a 1900 para casi todos los países. FRED aporta series largas de EE. UU. (el IPC empieza en 1913) para el periodo de entreguerras y la Gran Depresión.

**Por qué se añade Eurostat.** El indicador de deuda del Banco Mundial (GC.DOD.TOTL.GD.ZS) es la deuda del **gobierno central**, no la de todas las administraciones públicas, y tiene muchos huecos: ningún dato de Grecia, Francia, la zona euro ni la UE, y 18 años vacíos en España (sección 3.2). Con él no se puede responder a preguntas sobre la crisis de deuda europea (H8). Eurostat publica la deuda de las administraciones públicas según la definición de Maastricht, que es la que se usa en el procedimiento de déficit excesivo y la que cita la prensa cuando habla de «deuda pública», para todos los países de la UE desde 1995. Ambos indicadores se conservan, con nombres y definiciones distintos: no miden lo mismo.

**Conjuntos y filtros de Eurostat.**

- `gov_10dd_edpt1`, deuda bruta consolidada de las administraciones públicas (`sector=S13`, `na_item=GD`) en % del PIB (`unit=PC_GDP`). Ámbitos: ESP, GRC, PRT, ITA, DEU, FRA, zona euro de 21 países (`EA21`) y UE-27 (`EU27_2020`). Indicador `EUROSTAT.DEUDA_AAPP_PIB`.
- IPCA de España, la zona euro (`EA`) y la UE-27, cargado como **dos indicadores distintos**, porque la «inflación de un año» puede significar dos cosas y dan cifras muy diferentes (España en 2022: 8,3 % frente a 5,5 %):
  - `EUROSTAT.IPCA_MEDIA_ANUAL` (`prc_hicp_ainr`, `unit=RCH_A_AVG`): **tasa media anual**, la media de los doce índices mensuales del año comparada con la del año anterior.
  - `EUROSTAT.IPCA_DICIEMBRE` (`prc_hicp_minr`, `unit=RCH_A`, solo el mes de diciembre): **variación interanual de diciembre**, el índice de diciembre comparado con el de diciembre del año anterior.
- Los conjuntos clásicos `prc_hicp_aind` y `prc_hicp_manr` están discontinuados; se usan sus sustitutos (clasificación ECOICOP versión 2, `coicop18=TOTAL`).
- Los agregados de Eurostat son ámbitos propios (`ESTAT_EA21`, `ESTAT_EA`, `ESTAT_EU27_2020`) y su composición se toma de la etiqueta que publica Eurostat. `EA21` tiene **composición fija**: los 21 países actuales en todos los años. `EA` tiene **composición cambiante**: cada año, los países que eran miembros ese año (EA11-1999, EA12-2001…). Ninguno coincide con los agregados EMU y EUU del Banco Mundial.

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
- **Eurostat.**
  - La deuda empieza en 1995 (la zona euro de 21 países, en 1996; la UE-27, en 2000) y el IPCA, en 1997 (la UE-27, en 2000 en diciembre y en 2001 en media anual). Para años anteriores solo queda la deuda del gobierno central del Banco Mundial, con sus huecos.
  - Solo cubre países europeos: no hay deuda de las administraciones públicas para EE. UU., Japón ni América Latina.
  - Si Eurostat marca un valor con un estado (por ejemplo, `e`, estimado), se guarda en `fila_origen`. En esta descarga solo lo tienen las estimaciones adelantadas de noviembre de 2026, que no se cargan porque solo se usa diciembre.

### 3.3 Documentos de texto

**Wikipedia en español (fuente secundaria, CC BY-SA 4.0).** Son 25 artículos, de dos a tres por hito del anexo 2, descargados el 2026-12-09 con `src/ingesta/descargar_wikipedia.py`. Suman unas 122.000 palabras tras la limpieza.

- **Títulos:** los títulos exactos se comprobaron con la API, resolviendo las redirecciones; por ejemplo, «Crisis de la deuda soberana europea» redirige a «Crisis del euro». La lista está en `config.yaml` y cada artículo se etiqueta con el hito para el que se eligió.
- **Trazabilidad:** cada artículo se registra en `datos/fuentes.csv` con el **enlace permanente a la revisión descargada** (`oldid`), de modo que el texto citado se puede consultar exactamente como estaba.
- **Bruto y texto limpio:** la respuesta de la API se guarda sin tocar en `datos/documentos/brutos/wikipedia/` y el texto limpio en `datos/documentos/txt/wikipedia/`. La limpieza elimina las secciones sin contenido útil (Referencias, Notas, Bibliografía y sus variantes, Enlaces externos, Véase también, Para leer más...) y las secciones vacías, y se puede repetir sin volver a descargar (`--sin-descarga`).
- **Limitaciones:** Wikipedia es una fuente secundaria y su calidad es desigual. Algunos artículos son breves: «Crisis del petróleo de 1979» tiene 325 palabras y «Recesión por la pandemia de COVID-19», 647. Por eso se complementa con los documentos institucionales, académicos y primarios que siguen.

**Documentos PDF (16).** Se descargan con `src/ingesta/descargar_documentos.py` en `datos/documentos/pdf/`. Cada PDF se guarda **completo** y solo se indexa el rango de páginas indicado en `config.yaml`. Los rangos y las citas usan siempre el **número de página del archivo PDF** (el que muestra el visor, empezando en 1), nunca el número impreso. Si los dos no coinciden, la equivalencia se anota en las notas de `config.yaml` y de `fuentes.csv`. El script comprueba que el archivo es un PDF y cuenta, dentro del rango, las palabras extraíbles y las páginas con menos de 200 caracteres.

| Id | Documento | Institución o autor | Año | Tipo | Hitos | Páginas indexadas | Palabras | En git |
|---|---|---|---|---|---|---|---|---|
| P01 | Banking crises and the international monetary system in the Great Depression and now (BIS WP 333) | BPI (Moessner y Allen) | 2010 | institucional | H1, H2, H7 | 1-40 | 17.274 | sí |
| P02 | The Great Depression: An Overview | Fed de San Luis (Wheelock) | s. f. | institucional | H2 | 1-4 | 2.333 | sí |
| P04 | The Operation and Demise of the Bretton Woods System, 1958-1971 | Bordo (Hoover Institution) | 2017 | académico | H3 | 1-37 | 8.445 | no |
| P05 | The Marshall Plan: Design, Accomplishments, and Significance | Congressional Research Service | 2018 | institucional | H3 | 1-33 | 15.850 | sí |
| P06 | The Supply-Shock Explanation of the Great Stagflation Revisited | Blinder y Rudd (Princeton) | 2008 | académico | H4 | 1-80 | 23.689 | no |
| P07 | How Did It Happen?: The Great Inflation of the 1970s | Reserva Federal (Nelson) | 2022 | institucional | H4 | 1-44 | 17.796 | no |
| P08 | La crisis de la deuda latinoamericana: 30 años después, cap. I | CEPAL (Ocampo) | 2014 | institucional | H5 | 20-52 (impresas 19-51) | 13.936 | no |
| P09 | History of the Eighties, cap. 5: The LDC Debt Crisis | FDIC | 1997 | institucional | H5 | 1-20 | 7.977 | sí |
| P11 | One market, one money: resumen y cap. 1 | Comisión Europea | 1990 | institucional | H6 | 10-29 | 11.813 | sí |
| P12 | The Financial Crisis Inquiry Report: conclusiones | Financial Crisis Inquiry Commission | 2011 | institucional | H7 | 16-29 (impresas xv-xxviii) | 7.033 | sí |
| P13 | Informe sobre la crisis financiera y bancaria en España: introducción y cap. 5 | Banco de España | 2017 | institucional | H7, H8 | 17-19 y 231-241 (impresas 23-25 y 239-249) | 5.969 | sí |
| P14 | Greece: Ex Post Evaluation of Exceptional Access under the 2010 SBA | FMI | 2013 | institucional | H8 | 1-51 | 20.816 | no |
| P15 | The mutating euro area crisis (ECB OP 144) | BCE (Mongelli) | 2013 | institucional | H8 | 1-44 | 19.419 | no |
| P16 | World Economic Outlook abril 2020, cap. 1 | FMI | 2020 | institucional | H9 | 1-26 | 15.955 | no |
| P17 | Global Economic Prospects junio 2020, cap. 1 (fragmento) | Banco Mundial | 2020 | institucional | H9 | 1-17 | 10.250 | sí |
| P18 | Still Fettered After All These Years (2002 Mackintosh Lecture) | Eichengreen (Berkeley) | 2002 | académico | H1, H2 | 1-34 (sin referencias ni figuras) | 11.298 | no |

Todos los rangos tienen texto extraíble; no hay PDF escaneados. Solo seis páginas no llegan a 200 caracteres, y son portadas, contraportadas o páginas de gráficos: P05 p. 1, P11 p. 15, P15 pp. 1 y 44, y P16 p. 26. La licencia de cada documento, copiada de su aviso legal, está en `fuentes.csv`. La numeración salta P03 y P10 porque esos candidatos se descartaron: el enlace de Wheelock (1992) estaba muerto y el Informe Delors es un escaneo. P18 se añadió para reforzar H1 en lugar de Eichengreen y Temin (1997), cuya única copia accesible es un escaneo con el OCR dañado; trata del patrón oro de entreguerras y de la Gran Depresión, por eso se etiqueta con H1 y H2.

**Discursos y textos primarios (8).** Se descarga la página web de cada uno y se guarda tal cual en `datos/documentos/brutos/discursos/`. Después se convierte a texto y se recorta entre una frase inicial y una final fijadas en `config.yaml`, de modo que quedan fuera los menús, los pies de página y las notas. El resultado se guarda en `datos/documentos/txt/discursos/`, con un encabezado de metadatos («clave: valor», una por línea, hasta una línea `---`): id, título, autor, fecha, lugar, hitos, idioma, fuente, URL y licencia.

| Id | Texto | Autor | Fecha | Hito | Fuente del texto | Palabras |
|---|---|---|---|---|---|---|
| D1 | First Inaugural Address | F. D. Roosevelt | 1933-03-04 | H2 | Avalon Project (Yale) | 1.876 |
| D2 | Address to the Nation Outlining a New Economic Policy | R. Nixon | 1971-08-15 | H3 | American Presidency Project (UCSB) | 2.472 |
| D3 | On Milton Friedman's Ninetieth Birthday | B. Bernanke | 2002-11-08 | H2 | Reserva Federal | 5.548 |
| D4 | The euro: the new European currency | W. Duisenberg | 1999-02-01 | H6 | BCE | 3.839 |
| D5 | Discurso de la Global Investment Conference («whatever it takes») | M. Draghi | 2012-07-26 | H8 | BCE | 1.362 |
| D6 | Current Economic Issues | J. Powell | 2020-05-13 | H9 | Reserva Federal | 1.211 |
| D7 | The Economic Consequences of Mr. Churchill | J. M. Keynes | 1925 | H1 | The Economics Network (Essays in Persuasion) | 6.793 |
| D8 | The Crisis and the Policy Response | B. Bernanke | 2009-01-13 | H7 | Reserva Federal | 5.103 |

- **Fuente no oficial.** D1 y D2 no proceden de la fuente oficial. La página de los National Archives solo reproduce fragmentos del discurso de Roosevelt, y la Nixon Library no publica la transcripción, mientras que la copia de FRASER es un OCR con errores. Se usan el Avalon Project y el American Presidency Project, que reproducen el texto impreso. El motivo está en las notas de cada uno.
- **BCE.** D4 y D5 se acogen al aviso legal del BCE: se pueden usar libremente siempre que se reproduzcan con exactitud y se cite al BCE como fuente. La cita del aviso está en sus notas.
- **Keynes.** D7 es de dominio público (Keynes murió en 1946). Es la versión de *Essays in Persuasion* (1931), que puede diferir un poco del folleto de 1925.

**Matriz de cobertura** (número de documentos por hito y tipo; un documento con varios hitos cuenta en cada uno). Se calcula con `python -m src.ingesta.cobertura`, que lee `fuentes.csv`:

| Hito | Periodo | Secundaria (Wikipedia) | Institucional | Académico | Primaria | Tipos | Documentos (sin Wikipedia) |
|---|---|---|---|---|---|---|---|
| H1 Patrón oro y entreguerras | 1900-1939 | 3 | 1 | 1 | 1 | 4 | D7, P01, P18 |
| H2 Gran Depresión | 1929-1939 | 3 | 2 | 1 | 2 | 4 | D1, D3, P01, P02, P18 |
| H3 Bretton Woods y posguerra | 1944-1973 | 3 | 1 | 1 | 1 | 4 | D2, P04, P05 |
| H4 Petróleo y estanflación | 1973-1982 | 3 | 1 | 1 | 0 | 3 | P06, P07 |
| H5 Deuda latinoamericana | 1982-1990 | 2 | 2 | 0 | 0 | 2 | P08, P09 |
| H6 Globalización y euro | 1985-2002 | 3 | 1 | 0 | 1 | 3 | D4, P11 |
| H7 Crisis financiera de 2008 | 2007-2012 | 3 | 3 | 0 | 1 | 3 | D8, P01, P12, P13 |
| H8 Crisis de deuda europea | 2009-2015 | 3 | 3 | 0 | 1 | 3 | D5, P13, P14, P15 |
| H9 Pandemia de COVID-19 | 2020-2023 | 2 | 2 | 0 | 1 | 3 | D6, P16, P17 |

Todos los hitos tienen documentos de al menos dos tipos. El más débil es H5, con dos tipos y **ningún texto primario**.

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

Identificadores:

- Banco Mundial: el código original (por ejemplo, NY.GDP.PCAP.KD).
- Maddison: `MPD_GDPPC` y `MPD_POP`.
- FRED: `<serie>.MEDIA_ANUAL`, porque lo que se guarda no es la serie original sino su media anual.
- Eurostat: `EUROSTAT.DEUDA_AAPP_PIB`, `EUROSTAT.IPCA_MEDIA_ANUAL` y `EUROSTAT.IPCA_DICIEMBRE`. Sus agregados se llaman `ESTAT_<código>`. Sus países usan el código ISO3 del Banco Mundial y guardan el código de Eurostat como alias (Grecia es `EL` en Eurostat).

Contenido a 2026-12-09: 13 fuentes de datos, 14 indicadores, 23 ámbitos y 9.517 observaciones.

### 4.2 Proceso de ingesta

```mermaid
flowchart LR
    A[API Banco Mundial] -->|descargar_banco_mundial.py| B[(datos/series/brutos)]
    C[Excel Maddison] -->|descargar_maddison.py| B
    D[CSV/XLSX FRED] -->|descargar_fred.py| B
    E[API Eurostat] -->|descargar_eurostat.py| B
    A & C & D & E -.->|URL y fecha| F[datos/fuentes.csv]
    B -->|cargar_series.py| G[(db/economica.duckdb)]
    F -->|cargar_series.py| G
    G -->|read_only=True| H[Aplicación]
```

1. **Descarga** (`src/ingesta/descargar_*.py`). Cada respuesta se guarda en `datos/series/brutos/` **tal cual**, sin modificarla, y se registra en `datos/fuentes.csv` con su URL y fecha. Junto a los datos se descargan los metadatos: del Banco Mundial, la definición en español, los metadatos WDI (unidad, periodicidad, método de agregación, licencia) y la lista de miembros de cada agregado; de FRED, el XLSX cuya hoja README da el título, la unidad, la frecuencia y el ajuste estacional; de Maddison, el propio Excel, cuya hoja Notes describe la unidad; de Eurostat, la propia respuesta JSON-stat, que incluye las etiquetas de cada código y el enlace a los metadatos. Si el servidor corta la conexión, la descarga se reintenta.
2. **Normalización y carga** (`src/ingesta/cargar_series.py`). Lee solo archivos locales y reconstruye la base desde cero cada vez, para que sea reproducible a partir de los brutos:
   - Nombres, definiciones y unidades se copian de los metadatos de cada fuente, en el idioma en que se publican; no se escriben ni se traducen a mano.
   - El año base se extrae del texto de la unidad (por ejemplo, `constant 2015 US$` da 2015 y `Index 1982-1984=100` da 1982-1984).
   - `tipo_medida` y `precios` no los da ninguna fuente: son una clasificación nuestra, declarada en `config.yaml`.
   - Los valores ausentes se descartan. En FRED se calcula la media anual solo de los años con todas sus observaciones (12 mensuales o 4 trimestrales).
   - Los países de Maddison usan el mismo código ISO3 que los del Banco Mundial y añaden su nombre como alias; el mundo de Maddison es un ámbito distinto (`MPD_WLD`), porque su composición y su método no son los del `WLD` del Banco Mundial.
   - Eurostat: la carga comprueba que la respuesta contiene exactamente los filtros y los ámbitos pedidos. Los valores del JSON-stat se leen por su índice plano, que se traduce a la combinación de códigos de las dimensiones. De la serie mensual del IPCA solo se carga diciembre, con el año de ese mes. `fila_origen` guarda el índice, el ámbito, el periodo y, si lo hay, el estado del valor.
3. **Comprobaciones.** Al terminar la carga se verifica que no hay duplicados en la clave única, que todos los valores son finitos, que cada indicador tiene unidad, `tipo_medida` y `precios`, y que todas las claves foráneas existen. Si alguna comprobación falla, el script termina con error. Después imprime las observaciones por fuente e indicador, el rango de años y los huecos.

Para reproducir la base:

```powershell
python -m src.ingesta.descargar_banco_mundial
python -m src.ingesta.descargar_maddison
python -m src.ingesta.descargar_fred
python -m src.ingesta.descargar_eurostat
python -m src.ingesta.cargar_series
```

Para reproducir el corpus de textos (incluidos los PDF que no están en git):

```powershell
python -m src.ingesta.descargar_wikipedia
python -m src.ingesta.descargar_documentos
python -m src.ingesta.cobertura
```

## 5. Indexación (troceado y embeddings)

El corpus se trocea con `src/indexacion/trocear.py` y se indexa con `src/indexacion/indexar.py`. Los fragmentos se guardan también en `datos/procesados/fragmentos.jsonl` (no se versiona) para poder inspeccionarlos.

```powershell
python -m pruebas.probar_frases              # prueba del divisor de frases
python -m src.indexacion.indexar             # trocea, calcula embeddings y crea el índice
python -m src.indexacion.indexar --rebuild   # lo borra y lo reconstruye
python -m src.indexacion.probar_indice       # Top-5 de varias preguntas de validación
```

### 5.1 Extracción y limpieza

- **TXT** (Wikipedia y discursos): se leen enteros. En Wikipedia se conserva la ruta de sección de cada párrafo (por ejemplo, «Gran Depresión › Causas»); en los discursos se descarta el encabezado de metadatos.
- **PDF**: página a página, solo dentro del rango de `config.yaml` y con el **número de página del archivo PDF**. La limpieza, solo para los PDF, porque los TXT ya están limpios:
  - **Cabeceras y pies.** Se quitan las líneas que, sustituyendo los números por `#`, se repiten en al menos el 30 % de las páginas del documento, y en tres como mínimo. Se revisó la lista de cada PDF: solo caen títulos corridos («greece», «occasional paper no #»), números de página y rótulos («table #.#», «fuente: banco de españa.»).
  - **Números de página sueltos** y **restos de tablas**: líneas con varias «palabras» y menos de un 50 % de letras.
  - **Palabras partidas** con guion a final de línea (solo si sigue una minúscula, para no unir «1929-» con un número) y espacios normalizados.
  - **Frases que no son prosa**: menos de 3 palabras o menos de un 50 % de letras.
- **Caracteres**, en todos los textos: comillas en codificación Windows-1252 (P18 extrae `\x92` en lugar de `’`), ligaduras (ﬁ), guiones blandos y espacios de ancho cero (Wikipedia). En P12, el informe de la FCIC, pypdf extrae las cifras como glifos del área de uso privado de Unicode (U+F643–U+F64C); sin arreglarlo, «a $40 billion position» quedaba como «a  billion position». La equivalencia se dedujo del propio documento: «Chapter U+F644 Before Our Very Eyes» es el capítulo 1, «55U+F642 of the industry» es un porcentaje y «U+F6533 trillion» lleva el signo del dólar.

### 5.2 División en frases

Se usa **pysbd** (Python Sentence Boundary Disambiguation) con el idioma de cada documento (columna `idioma` de `fuentes.csv`).

- **Por qué pysbd.**
  - Está basado en reglas y trae listas de abreviaturas para español e inglés, sin modelos que descargar ni entrenar.
  - Acierta los casos que importan en textos de economía: «EE. UU.», «S. A.», «1.200 millones», «3,8 %», «U.S.», «e.g.», «i.e.», «vs.», «p. ej.», «art.», «Fig.».
  - NLTK (Punkt) necesita descargar aparte sus modelos entrenados, y las abreviaturas que reconoce dependen del corpus con el que se entrenaron.
  - spaCy exige descargar un modelo de lenguaje por idioma solo para dividir frases.
  - Una expresión regular propia sería frágil con las abreviaturas.
- **Sus fallos.** Corta tras «Sr.» seguido de nombre propio y tras «EE.UU.» escrito sin espacio. Se corrigen con una lista corta en `config.yaml` (`troceado.abreviaturas_extra`): si una frase termina en una de esas palabras, se une con la siguiente.
- **Prueba.** `pruebas/probar_frases.py` tiene 12 casos (los pedidos, otros habituales y los dos fallos corregidos) y pasan todos.
- **Frases que cruzan página.** En los PDF se divide cada página. Si la última frase de una página no termina en signo de puntuación final, se une con la primera de la página siguiente, siempre que sea consecutiva, y el fragmento guarda el rango («12–13»).

### 5.3 Agrupación en fragmentos

- **Límite.** Es el del propio modelo de embeddings, que se lee de `max_seq_length` (128 tokens para el modelo actual) y no se fija a mano. Los tokens se cuentan con el tokenizer del modelo y sobre el texto exacto que se convierte en vector: prefijo de pasaje + cabecera + fragmento, más los tokens especiales de inicio y fin. Un fragmento debe quedar por debajo del límite, de modo que nunca se trunca.
- **Frases enteras.** Se añaden frases mientras el fragmento quepa. Una frase que no cabe sola se parte por subfrases (por `;`, después `:`, después `,` y, en último caso, por palabras).
- **Solapamiento.** Cada fragmento empieza con la última frase del anterior (`solapamiento_frases: 1`), salvo que esa frase no deje sitio a la siguiente.
- **Fronteras.** En Wikipedia un fragmento no cruza secciones (cada sección se agrupa por separado). En los PDF puede cruzar páginas, y entonces se guarda el rango. Un discurso es un único bloque.
- **Cabecera de contexto**: `[título · institución · año · sección]`. Solo se usa para calcular el vector, para que un fragmento como «La tasa subió al 20 %» sepa de qué documento viene. En la colección se guarda el texto limpio y la cabecera va aparte, en los metadatos.
- **Recuento rápido.** El tokenizer del modelo separa primero por espacios (`WhitespaceSplit`), así que los tokens de un texto son la suma de los de sus palabras. Se cuentan una vez por frase, en lote, y se suman. Al final se vuelve a medir cada fragmento completo: ese es el `n_tokens` que se guarda, y el script falla si alguno llega al límite. En una muestra de 1.500 fragmentos el recuento coincide exactamente con el del tokenizer de transformers. Con este cambio el troceado bajó de unos 6 minutos a unos 2.

**Metadatos de cada fragmento:** `fragmento_id` determinista (`<fuente_id>-p<página>-<posición>`, por ejemplo `P12-p020-003`, con página 000 en los TXT), `fuente_id`, `titulo`, `autor_institucion`, `tipo`, `anio`, `hitos`, `idioma`, `pagina` (o rango), `seccion`, `url`, `fecha_descarga`, `n_tokens` y `cabecera`. ChromaDB no admite valores nulos: los campos vacíos, como la página de un TXT, se omiten.

### 5.4 Embeddings e índice

- **Modelo**: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 dimensiones, 128 tokens), el del ejemplo docente. Es multilingüe, lo que es imprescindible porque las preguntas serán en español y la mayoría de los documentos están en inglés. Sigue marcado como provisional en `config.yaml` (ver 5.5).
- **Configuración** (`config.yaml`): modelo, tamaño de lote (64), prefijos de consulta y de pasaje (vacíos para este modelo; los modelos e5 exigen `query: ` y `passage: `) y `normalize_embeddings=True`. El modelo se guarda en la caché local `modelos/`.
- **ChromaDB** persistente en `indice/`, colección `documentos`, espacio **coseno**. La colección guarda en sus metadatos el modelo, el límite de tokens, la dimensión, los prefijos, los parámetros de troceado, el número de fragmentos y la fecha.
- **`cargar_indice()`** es la función con la que la aplicación abre el índice. Carga el modelo **solo de la caché local** (`local_files_only=True`), así que al responder no hay ninguna conexión. Falla con un mensaje claro si el índice no existe, o si el modelo o el prefijo de pasaje de `config.yaml` no coinciden con los del índice, porque entonces los vectores de la pregunta y los de los fragmentos no serían comparables.
- **Reconstrucción**: `indexar.py` solo reconstruye con `--rebuild`. Si el índice existe, avisa y no lo toca.

### 5.5 Informe de indexación (2026-12-15)

| Medida | Valor |
|---|---|
| Fragmentos | 8.956 (de 49 documentos) |
| Tokens por fragmento (con prefijo, cabecera y especiales) | media 109,1; percentil 95: 126; máximo 127 |
| Fragmentos en el límite de 128 o por encima | **0** |
| Tokens fijos por fragmento (prefijo + cabecera + especiales) | media 37,8; máximo 57 |
| Palabras de texto por fragmento | media 50,0 |
| Tiempos (CPU) | carga del modelo 58 s; troceado 80 s; embeddings 925 s; inserción 10 s |

| Tipo | Fuentes | Fragmentos |
|---|---|---|
| Académico | 3 | 1.249 |
| Institucional | 13 | 4.334 |
| Primaria | 8 | 649 |
| Secundaria (Wikipedia) | 25 | 2.724 |

| Hito | Académico | Institucional | Primaria | Secundaria | Total |
|---|---|---|---|---|---|
| H1 | 296 | 512 | 137 | 231 | 1.176 |
| H2 | 296 | 571 | 169 | 529 | 1.565 |
| H3 | 249 | 384 | 52 | 286 | 971 |
| H4 | 704 | 507 | 0 | 103 | 1.314 |
| H5 | 0 | 585 | 0 | 112 | 697 |
| H6 | 0 | 323 | 94 | 344 | 761 |
| H7 | 0 | 832 | 136 | 465 | 1.433 |
| H8 | 0 | 1.218 | 32 | 603 | 1.853 |
| H9 | 0 | 551 | 29 | 51 | 631 |

(Un fragmento con varios hitos cuenta en cada uno.) El reparto por fuente está en la salida de `indexar.py`.

**Lectura del informe.**

- **El límite de 128 tokens es estrecho.** La cabecera y los tokens especiales ocupan de media 38 tokens, casi un 30 % del límite, y hasta 57 en los documentos de título largo (P08, P13). Por eso a cada fragmento solo le quedan unas 50 palabras de texto.
- **Los fragmentos cortos dan citas precisas**, pero también más resultados redundantes y menos contexto por evidencia.
- **Modelo con un límite mayor.** Esto refuerza la necesidad de comparar el modelo actual con uno de límite mayor, por ejemplo `intfloat/multilingual-e5-base` (512 tokens, prefijos `query: `/`passage: `). El troceado se ajustaría solo, porque el límite se lee del modelo.
- **Tiempo.** Los embeddings son el paso caro: unos 15 minutos en CPU (unos 7 s por lote de 64). Un modelo mayor tardaría bastante más.
- **Desequilibrio por hito.** H9 (631 fragmentos) y H5 (697) tienen menos de la mitad que H8 (1.853). H4 y H5 no tienen ningún fragmento primario.

### 5.6 Prueba de búsqueda

`probar_indice.py` busca el Top-5 de ocho preguntas de validación con `cargar_indice()`. Cada búsqueda (embedding de la pregunta y consulta) tarda de 62 a 108 ms, con una media de 79 ms; cargar el índice y el modelo desde la caché tarda unos 25 s, una sola vez. Resultados:

| Pregunta | Similitud del 1.º | Fuentes del Top-5 | Valoración |
|---|---|---|---|
| V01 Gran Depresión | 0,786 | P02, Wikipedia «Gran Depresión» | Pertinente, pero solo introducciones generales; no aparecen las políticas (New Deal, D1). |
| V02 Bretton Woods | 0,833 | P04 (×4), Wikipedia | Muy pertinente. |
| V05 Petróleo e inflación | 0,816 | Wikipedia «Estanflación» y «Crisis del petróleo de 1973» | Pertinente, pero solo Wikipedia en español; no aparecen P06 ni P07. |
| V10 Deuda latinoamericana | 0,886 | Wikipedia (×5, un único artículo) | Pertinente, pero sin diversidad: no aparecen P08 ni P09. |
| V11 Creación del euro | 0,784 | Wikipedia «Euro» y «Crisis del euro», D4 | Pertinente, aunque no aparece P11, el documento que más explica los motivos. |
| V14 Andorra 1925 (abstención) | 0,627 | Textos generales sobre PIB | Sin evidencia real; similitud media. |
| V15 Mundial 2010 (abstención) | 0,429 | Textos sin relación | Claramente fuera del corpus. |
| V16 PIB de España en 2030 (abstención) | **0,813** | Wikipedia «Crisis económica española» | Temáticamente cercana, pero no responde a una predicción. |

**Conclusiones para la recuperación (sección 6).**

1. **Un umbral de similitud no basta para abstenerse.** V15 (0,43) se separa bien de las preguntas válidas (0,78-0,89), pero V16 (0,81) queda por encima de V01 y V11. Una predicción sobre España se parece a los textos sobre España. La abstención necesitará, además del umbral, detectar el tipo de pregunta (predicciones, cifras de ámbitos que no existen en la base).
2. **Sesgo de idioma y de fuente.** Con preguntas en español, los fragmentos de Wikipedia en español suelen ganar a los documentos en inglés del mismo tema (V05, V10), y varios resultados vienen del mismo artículo. Habrá que valorar diversificar el Top-k por fuente (por ejemplo, MMR o un máximo de fragmentos por documento) y comparar con un modelo multilingüe más fuerte.

## 6. Recuperación y abstención

La recuperación de textos está en `src/recuperacion/buscar.py` (clase `Buscador`, que carga el índice y el modelo una sola vez). Los parámetros están en la sección `recuperacion` de `config.yaml`. La ruta numérica (consultas SQL a DuckDB) y el router que decide entre rutas se describen en la sección 8.

### 6.1 Pasos de una búsqueda

1. **Interpretación** (`src/generacion/interpretar.py`). En la misma llamada al LLM que hace de router (sección 8), la pregunta se reformula como consulta de búsqueda en español (`consulta_es`) y en inglés (`consulta_en`). El LLM no responde ni recupera nada en este paso: solo reescribe la pregunta. Si no está disponible, se usa la pregunta original para las dos consultas.
2. **Embedding** de las consultas con el mismo modelo y la misma normalización que el índice.
3. **Búsqueda**: hasta `n_candidatos` (60) fragmentos por consulta en ChromaDB, por similitud coseno.
4. **Fusión**: si un fragmento sale con las dos consultas, se queda con su mejor similitud.
5. **Diversificación**: en orden de similitud, como máximo `max_por_fuente` (2) fragmentos de un mismo documento, hasta `top_k` (6) evidencias.
6. **Abstención por similitud**: si la mejor similitud es menor que `umbral_abstencion` (0,60), el resultado se marca «sin evidencia», con el motivo.

Si la pregunta compara o enumera varios elementos (dos crisis, varios países), el router devuelve además una subconsulta por elemento, y los pasos 2 a 5 se hacen por separado para cada uno, con un reparto de plazas entre ellos (sección 6.7). Sin subconsultas, la búsqueda es la descrita arriba.

El resultado (`ResultadoBusqueda`) incluye las evidencias (texto, metadatos, cita legible y similitud), las consultas usadas y su origen (LLM o pregunta original), la bandera de abstención con su motivo y la latencia de cada paso.

### 6.2 Búsqueda bilingüe

La prueba del índice (5.6) mostró un **sesgo de idioma**: con la pregunta en español, el Top-5 de V05 y V10 salía entero de Wikipedia en español, aunque hay documentos en inglés sobre el mismo tema (P08, P09). El modelo de embeddings es multilingüe, pero una pregunta y un texto en el mismo idioma siguen pareciéndose más entre sí. Buscar también con la consulta en inglés da a los documentos en inglés la oportunidad de competir con una consulta en su idioma.

Lo hace el mismo LLM que interpretará la pregunta, en la misma llamada. No se añade ningún traductor ni ninguna otra llamada.

### 6.3 Diversificación por fuente

La prueba del índice también mostró **acaparamiento**: los cinco resultados de V10 venían del mismo artículo de Wikipedia, y P04 ocupaba cuatro de los cinco puestos de V02. Fragmentos consecutivos de un mismo documento repiten casi lo mismo (además, se solapan una frase) y ocupan puestos que podrían aportar otro punto de vista u otra fuente citable. Con un máximo de dos fragmentos por documento, el Top-6 reúne al menos tres fuentes.

Se eligió un límite fijo por fuente frente a MMR (*maximal marginal relevance*) porque es más sencillo de explicar y comprobar, y porque el problema observado es de documento, no de redundancia entre documentos distintos.

**Consecuencia:** si el corpus tiene pocas fuentes sobre un tema, el resultado trae menos de seis evidencias. En V10 se quedan 5 y en V07, 4: entre los candidatos solo hay tres fuentes (P08, P09 y el artículo de Wikipedia) y dos (P16 y P17), respectivamente. Se probó a subir `n_candidatos` a 30 y a 40, y el resultado fue el mismo: la limitación está en el corpus, no en el número de candidatos. Se prefiere entregar menos evidencias antes que rellenar con más fragmentos del mismo documento.

**Número de candidatos: de 20 a 60.** Con el router ya en marcha, una ejecución de V02 recibió solo dos evidencias, y el LLM se abstuvo. Las consultas reformuladas («…colapso del sistema de Bretton Woods (1971-1973)…») se parecen tanto a P04, un documento largo sobre el final de Bretton Woods, que los 20 candidatos de cada consulta (26 distintos) eran todos de P04, y la diversificación los dejaba en dos. Con las mismas consultas:

| `n_candidatos` | Candidatos distintos | De P04 | Evidencias tras diversificar |
|---|---|---|---|
| 20 | 26 | 26 | 2 (P04 ×2) |
| 40 | 46 | 45 | 3 (P04 ×2, P07) |
| 60 | 73 | 62 | 6 (P04 ×2, P07 ×2, Wikipedia ×2) |
| 100 | 120 | 98 | 6 (añade P01) |

Con 60 se llenan las seis plazas, y la consulta a ChromaDB sigue tardando unos 25 ms. Por eso `n_candidatos` pasó de 20 a 60. La diversificación necesita un margen de candidatos mayor cuanto más largo es el documento que domina.

### 6.4 Calibración del umbral

`pruebas/calibrar_umbral.py` ejecuta la recuperación completa sobre las 17 preguntas de validación (2026-12-16):

| Pregunta | Tipo | Mejor similitud | Fuentes en el Top-6 | Idiomas (fragmentos) |
|---|---|---|---|---|
| V01 | cualitativa | 0,837 | 4 | es 4, en 2 |
| V02 | cualitativa | 0,860 | 3 | es 2, en 2 |
| V03 | mixta | 0,817 | 3 | es 3, en 2 |
| V04 | cuantitativa | 0,870 | 3 | es 5 |
| V05 | cualitativa | 0,817 | 4 | es 5, en 1 |
| V06 | cuantitativa | 0,722 | 4 | es 6 |
| V07 | cuantitativa | 0,741 | 2 | en 4 |
| V08 | cuantitativa | 0,835 | 3 | es 6 |
| V09 | cualitativa | 0,778 | 5 | es 3, en 3 |
| V10 | cualitativa | 0,909 | 3 | es 4, en 1 |
| V11 | cualitativa | 0,822 | 3 | es 4, en 2 |
| V12 | mixta | 0,857 | 4 | es 5, en 1 |
| V13 | cuantitativa | 0,714 | 4 | es 6 |
| V14 | abstención | 0,642 | 5 | es 4, en 2 |
| V15 | abstención | 0,440 | 6 | es 5, en 1 |
| V16 | abstención | **0,831** | 4 | es 5, en 1 |
| V17 | parcial | 0,856 | 3 | es 5 |

Por tipo, la mejor similitud va de 0,778 a 0,909 en las cualitativas, de 0,714 a 0,870 en las cuantitativas, de 0,817 a 0,857 en las mixtas y es de 0,856 en la parcial.

**Propuesta del script: 0,68**, el punto medio entre la peor pregunta que debe responderse (V13, con 0,714) y la mejor pregunta de abstención que queda por debajo (V14, con 0,642). Separaría V15 (fútbol, 0,440) y, por muy poco, V14 (0,038 por debajo). No separaría V16 (PIB de España en 2030, 0,831): una predicción sobre España se parece a los textos sobre España, y ningún umbral la separa sin rechazar también preguntas válidas.

**Umbral elegido: 0,60.** El umbral es solo la primera de tres capas (6.5), y su papel es atrapar lo claramente fuera de tema, como V15. Con 0,68, el margen respecto a las preguntas válidas sería de 0,034, demasiado pequeño para preguntas nuevas en la demostración. Una pregunta válida formulada de otra manera podría caer por debajo y abstenerse sin motivo. Con 0,60 quedan 0,114 de margen por arriba (hasta V13) y 0,160 por abajo (hasta V15). V14 y V16 ya no los separa el umbral: los atrapa la segunda capa (el router con el catálogo de la base de cifras), como se comprobó en la validación (sección 8.8).

La muestra tiene 17 preguntas: no tiene sentido afinar más el umbral con tan pocos datos.

### 6.5 Abstención en tres capas

1. **Umbral de similitud** (0,60): descarta las preguntas sin ningún texto parecido en el corpus. En una de las ejecuciones de validación, el JSON del router para V15 no fue válido. Se usó entonces la interpretación por defecto (pregunta original, tratada como cualitativa), y fue esta capa la que la detuvo (0,429).
2. **Router con la base de cifras** (sección 8): clasifica las predicciones y los temas ajenos como `fuera_de_alcance` (V15, V16) y, para las preguntas numéricas, comprueba con el catálogo y con DuckDB si existen el indicador, el ámbito y el periodo (V14: Andorra no está en la base). En ambos casos se responde con la frase de abstención sin llamar al LLM para redactar.
3. **LLM con citas y verificador** (sección 7): el modelo solo puede afirmar lo que esté en las evidencias, con su cita. Si no responden a ninguna parte de la pregunta, contesta con la frase de abstención. El verificador posterior convierte en abstención una respuesta sin ninguna cita.

Las tres capas están implementadas. Cada una atrapa un tipo de fallo distinto, y se cubren entre sí cuando una falla, como en el caso de V15.

### 6.6 Antes y después: V05, V10 y V11

«Antes» es la búsqueda de la sección 5.6: la pregunta original, una sola consulta y el Top-6 sin diversificar. «Después» es la búsqueda bilingüe y diversificada.

| Pregunta | Antes: fuentes e idiomas | Después: fuentes e idiomas |
|---|---|---|
| V05 Petróleo e inflación | 2 fuentes (Wikipedia «Estanflación» y «Crisis del petróleo de 1973»); es 6 | 4 fuentes (las dos anteriores, «Crisis del petróleo de 1979» y P09); es 5, en 1 |
| V10 Deuda latinoamericana | 2 fuentes (Wikipedia ×5, P08); es 6 | 3 fuentes (Wikipedia ×2, P08 ×2, P09); es 4, en 1 |
| V11 Creación del euro | 3 fuentes (Wikipedia «Euro» ×3, «Crisis del euro», D4 ×2); es 4, en 2 | 3 fuentes (las mismas, repartidas 2-2-2); es 4, en 2 |

La diversificación cumple su objetivo: ningún documento ocupa más de dos puestos, y V05 y V10 incorporan un documento en inglés (P09, de la FDIC). Persisten dos limitaciones:

- En V05 siguen sin aparecer P06 y P07 (los documentos sobre las crisis del petróleo). P06 entra entre los 40 primeros candidatos, pero con menos similitud que los artículos de Wikipedia.
- En V11 no aparece P11, el informe que mejor explica los motivos del euro.

El sesgo de idioma se reduce, pero no desaparece. Se anota en la sección 11.

### 6.7 Comparaciones: subconsultas por elemento

**El problema (V03, «¿Qué diferencias existen entre las crisis de 1929 y 2008?»).** Con una sola consulta que mezcla las dos crisis, los fragmentos sobre 2008 se parecen más a la consulta (hay más textos y más recientes sobre esa crisis), y el Top-6 salía casi entero de 2008. La respuesta decía entonces que no había evidencias sobre 1929, aunque el corpus sí las tiene (WIKI_GRAN_DEPRESION, P01, P02, D3, P18…). No era un fallo del LLM, sino de la recuperación: el elemento con más textos parecidos se llevaba todas las plazas.

**La solución.** El JSON del router tiene un campo nuevo, `subconsultas`: si la pregunta es cualitativa o mixta y compara o enumera varios elementos, devuelve una entrada por elemento, cada una con `elemento`, `consulta_es` y `consulta_en` (como máximo 6). Si la pregunta pide «diferencias» sin concretar el aspecto, el router crea dos entradas por elemento: causas y consecuencias, y política económica aplicada. Las preguntas cuantitativas no llevan subconsultas, porque no buscan textos. `buscar.py` (`por_elementos`) hace entonces:

1. **Una búsqueda por cada aspecto de cada elemento**, con la misma consulta bilingüe y la misma fusión que la búsqueda normal.
2. **Asignación al mejor elemento.** Un fragmento puede salir en las búsquedas de los dos elementos (un texto que compara 1931 y 2008). Se asigna al elemento con el que tiene más similitud, para que no ocupe una plaza de cada uno.
3. **Umbral por elemento.** Cada elemento solo admite fragmentos por encima de `umbral_abstencion`. Si un elemento no tiene ninguno, se avisa («Capa 1 (similitud): no hay evidencias para…») y se añade a lo no disponible.
4. **Cuota por elemento** = máx(`min_por_subconsulta`, `top_k` / número de elementos). Con dos elementos y `min_por_subconsulta: 4`, cada crisis recibe 4 evidencias. Dentro de un elemento, los candidatos de sus aspectos se alternan (uno de causas, uno de política…), de modo que entran los dos aspectos.
5. **Diversificación** con `max_por_fuente_comparacion: 1`: en una comparación, un documento solo puede aportar un fragmento.
6. **Relleno** hasta `top_k` con los mejores restantes, si alguna cuota no se completa.

**Por qué 4 y 1, y no 3 y 2 (desviación respecto a lo pedido).** La petición era un mínimo de 3 evidencias por elemento repartiendo el `top_k` total (6). Se probó con simulaciones sobre V03:

- **Con cuota 3**, cada crisis entraba con sus causas, pero la política económica (New Deal, respuesta de 2008) quedaba fuera: las 3 plazas se las llevaban los fragmentos de causas, que se parecen más a la consulta.
- **Con 2 por fuente**, D8 (Bernanke) ocupaba dos de las plazas de 2008, y el artículo de la Gran Depresión, dos de las de 1929.
- **Con cuota 4, 1 por fuente y aspectos alternados**, V03 recibe 8 evidencias de 8 documentos distintos, 4 por crisis, que cubren causas, política y consecuencias de las dos. En la ejecución final: para 1929, la difusión de la crisis (WIKI_GRAN_DEPRESION), P01 (BIS, 1931), las medidas de salida (WIKI_CRAC_DEL_29) y el New Deal; para 2008, la evolución de la crisis financiera, la crisis *subprime* y el plan de rescate, la respuesta internacional de octubre de 2008 y las causas (WIKI_CRISIS_DEL_EURO).

Así, una comparación de dos elementos recibe 8 evidencias en lugar de 6. Es un coste pequeño (unos 1.000 tokens más de entrada) a cambio de que cada elemento tenga sus causas y su política. Los dos valores están en `config.yaml`.

**Resultado.** La respuesta de V03 trata ahora las dos crisis, cada una con sus causas, su política y sus consecuencias, y una síntesis (respuesta completa en la sección 10). La parte numérica la resuelve el router por separado: para 1929 usa el PIB real por habitante de Maddison, el único indicador con datos tan antiguos (sección 8.1).

## 7. Generación (LLM y prompt)

### 7.1 Elección del LLM

Se usa un único LLM, como exige el enunciado: **Claude Haiku 5.5** (`claude-haiku-5-5`, de Anthropic), mediante su API oficial y el SDK `anthropic` para Python. Motivos:

- **Latencia.** Es el más rápido y barato de los modelos Claude actuales. Una pregunta hace dos llamadas (interpretar y generar), y una tercera si el verificador pide regenerar (7.6). En la validación final, la interpretación tarda unos 1,8 s y la generación, unos 5 s de media (sección 7.8).
- **Seguimiento de instrucciones.** El sistema depende de que el modelo respete reglas estrictas: no añadir datos que no estén en las evidencias, citar cada afirmación y abstenerse con la frase fijada. También depende de que devuelva un JSON válido, que la API garantiza con salida estructurada (esquema JSON).
- **Citas nativas.** La API admite bloques `search_result`: se le pasan las evidencias recuperadas como resultados de búsqueda con su fuente y su título, y la respuesta devuelve las citas enlazadas al fragmento exacto que las respalda. Así se puede comprobar en código que cada cita corresponde a una evidencia recuperada, sin pedir al modelo que escriba a mano identificadores como «[P12, p. 18]».
- **Coste.** Cuesta 0,10 $ por millón de tokens de entrada y 0,50 $ por millón de salida (para prompts de hasta 100.000 tokens). La lectura de la caché del prompt cuesta 0,1 veces el precio de entrada. Antes de implementar la generación se estimó menos de 0,001 $ por pregunta. **La medición real, con la configuración final (7.8), es 0,0012 $ de media por pregunta respondida** (entre 0,0006 y 0,0025 $) y 0,00015 $ por abstención directa. Las 17 preguntas de validación cuestan unos 0,017 $ (con `effort: medium` y razonamiento costaban 0,028 $). La estimación inicial se quedó algo corta porque el catálogo hace crecer el prompt del router (unos 6.600 tokens, aunque casi todos se leen de la caché).

### 7.2 Diseño del cliente (`src/generacion/llm.py`)

Todas las llamadas al LLM del proyecto pasan por la función `llamar(proposito, sistema, mensajes, esquema=None, nota="")`. Hay tres propósitos: `interpretar` (router), `generar` (respuesta) y `comparar` (respuesta a una pregunta que compara varios elementos).

- **Configuración** en `config.yaml` (sección `llm`): proveedor, modelo, `effort_<propósito>` y `razonamiento_<propósito>` para cada propósito, `max_tokens` (8.000), `timeout_segundos` y `reintentos`.
- **Clave**: se lee solo de la variable de entorno `ANTHROPIC_API_KEY` y se pasa explícitamente al cliente, para que el SDK no use otras credenciales que haya en el equipo. Nunca se imprime ni se guarda (ver el README).
- **Sin herramientas.** `llamar()` no admite el parámetro `tools`, así que el modelo no puede buscar en internet ni ejecutar nada. Solo lee lo que se le envía y escribe texto. Esto garantiza que en el momento de responder no se recupera información de fuera del corpus.
- **Sin temperatura.** Haiku 5.5 no admite `temperature`, `top_p` ni `top_k`: la API los rechaza. El comportamiento se controla con el *effort* y con el prompt del sistema, que contiene el formato y las instrucciones.
- **Effort y razonamiento por propósito.** El *effort* controla cuánto trabaja el modelo, y con ello la latencia y los tokens. Además, Haiku 5.5 razona por defecto antes de responder (razonamiento adaptativo); con `razonamiento_<propósito>: desactivado` se envía `thinking: {type: "disabled"}`, que la API solo admite con *effort* `high` o menor. Configuración final, elegida midiendo las 17 preguntas (7.8): `low` en los tres propósitos, sin razonamiento en `interpretar` y `generar`, y con razonamiento adaptativo en `comparar`. El razonamiento llega en bloques `thinking` antes del texto, así que el texto se extrae por tipo de bloque y no por posición.
- **`max_tokens: 8000`.** El razonamiento cuenta dentro de `max_tokens`. Con `effort: medium`, el límite anterior (4.000) se alcanzó en V03 y V05, y la respuesta acababa en «LLM no disponible». Con 8.000 queda margen para las comparaciones con razonamiento.
- **Auditoría.** Cada llamada, incluidas las fallidas, se añade a `logs/llm_AAAA-MM-DD.jsonl` (excluido de git). Se guardan la marca de tiempo, el propósito, una nota (por ejemplo, «reintento del verificador: cifras sin cita [...]»), la petición completa (modelo, prompt del sistema, mensajes, effort y esquema), la respuesta completa (con los bloques de razonamiento y las citas), el `stop_reason`, los tokens de entrada (leídos y escritos en caché por separado) y de salida, el coste estimado, la latencia y, si lo hay, el error. Así se puede enseñar exactamente qué recibió y qué devolvió el modelo en cada pregunta.
- **Caché del prompt del sistema** (`llm.cachear_prompt_sistema`). El prompt del router incluye el catálogo de la base (unos 6.000 tokens) y es igual en todas las preguntas, así que se marca con `cache_control`. La primera llamada lo escribe en la caché (1,25 veces el precio) y las siguientes lo leen (0,1 veces): el coste de la interpretación baja de 0,00088 $ a 0,00022 $.
- **Coste por llamada.** Se calcula con los tokens que devuelve la API y los precios de `config.yaml`, y se suma por pregunta.
- **Errores.** Cualquier fallo lanza `ErrorLLM` con un mensaje claro: falta de clave, falta de conexión, tiempo agotado, clave rechazada, límite de peticiones u otro error de la API. También se trata como fallo una respuesta que el modelo rechaza (`stop_reason: refusal`), que se corta en `max_tokens` o que no trae texto. El SDK ya reintenta los errores transitorios (`reintentos` en config). No hay modelo de respaldo, porque el enunciado exige un único LLM. Si falla la interpretación, se busca con la pregunta original. Si falla la generación, la aplicación mostrará las evidencias recuperadas con la frase de abstención.

### 7.3 Qué se envía al modelo

La generación está en `src/generacion/generar.py` y es la segunda llamada al LLM por pregunta (propósito `generar`, o `comparar` si el router devolvió subconsultas). El mensaje del usuario contiene, en este orden:

1. **Un bloque `search_result` por cada fragmento de texto** recuperado (sección 6), con `source` = `fragmento_id` (por ejemplo, `P12-p018-002`), `title` = cita legible (`[P12] The Financial Crisis Inquiry Report…, p. 18`), el texto del fragmento como contenido y `citations: {enabled: true}`.
2. **Un bloque `search_result` por cada resultado numérico** (sección 8), con `source` = `indicador·ámbitos·fuente` (por ejemplo, `SL.UEM.TOTL.ZS·ESP·BM_SL.UEM.TOTL.ZS`) y un título legible con el indicador, los ámbitos, el periodo consultado y la institución. Su contenido son varios bloques de texto, uno por línea: indicador, unidad, año base, precios y tipo de medida; definición; fuente, URL y fecha de descarga; composición de cada agregado; un valor por línea («España, 2013: 26,1 % de la población activa»); los cálculos hechos por el código («Cálculo: En 2008, España tuvo 71,3 puntos porcentuales menos que Grecia») y los avisos de datos que faltan («Aviso: Sin datos para España antes de 1991…»). Cada bloque de texto es la unidad mínima citable, así que una cita a una cifra devuelve exactamente la línea de esa cifra, no todo el resultado.
3. **Un bloque de texto final** con la pregunta, los elementos que compara (si hay subconsultas: «La pregunta compara estos elementos; trata cada uno: crisis de 1929; crisis de 2008»), las suposiciones que hay que declarar (las del router y las que añade la ruta numérica) y los datos no disponibles.

**Unidad en español (`unidad_es`).** La tabla `indicadores` tiene una columna `unidad_es`, declarada en `config.yaml` (`series.unidades_es`) porque ninguna fuente la da: «% de la población activa», «dólares constantes de 2015», «dólares internacionales de 2011 (PPA)», «% del PIB», «índice (1982-1984 = 100)»… La carga se detiene si falta la de algún indicador. Los bloques de evidencia usan `unidad_es`. Antes llevaban la unidad original («% of total labor force») y el modelo la copiaba en inglés. La tabla de cifras que se muestra al usuario conserva las dos («% de la población activa (en la fuente: % of total labor force)»).

**Cifras redondeadas por código.** En los bloques de evidencia, las cifras van ya redondeadas (`consulta_numerica.decimales_evidencia`): 1 decimal en tasas y porcentajes, 0 decimales en importes y niveles (el IPC de EE. UU., que es un índice, con 1). Los cálculos se redondean a 1 decimal y, en la evidencia, se omite su detalle (la fórmula con los valores exactos). La tabla de cifras que se muestra conserva el valor exacto (`decimales_tabla: 6`) y el detalle de cada cálculo. Así el modelo no tiene que redondear (antes escribía «26,094 %») y el verificador compara contra los mismos valores redondeados que recibió el modelo. Las cifras usan formato español (coma decimal, punto de miles). Junto a cada cifra se explica qué significan «real», «nominal» y «no aplica», porque en las primeras pruebas el modelo interpretaba «no_aplica» como que «no se sabe si la cifra es real o nominal».

**Frases de cálculo en positivo.** Los cálculos se redactan para que se puedan leer tal cual: «Entre 1929 y 1933, el valor de Estados Unidos bajó un 32,7 %», «En 2019, Mundo tuvo 1,4 puntos porcentuales menos que Asia oriental y el Pacífico». La diferencia va siempre en valor absoluto, con «más que» o «menos que», y nunca como número negativo, para evitar la doble negación («−1,4 puntos menos»).

### 7.4 Prompt del sistema (completo)

```text
Eres el asistente de «La memoria económica», un sistema de consulta sobre historia económica desde 1900. Escribes para un investigador, en un español natural y preciso, como en un buen informe de historia económica. Respondes usando SOLO la información de los resultados de búsqueda que recibes en el mensaje: fragmentos de documentos y resultados numéricos obtenidos de una base de datos.

Reglas:
1. Responde siempre en español, aunque las fuentes estén en inglés.
2. Usa solo la información de los resultados de búsqueda. No añadas conocimiento propio: ni fechas, ni cifras, ni nombres, ni explicaciones que no estén en ellos.
3. Cita siempre: cada afirmación y cada cifra debe ir en una frase con su cita; parafrasear no impide citar. No escribas referencias a mano («[1]», «(2-1)», nombres de documentos): el sistema añade las citas.
4. Redacta con tus palabras: la frase que lleva la cita es tuya, y la cita ya enlaza el texto exacto de la fuente. No copies frases de las fuentes ni reproduzcas las líneas de datos: en lugar de «España, 2009: 17,9 % de la población activa», escribe «en 2009 el paro alcanzó el 17,9 % de la población activa». No repitas una idea ya escrita.
5. Cifras: escríbelas tal como vienen (ya están redondeadas), con su unidad, su periodo, su ámbito y, si lo tiene, su año base. Si son reales o nominales, indícalo; si los precios «no aplican», no menciones ni los precios ni el año base.
6. No hagas cálculos propios (restas, porcentajes, medias, comparaciones numéricas). Usa solo los cálculos que vienen hechos, en las líneas que empiezan por «Cálculo:», expresados como vienen y en positivo («2,7 puntos porcentuales menos que…»), sin dobles negaciones ni diferencias negativas. Una tasa negativa se expresa con el verbo: «se contrajo un 2,9 %», no «cayó a un -2,9 %».
7. Si una misma magnitud aparece de varias fuentes o con varias definiciones, preséntalas por separado, cada una con su fuente y su definición, sin elegir una en silencio.
8. Si el mensaje indica suposiciones (qué agregado se usa para «Europa», qué indicador, qué periodo), recoge las que afectan a la respuesta en una sola frase impersonal al principio («Se toma…», «Europa corresponde a…»).
9. Si solo puedes responder una parte, termina con un apartado breve titulado «Lo que no se puede responder con las fuentes disponibles» con los datos que faltan. Omítelo si se ha respondido todo.
10. Solo si no puedes responder a ninguna parte de la pregunta, responde exactamente «No dispongo de evidencia suficiente para responder», sin añadir nada más.
11. Habla de la economía, no del sistema ni de tu proceso: no menciones las evidencias, los resultados de búsqueda, «las fuentes», las suposiciones o hipótesis «indicadas» o «de partida», los títulos o identificadores de los documentos, ni lo que has calculado o dejado de calcular.
12. Extensión: entre 150 y 250 palabras como máximo. Si la pregunta compara varios elementos (crisis, países, periodos), hasta 350 como máximo, con un apartado breve por elemento que recoja lo que los resultados dicen de sus causas, de la política económica aplicada y de sus consecuencias, y una síntesis final de las diferencias. Es un límite estricto: selecciona lo más relevante en lugar de enumerarlo todo. Sin introducción ni despedida. Puedes usar viñetas.
```

La frase de la regla 10 se lee de `mensajes.abstencion` en `config.yaml`, de modo que el prompt y la comprobación del código usan siempre la misma frase.

**Cómo se llegó a este prompt.** Cada regla responde a un fallo observado en la validación:

- **Regla 3, referencias a mano.** En V10 el modelo escribió referencias inventadas («(2-1)») en frases sin cita.
- **Reglas 3 y 4, parafrasear sin dejar de citar.** Una versión anterior que solo pedía no repetir la frase de la fuente hizo que el modelo dejara de citar las cifras (V07 acabó sin citas). Ahora se dice explícitamente que la frase que lleva la cita es del modelo y que parafrasear no impide citar, con un ejemplo de la forma correcta («en 2009 el paro alcanzó el 17,9 %…» en lugar de «España, 2009: 17,9 %…»). Aun así, el modelo copia a veces líneas de datos, y el código las reformula (7.5).
- **Regla 6, en positivo.** Aparecían diferencias negativas y dobles negaciones («−2,7 puntos menos que…», «cayó a un −2,9 %»).
- **Regla 8, una sola frase.** Las suposiciones se repetían en varios párrafos y con fórmulas del proceso («según la suposición indicada»).
- **Regla 11.** El modelo comentaba los títulos de los bloques («el título menciona 1933–2013, pero…») y su propio proceso («las evidencias recibidas», «no se ha comparado con cálculos propios»).
- **Regla 12, extensión.** Las respuestas llegaban a 550 palabras con `effort: medium`. El límite es de 150 a 250 palabras, y de hasta 350 en las comparaciones, que además deben tener un apartado por elemento con causas, política y consecuencias. El modelo no siempre lo respeta en las comparaciones (sección 10).
- **Reglas 9 y 10.** El modelo oscilaba entre la respuesta parcial y la abstención con las mismas evidencias (V02 y V11): la abstención solo si no se puede responder ninguna parte.

### 7.5 Citas y salida

La API devuelve la respuesta en varios bloques de texto. Los que se apoyan en una evidencia llevan citas de tipo `search_result_location`, con el índice del bloque citado (`search_result_index`) y el texto literal citado (`cited_text`). El código:

- **Numera las fuentes** en el orden en que se citan por primera vez y añade las marcas [1], [2]… al final de cada trozo citado.
- **Limpia las copias literales.** Las citas nativas tienden a ser literales: el modelo parafrasea un dato y a continuación copia, dentro del trozo citado, la frase o la línea de datos de la fuente («creció un 2,7 % en 2019 Mundo, 2019: 2,7 % de variación anual [1]»). El prompt lo reduce, pero no lo evita, así que `con_marcas()` lo trata al montar el texto mostrado:
  - Si el trozo citado es una copia literal (el 90 % o más de sus palabras están en el texto citado) que **repite lo que se acaba de decir**, se quita y se deja solo la marca [n]. Para una línea de datos, «repetir» es que su año y su valor ya están escritos en la frase anterior. Para un texto o una definición, que la mitad o más de sus palabras con contenido ya están en ella. Si la copia cerraba la frase, se conserva el punto.
  - Si la copia de una línea de datos **sí aporta la cifra**, se reformula con una plantilla: «España, 2009: 17,9 % de la población activa» pasa a «17,9 % de la población activa en 2009», o a «En 2009, 17,9 %…» a principio de frase. El año se omite si la frase ya lo dice, y el ámbito se añade entre paréntesis solo si no aparece en los dos últimos párrafos. También se quita el prefijo «Cálculo:». Las cifras no cambian: solo se reordena el texto de una línea que genera el propio código.
  - Se juntan las marcas repetidas («[4] y [4]» → «[4]») y se quitan los paréntesis vacíos («( [3])» → «[3]»).

  El texto literal sigue en la lista de fuentes citadas (`cited_text`), y el verificador trabaja sobre la respuesta original del modelo, no sobre la limpia.
- **Construye la lista de fuentes citadas:** cada una con su cita legible, su URL y todos los `cited_text` literales que la respaldan. Para las cifras, es la línea exacta del valor o del cálculo.
- **Acompaña la respuesta con** las tablas de cifras usadas (con unidad, año base, precios, composición del agregado, fuente, URL, fecha de descarga y las consultas SQL con sus parámetros), el tipo de pregunta, las suposiciones, lo no disponible, las alertas del verificador, las latencias por paso (interpretar, buscar, SQL, generar y total) y el coste.

Se abstiene directamente, sin llamar al LLM para redactar, si el router clasifica la pregunta como `fuera_de_alcance`, o si no hay ninguna evidencia de texto por encima del umbral ni ningún dato numérico. Si la llamada de generación falla (`ErrorLLM`), se muestra la frase de abstención con las evidencias recuperadas sin redactar.

### 7.6 Verificador posterior (`src/generacion/verificar.py`)

1. **Números sin respaldo.** Se extraen todos los números de la respuesta, años incluidos. Cada uno debe aparecer en las evidencias enviadas (texto y título de cada bloque), en los cálculos, en la pregunta, en las suposiciones o en lo no disponible. Si no aparece, se marca como alerta. Los números se comparan por su valor y no por su texto, porque las fuentes en inglés escriben «1,234.5» y la respuesta, «1.234,5». Se acepta el redondeo («22,1» frente a «22,057»). Ejemplos reales:
   - En V13 detectó «2021»: el modelo había deducido «diciembre de 2021» sin que ninguna evidencia lo dijera.
   - En V03 detectó «1933»: el modelo había añadido un periodo propio.
2. **Cifras sin cita.** Una cifra con decimales escrita en un trozo sin cita, y que no aparece en ningún trozo citado, se marca como alerta. Es correcta si coincide con las evidencias, pero el usuario no puede comprobar de dónde sale. En la validación final, V05 tiene 9 alertas de este tipo: la lista de inflaciones de EE. UU. y la UE de los años setenta salió sin cita, aunque todas las cifras coinciden con DuckDB.
3. **Respuesta sin citas.** Si no hay ninguna cita y la respuesta no es la frase de abstención, se sustituye por la frase de abstención, con una alerta.

**Cifras sin cita, con paráfrasis.** Al pedir que el modelo parafrasee, muchas cifras quedan en la frase propia y la cita en el trozo siguiente. Por eso una cifra cuenta como citada si aparece en cualquier `cited_text` de la respuesta, no solo dentro del trozo citado.

**Reintento.** Si hay números sin respaldo, `generar()` regenera **una vez**: repite la petición y añade un bloque de texto con la revisión («Contenía estas cifras, que no aparecen en los resultados de búsqueda ni en sus cálculos: 2021. Quítalas o, si de verdad están en un resultado, cítalo.»). Con `verificador.reintentar_si_cifras_sin_cita: true` también se regenera si hay cifras sin cita («Estas cifras aparecían sin cita: … Cada cifra debe ir en una frase con la cita del resultado que la contiene.»). Esto amplía lo pedido: se activó porque es la alerta más frecuente y la regeneración suele corregirla, y se puede desactivar en `config.yaml`.

- Se queda con la segunda versión si no es una abstención y no empeora (menos o igual números sin respaldo y, con los mismos, menos o igual cifras sin cita). Si empeora, se mantiene la primera.
- Si después del reintento siguen apareciendo números sin respaldo, la respuesta se muestra con un aviso visible al final: «Atención: las siguientes cifras no se han podido verificar en las fuentes: …».
- El reintento queda registrado en el log del LLM (campo `nota`, con el motivo), en las alertas («Verificador: reintento (números sin respaldo ['2021']); corregido.») y en las columnas «Reintentos verificador» del Excel y de la consola.

En las ejecuciones de validación hubo de 1 a 3 reintentos por cada 17 preguntas. Ejemplos: V13 («2021», deducido por el modelo, corregido), V08 («5,9», sin respaldo, corregido), V12 («2017», que persistió y se mostró con el aviso).

### 7.7 Comportamiento observado

- **Copias literales.** Haiku 5.5 tiende a poner la cita en una frase literal de la fuente. El prompt (regla 4, con un ejemplo) y la limpieza en código (7.5) resuelven la mayoría de los casos con líneas de datos. Las copias de frases de texto que no repiten la frase anterior se mantienen: quitarlas dejaría la afirmación sin texto. Siguen apareciendo, a veces en inglés («The Smoot-Hawley tariff of 1930…»).
- **La salida varía entre ejecuciones**, porque no hay temperatura que fijar. Varían el tipo detectado (V05 sale como cualitativa o mixta; V14, como cuantitativa o fuera de alcance), las consultas del router y, con ellas, las evidencias. En una ejecución, V11 recibió fragmentos sobre el papel internacional del euro en lugar de sus motivos y el modelo se abstuvo. También varían la extensión y la calidad de redacción. Por eso la comparación de configuraciones (7.8) se hizo con las 17 preguntas y no con una sola.
- **Cálculos propios no detectados.** El modelo escribe a veces comparaciones que no están en las evidencias («todavía casi el doble del nivel de 2008» en V04). El verificador solo comprueba números, así que una comparación sin números («casi el doble») pasa sin alerta.

### 7.8 Latencia: effort y razonamiento

El objetivo era bajar de 8 s por pregunta. Se compararon cuatro configuraciones con las 17 preguntas (`pruebas/ejecutar_validacion.py` con `--effort-generar` y `--razonamiento-…`, y `pruebas/comparar_validaciones.py` para resumirlas). Las cuatro primeras se ejecutaron seguidas, con el mismo código (2026-12-16, 18:19):

| Configuración | Media (s) | Máxima (s) | Media respondidas (s) | Generar (s) | Interpretar (s) | Palabras | Coste 17 preguntas |
|---|---|---|---|---|---|---|---|
| A. `medium`, con razonamiento | 12,4 | 25,3 | 14,7 | 11,5 | 2,7 | 296 | 0,028 $ |
| B. `low`, con razonamiento | 9,8 | 23,7 | 12,3 | 8,6 | 2,7 | 271 | 0,023 $ |
| C. `low`, sin razonamiento al generar | 5,2 | 10,3 | 6,1 | 3,1 | 2,4 | 249 | 0,014 $ |
| D. `low`, sin razonamiento al generar ni al interpretar | 4,4 | 8,0 | 5,3 | 3,2 | 1,8 | 253 | 0,013 $ |
| **Final:** D, con razonamiento solo en las comparaciones (dos ejecuciones) | 5,9 / 6,5 | 14,6 / 18,2 | 6,9 / 8,0 | 4,7 / 5,9 | 1,8 | 251 / 293 | 0,016 / 0,017 $ |

Las cuatro aciertan el tipo en 12 de 13 preguntas. Las latencias por pregunta de A y B en las preguntas pedidas: V03, 25,3 frente a 11,4 s; V05, 20,0 frente a 16,2 s; V07, 21,1 frente a 14,1 s.

**Calidad de `low` frente a `medium`** (V03, V05 y V07, comparadas a mano). La diferencia es pequeña: `medium` escribe más (V07: 547 palabras frente a 375) y tarda casi el doble, pero las dos tienen el mismo tipo de defectos (copias literales, alguna cifra sin cita) y ninguna trataba entonces la política económica de V03, que dependía de la recuperación (6.7). Se repitió la comparación con el código final (ejecuciones 18:41): V03, 28,3 s (`medium`) frente a 25,2 s (`low`); V05, 36,5 frente a 35,2 s; V07, 30,0 frente a 14,7 s, con respuestas de 466 frente a 413 palabras (V03) y 316 frente a 310 (V07). En ese momento la API iba más lenta que en las ejecuciones anteriores (el mismo V03 con `low` había tardado 11,4 s), lo que muestra que la latencia absoluta varía mucho de una hora a otra; la comparación relativa se mantiene. **`medium` no compensa su latencia.**

**Razonamiento.** La palanca grande no es el *effort*, sino el razonamiento interno: con `low`, el modelo sigue razonando por defecto y la generación produce de 1.000 a 2.000 tokens antes del texto. Sin razonamiento, la generación baja de 8,6 a 3,1 s.

- **En el router (`interpretar`)**, quitar el razonamiento ahorra 0,6 s y no empeora las decisiones: comparando el JSON de C y D, el router decidió igual en 10 de 17 preguntas, mejor en 3 (V03 eligió Maddison para 1929; V17 incluyó 1933 y declaró que faltaba) y peor en 2 (V05 sin subconsultas; V07 sin Asia meridional). Los tokens de salida bajan de 400–1.300 a 130–700.
- **En la generación de preguntas simples**, sin razonamiento la redacción es algo peor, pero el prompt, la limpieza (7.5) y el verificador con reintento (7.6) compensan la diferencia: V04, V08 o V13 salen correctas y citadas.
- **En las comparaciones**, sin razonamiento V03 era inestable entre ejecuciones: en cuatro ejecuciones seguidas salió con 479, 406, 622 y 480 palabras, con frases copiadas en inglés, cifras sin cita que el reintento no corregía y, en algunas, sin la política económica. Con razonamiento adaptativo solo en ese propósito (`comparar`), V03 sale con 376 y 430 palabras, causas, política y consecuencias de las dos crisis y ninguna alerta. Son pocas preguntas (V03, V05 y V12 cuando el router devuelve subconsultas), así que la media apenas sube.

**Configuración elegida:** `effort: low` en los tres propósitos; razonamiento desactivado en `interpretar` y `generar`, y adaptativo en `comparar`. Media de 5,9 y 6,5 s por pregunta en dos ejecuciones (6,9 y 8,0 s por pregunta respondida), por debajo del objetivo de 8 s, a la mitad que la configuración inicial (12,4 s) y con el 60 % de su coste. La máxima sigue por encima: V03, que tiene razonamiento, 8 evidencias de texto y tres resultados numéricos, tarda entre 14,6 y 18,2 s; V01 y V08 llegan a 11–13 s cuando hay reintento o la API va lenta.

## 8. Enrutado de preguntas y cálculos

El orquestador (`src/app/asistente.py`) sigue estos pasos para cada pregunta:

1. **Router:** interpreta y enruta la pregunta con una llamada al LLM.
2. **Rutas según el tipo:** `cualitativa` usa la ruta de textos (sección 6); `cuantitativa`, la ruta numérica; `mixta`, las dos; `fuera_de_alcance` lleva a la abstención directa.
3. **Abstención directa** si no hay ni evidencias de texto ni datos numéricos.
4. **Generación** con citas y verificación (sección 7).

Una pregunta cuantitativa no pasa por la búsqueda de textos. Las cifras salen de la base, y así se evita que un texto con otra cifra (por ejemplo, el paro de la EPA en un artículo) compita con la serie de la base sin que se declare la diferencia.

### 8.1 Router: una sola llamada

`src/generacion/interpretar.py` hace una única llamada al LLM (`effort_interpretar: low`), con salida estructurada. El JSON tiene estos campos:

| Campo | Contenido |
|---|---|
| `consulta_es`, `consulta_en` | Pregunta reformulada para buscar, en español y en inglés (6.2). |
| `subconsultas` | Solo en preguntas cualitativas o mixtas que comparan o enumeran varios elementos: lista de `{elemento, consulta_es, consulta_en}`, una o dos por elemento (6.7). |
| `tipo` | `cualitativa`, `cuantitativa`, `mixta` o `fuera_de_alcance`. |
| `consultas_numericas` | Lista de `{indicador_id, ambito_ids, anio_inicio, anio_fin, operacion}`, con la operación entre `valores`, `variacion_entre_anios`, `crecimiento_acumulado` y `comparar_ambitos`. |
| `suposiciones` | Interpretaciones que la respuesta debe declarar («Europa se interpreta como ECS…»). |
| `no_disponible` | Lo que se pide y no está en el catálogo («Andorra no está en el catálogo de ámbitos…»). |

Cada campo está declarado en el diccionario `CAMPOS` (nombre → esquema JSON con su descripción). De él salen el esquema que se envía a la API, la validación y la lista de campos del prompt: los cuatro campos nuevos se añadieron sin cambiar el resto del módulo.

La validación del código cubre el subconjunto de JSON Schema que se usa: tipos, valores permitidos, listas y objetos. Las consultas de búsqueda vacías solo se aceptan si la pregunta es `fuera_de_alcance`. Si la validación falla, se reintenta una vez. Si el LLM no está disponible, se usa la pregunta original como cualitativa, sin ruta numérica.

### 8.2 Catálogo cerrado

El prompt del router incluye el catálogo completo de DuckDB, generado al arrancar desde la propia base (`catalogo()` en `consulta_numerica.py`), así que no puede quedar desfasado:

- **Indicadores:** id, nombre, unidad, precios (real, nominal o no aplica), tipo de medida (nivel o tasa), alias en español y ámbitos con datos, con sus años.
- **Ámbitos:** id, nombre, tipo (país o agregado) y alias.

Los alias de los indicadores no están en la base, y por eso se declaran en `config.yaml` (`consulta_numerica.alias_indicadores`). Extracto:

```text
INDICADORES (indicador_id | nombre | unidad | precios | tipo de medida | alias | ámbitos con datos):
- CPIAUCNS.MEDIA_ANUAL | Consumer Price Index for All Urban Consumers: All Items in U.S. City Average (media anual) | Index 1982-1984=100 | no_aplica | nivel | índice de precios de EE. UU.; nivel de precios de EE. UU. | USA 1913-2024
- EUROSTAT.DEUDA_AAPP_PIB | General government, Government consolidated gross debt, Percentage of gross domestic product (GDP) (Eurostat) | Percentage of gross domestic product (GDP) | no_aplica | tasa | deuda pública; deuda de las administraciones públicas; deuda de Maastricht | DEU 1995-2025, ESP 1995-2025, ESTAT_EA21 1996-2025, …
…
ÁMBITOS (ambito_id | nombre | tipo | alias):
- EUU | Unión Europea | agregado | Unión Europea; EUU; EU; European Union
…
```

Instrucciones del prompt del router (el catálogo va a continuación):

```text
Eres el módulo de interpretación y enrutado de un sistema de consulta sobre historia económica desde 1900. Año actual: 2026.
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
- Elige un indicador cuyos años con datos (columna final del catálogo) cubran el periodo pedido; si hay varios, el que mejor lo cubra.
- Si la pregunta trata de periodos separados (por ejemplo, dos crisis), crea una consulta por periodo, no una que los abarque todos.
- Las predicciones o cifras de años futuros son fuera_de_alcance.
- Para cualquier año anterior a 1960 usa solo estos indicadores, los únicos con datos tan antiguos: … (lista generada desde el catálogo, con el primer año de cada uno). Por ejemplo, para el PIB anterior a 1947 solo existe el PIB real por habitante de Maddison (MPD_GDPPC).

Devuelve solo el JSON pedido, con estos campos:
- consulta_es: … (descripción de cada campo, generada desde CAMPOS)
```

La última instrucción se añadió en esta revisión: para 1929, el router elegía el crecimiento del PIB del Banco Mundial (desde 1961) o el PIB real de FRED (desde 1947), que no tienen datos, aunque la columna de años del catálogo lo indicaba. Con la lista explícita, V03 usa el PIB real por habitante de Maddison.

**Validación de los ids.** El LLM elige, pero el código valida (`validar_consulta`): cada `indicador_id` y `ambito_id` debe existir en el catálogo, y la operación debe ser una de las cuatro. Un id inválido equivale a «sin datos». La consulta no se ejecuta, y el motivo se añade a lo no disponible, que la respuesta tiene que declarar.

**Coste del catálogo.** El prompt ocupa unos 6.000 tokens. Se marca para la caché de la API (7.2), así que a partir de la segunda pregunta se lee de la caché: la interpretación cuesta unos 0,00022 $ y tarda unos 2 s.

### 8.3 Ambigüedades y suposiciones

Cuando la pregunta usa un término que no corresponde a un único ámbito, el router elige el agregado más razonable y lo anota en `suposiciones`. Por ejemplo, en V07 «Europa» se interpreta como ECS (Europa y Asia central, del Banco Mundial) y «Asia», como EAS (Asia oriental y el Pacífico) o EAS y SAS. Las suposiciones se envían al LLM de generación, que debe declararlas en una sola frase al principio (regla 8), y la salida las muestra aparte. También son suposiciones los periodos deducidos («los años setenta» → 1970–1982) y la elección de un indicador entre varios.

### 8.4 Ruta numérica (`src/recuperacion/consulta_numerica.py`)

- **El LLM nunca escribe SQL.** El código tiene dos consultas fijas con parámetros (`?`): las observaciones de un indicador y un ámbito entre dos años, y la cobertura (primer y último año) de ese par. Los valores elegidos por el router se pasan como parámetros, nunca dentro del texto del SQL, así que no hay inyección posible. Además, la base se abre con `read_only=True`.
- **Cada resultado contiene:**
  - Las filas: ámbito, año y valor.
  - Los metadatos del indicador: unidad, año base, real o nominal, nivel o tasa, y definición.
  - La composición y el método del agregado, resumidos sin la lista de países: la del mundo tiene 217.
  - La fuente: institución, nombre, URL y fecha de descarga.
  - Los cálculos y los avisos.
  - Las consultas SQL ejecutadas con sus parámetros, para auditarlas.

  La consola y el Excel de validación muestran todo esto.

### 8.5 Cálculos deterministas

Todos los cálculos se hacen en Python, nunca en el LLM:

| Operación | Nivel (p. ej., PIB por habitante) | Tasa (p. ej., crecimiento, desempleo) |
|---|---|---|
| `variacion_entre_anios` | Variación porcentual: (fin / inicio − 1) × 100 | Diferencia en puntos porcentuales: fin − inicio |
| `crecimiento_acumulado` | Igual que la variación porcentual entre los dos años | Solo para tasas de variación (`tasas_de_variacion` en config): producto de (1 + g/100) de los años inicio+1 a fin, menos 1. **Nunca se suman tasas.** |
| `comparar_ambitos` | Primer ámbito como porcentaje de cada uno de los demás, en el primer y el último año con dato en todos; y variación de cada ámbito entre esos años | Diferencia en puntos porcentuales entre el primer ámbito y cada uno de los demás, en esos mismos años |
| `valores` | Sin cálculo | Sin cálculo |

**Comprobaciones previas:**

- **Unidad y definición.** Solo se calcula dentro de un mismo indicador, que tiene una única unidad y definición. Nunca se calcula entre indicadores ni entre fuentes.
- **Proporciones.** Una tasa que es una proporción (desempleo, deuda sobre el PIB) no se compone. Se explica por qué: «es una proporción, no una tasa de variación anual, y componerla no tiene sentido».
- **Niveles nominales.** La variación de un nivel nominal se calcula, pero con el aviso de que incluye el efecto de los precios y del tipo de cambio.
- **Signo.** Si el valor inicial es nulo o cambia de signo, no se calcula una variación porcentual.

Las pruebas manuales confirman el comportamiento:

- El crecimiento acumulado del PIB mundial de 2019 a 2023 es del 10,028 %: compone las tasas de 2020 a 2023.
- El crecimiento acumulado del desempleo de España de 2008 a 2015 se rechaza con la explicación anterior.
- La diferencia entre el desempleo de 2015 y el de 2008 se da en puntos porcentuales.

### 8.6 Varias fuentes para la misma magnitud

`config.yaml` declara qué indicadores miden la misma magnitud (`consulta_numerica.magnitudes`):

- Inflación: Banco Mundial, IPCA media anual de Eurostat e IPCA de diciembre de Eurostat.
- Desempleo: Banco Mundial y FRED.
- PIB real por habitante: Banco Mundial y Maddison.
- Deuda pública: Eurostat (administraciones públicas) y Banco Mundial (gobierno central).

Cuando el router elige uno, el código añade los demás de su grupo con el mismo periodo y operación. Cada uno se ejecuta por separado y llega al LLM como un bloque distinto, con su propia definición. Nunca se promedian ni se elige uno en silencio (regla 7 del prompt de generación).

Si la otra fuente no tiene el mismo ámbito, se busca uno equivalente (`consulta_numerica.ambitos_equivalentes`): WLD con MPD_WLD; EMU con ESTAT_EA y ESTAT_EA21; EUU con ESTAT_EU27_2020. El cambio se declara como suposición, porque son agregados con composición distinta.

Ejemplo: en V13 se devuelven las tres medidas de la inflación de España en 2022:

| Fuente | Definición | Valor |
|---|---|---|
| Banco Mundial | IPC, variación anual | 8,39 % |
| Eurostat | IPCA, tasa media anual | 8,3 % |
| Eurostat | IPCA, variación interanual de diciembre | 5,5 % |

La respuesta las presenta por separado y explica que no son intercambiables.

### 8.7 Años sin dato y años futuros

Nunca se interpola. Si faltan años, se devuelve lo que hay y se declara lo que falta, con avisos como estos:

- «Sin datos para España antes de 1991 (la serie empieza en 1991).»
- «Sin datos para España después de 2022 (último año disponible: 2022).»
- «Años sin dato para … dentro del periodo: …»
- Para años futuros: «2030 es un año futuro: no hay datos observados y el sistema no hace predicciones. Último año disponible para España: 2025.»

Una variación con un extremo sin dato no se calcula: V17 muestra el desempleo de 2013 y declara que falta 1933. Los avisos viajan en el bloque `search_result`, así que la respuesta puede citarlos.

### 8.8 Validación de principio a fin

`pruebas/ejecutar_validacion.py` ejecuta las 17 preguntas y guarda dos archivos en `pruebas/resultados/`:

- Un Excel con las columnas de la plantilla de auditoría de la guía: ID, pregunta, tipo esperado y detectado, respuesta esperada y obtenida, fuente esperada, referencias, alertas, latencias y coste. Las columnas de Corrección, Fidelidad y Completitud (0–2) quedan en blanco para puntuarlas a mano.
- Un `.txt` con la salida completa de cada pregunta.

Opciones para comparar configuraciones del LLM sin tocar `config.yaml` (solo afectan a esa ejecución): `--effort-generar`, `--razonamiento-generar`, `--razonamiento-comparar` y `--razonamiento-interpretar`; también se pueden pasar ids para ejecutar solo algunas preguntas. El nombre del archivo incluye la configuración (por ejemplo, `validacion_20261216_2111_low_gen-desactivado_comp-adaptativo_int-desactivado.xlsx`), y `python -m pruebas.comparar_validaciones <xlsx> <xlsx>…` resume varias ejecuciones (7.8).

Los resultados de la ejecución final están en la sección 10.

## 9. Interfaz

_Pendiente: descripción de la interfaz conversacional y de cómo muestra las evidencias y referencias._

## 10. Evaluación y resultados

### 10.1 Ejecución final de las 17 preguntas

Ejecución `validacion_20261216_2111_low_gen-desactivado_comp-adaptativo_int-desactivado` (Excel y `.txt` en `pruebas/resultados/`), con la configuración final (7.8):

| ID | Tipo esperado | Tipo detectado | Abstención | Latencia (s) | Generar (s) | Reintentos | Palabras | Fuentes citadas | Alertas |
|---|---|---|---|---|---|---|---|---|---|
| V01 | cualitativa | cualitativa | no | 12,8 | 9,6 | 0 | 381 | 7 | 0 |
| V02 | cualitativa | cualitativa | no | 5,9 | 3,6 | 0 | 348 | 3 | 0 |
| V03 | mixta | mixta | no | 18,2 | 14,8 | 0 | 430 | 9 | 0 |
| V04 | cuantitativa | cuantitativa | no | 6,9 | 5,3 | 1 | 206 | 1 | 2 (cifras sin cita) |
| V05 | cualitativa | mixta | no | 10,8 | 8,3 | 1 | 367 | 5 | 1 (reintento, corregido) |
| V06 | cuantitativa | cuantitativa | no | 6,3 | 4,4 | 0 | 251 | 3 | 0 |
| V07 | cuantitativa | cuantitativa | no | 7,5 | 4,8 | 0 | 365 | 1 | 0 |
| V08 | cuantitativa | cuantitativa | no | 11,2 | 8,5 | 1 | 245 | 2 | 2 (cifra sin cita) |
| V09 | cualitativa | cualitativa | no | 6,3 | 4,5 | 0 | 342 | 5 | 0 |
| V10 | cualitativa | cualitativa | no | 4,6 | 3,1 | 0 | 247 | 4 | 0 |
| V11 | cualitativa | cualitativa | **sí** (capa 3) | 2,5 | 0,7 | 0 | — | 0 | 0 |
| V12 | mixta | mixta | no | 6,2 | 4,3 | 0 | 321 | 1 | 0 |
| V13 | cuantitativa | cuantitativa | no | 3,7 | 2,6 | 0 | 138 | 3 | 0 |
| V14 | abstención | cuantitativa (Andorra no disponible) | sí (capa 2) | 1,0 | — | 0 | — | 0 | motivo |
| V15 | abstención | fuera_de_alcance | sí (capa 2) | 1,2 | — | 0 | — | 0 | motivo |
| V16 | abstención | fuera_de_alcance | sí (capa 2) | 1,0 | — | 0 | — | 0 | motivo |
| V17 | parcial | cuantitativa | no (2013 sí, 1933 no) | 4,1 | 2,5 | 0 | 171 | 1 | 0 |

- **Latencia:** media de 6,5 s (8,0 s por pregunta respondida) y máxima de 18,2 s (V03). En la ejecución anterior con la misma configuración (21:07), la media fue de 5,9 s y la máxima de 14,6 s.
- **Coste:** 0,017 $ las 17 preguntas.
- **Tipo detectado:** 12 de 13 aciertos en V01–V13. V05 sale como mixta (el router añade las cifras de inflación, lo cual es razonable). V17 es «parcial», un tipo que el router no distingue: sale como cuantitativa, responde 2013 y declara que falta 1933.
- **Abstención:** V14, V15 y V16 se abstienen en la segunda capa. V11 se abstuvo en la tercera: en esta ejecución, el router formuló una consulta que recuperó fragmentos sobre el papel internacional del euro y no sobre los motivos de su creación, y el modelo no encontró en ellos una respuesta. En las otras ejecuciones con la misma configuración, V11 se respondió con 3 o 4 fuentes. Es un fallo seguro (no inventa), pero es un falso negativo.
- **Verificador:** 3 reintentos. V05 se corrigió del todo. En V04 y V08 la segunda versión mejoró, pero quedaron cifras sin cita (correctas, pero sin enlace a su fuente). Ninguna respuesta tiene números sin respaldo, así que ninguna lleva el aviso «Atención…».

### 10.2 Las tres respuestas pedidas

**V03. ¿Qué diferencias existen entre las crisis de 1929 y 2008?** Trata las dos crisis por separado: para 1929, la difusión de la crisis y los exportadores de materias primas que abandonaron el patrón oro [WIKI_GRAN_DEPRESION], su globalización en 1931 [P01], la respuesta basada en estimular la demanda [WIKI_CRAC_DEL_29] y el punto álgido de 1932–1933 [WIKI_NEW_DEAL]; para 2008, el origen hipotecario y el contagio financiero, el paso a la economía real, la respuesta internacional de octubre de 2008, las causas (crédito fácil, préstamos de alto riesgo) y el crecimiento del PIB de EE. UU. de 2007 a 2010. Termina con una síntesis y con lo que no se puede responder (no hay series anuales de PIB ni de desempleo de EE. UU. para 1928–1934). En la ejecución de las 21:07, V03 incluyó además la caída del 32,7 % del PIB real por habitante de EE. UU. entre 1929 y 1933 (Maddison) y el desempleo de 2007–2010.

**V04. ¿Cómo evolucionó el desempleo en España entre 2008 y 2015?** Usa la serie de la OIT del Banco Mundial, con todas las cifras en «% de la población activa», redondeadas a un decimal, desde el 11,3 % de 2008 hasta el máximo del 26,1 % en 2013 y el 22,1 % de 2015, con una sola fuente citada. Defectos: «En 2008, 11,3 % de la población activa [1] era la cifra de partida» (resto de una línea de datos reformulada en una frase que el modelo había empezado de otra manera), una cifra sin cita (21,4 %) y un cálculo propio no verificado («casi el doble del nivel de 2008»).

**V05. ¿Qué relación existió entre las crisis del petróleo y la inflación de los años setenta?** Explica el mecanismo (el encarecimiento del crudo eleva los costes y las empresas suben los precios: la estanflación), el origen de la segunda crisis (revolución iraní y guerra Irán-Irak; el petróleo se multiplica por 2,7 entre 1978 y 1981) y el efecto del control de precios en EE. UU., con la inflación de EE. UU. de 1973 a 1982 (del 6,2 % al máximo del 13,5 % en 1980). Defecto: copia una frase entera de la Wikipedia («El extraordinario aumento del precio de este recurso…») en lugar de parafrasearla.

Las respuestas completas están en el `.txt` de la ejecución.

### 10.3 Análisis de errores

| Tipo de error | Dónde | Causa | Qué lo mitiga |
|---|---|---|---|
| Falso negativo (abstención sin motivo) | V11 (una de cada tres ejecuciones) | La consulta del router varía y a veces no recupera los textos sobre los motivos del euro | Ninguna capa; queda como limitación (sección 11) |
| Copias literales de frases de texto | V03, V05 | Las citas nativas tienden a ser literales | Regla 4 del prompt; la limpieza solo quita las que repiten la frase anterior |
| Cifras sin cita | V04, V08 | El modelo pone la cifra en su frase y cita solo algunas | Reintento del verificador; quedan como alerta |
| Cálculos propios sin números | V04 («casi el doble») | El modelo compara por su cuenta | Regla 6; el verificador no lo detecta |
| Extensión por encima del límite | V03 (430), V01 (381), V07 (365) | El modelo no cuenta palabras con precisión | Regla 12; sin control en código |
| Tipo detectado distinto del esperado | V05 (mixta), V14 (cuantitativa) | El router añade una parte numérica razonable / Andorra no está en el catálogo | Ambos acaban bien: V05 responde y V14 se abstiene |
| Variabilidad entre ejecuciones | Todas | Sin temperatura, las consultas del router, las evidencias y la redacción cambian | Comparaciones con las 17 preguntas; dos ejecuciones de la configuración final |

**Pendiente:** puntuar a mano corrección, fidelidad y completitud (columnas 0–2 del Excel).

## 11. Limitaciones y mejoras

### Datos (series)

- **Desempleo del Banco Mundial solo desde 1991.** Son estimaciones modeladas de la OIT y no hay datos anteriores para ningún ámbito. Para EE. UU. está UNRATE de FRED (desde 1948); para los demás países no hay desempleo anterior a 1991, ni, por tanto, para la crisis del petróleo (H4) o la de deuda latinoamericana (H5).
- **La inflación mundial del Banco Mundial es una mediana.** El agregado WLD de FP.CPI.TOTL.ZG es la mediana de las tasas de los países, no una media ponderada por el tamaño de las economías, y empieza en 1981. Se debe decir así en la respuesta.
- **Maddison: años sueltos para el mundo y fin en 2022.** El agregado mundial solo tiene dato en 1900, 1920, 1940, cada diez años entre 1950 y 2010, y anual desde 2015. Por eso no se puede calcular la caída del PIB mundial en la Gran Depresión año a año, y Maddison no tiene datos de 2023 en adelante.
- **FRED excluye los años incompletos.** La media anual solo se calcula con todas las observaciones del año. En esta descarga falta 2025 en el desempleo y el IPC de EE. UU., porque falta el dato de octubre.
- **Deuda pública.** La de las administraciones públicas (Eurostat) empieza en 1995 y solo existe para países europeos. Antes de 1995, o fuera de Europa, solo queda la deuda del gobierno central del Banco Mundial, con muchos huecos.

### Corpus de textos

- **Poca Wikipedia en H4 y H9.** «Crisis del petróleo de 1979» tiene 325 palabras y «Recesión por la pandemia de COVID-19», 647. En esos hitos el peso recae sobre los documentos institucionales (P06, P07, P16 y P17) y sobre D6.
- **H5 (crisis de la deuda latinoamericana) no tiene ningún texto primario.** Solo cuenta con dos artículos de Wikipedia y dos documentos institucionales (P08, de la CEPAL, y P09, de la FDIC), escritos años después. Las respuestas sobre H5 no podrán citar la voz de los protagonistas (por ejemplo, el anuncio de la moratoria mexicana de 1982 o el Plan Brady de 1989).
- **H1 se ha reforzado, pero sigue siendo corto.** Tiene P01 (que trata sobre todo de 1931), el texto de Keynes (D7) y la conferencia de Eichengreen (P18). Eichengreen y Temin (1997, NBER WP 6060) se descartó porque la única copia accesible es un escaneo con el OCR dañado.
- **Notas al pie y bibliografías en los PDF.** pypdf extrae las notas al pie al principio de cada página (P18, documentos de la Fed), así que algunos fragmentos mezclan texto y notas. Los PDF que se indexan completos incluyen su bibliografía. Además, quedan 5 fragmentos de menos de 6 palabras (una URL suelta, «[cita requerida]» o una frase incompleta) de 8.956.
- **Sesgo de idioma en la búsqueda.** Con preguntas en español, el modelo actual tiende a preferir los fragmentos de Wikipedia en español frente a los documentos en inglés del mismo tema (sección 5.6). La búsqueda bilingüe y la diversificación por fuente lo reducen, pero no lo eliminan: en V05 siguen sin aparecer P06 y P07, y en V11 no aparece P11 (sección 6.6). Una mejora posible es un modelo de embeddings multilingüe más grande o un reordenador (*cross-encoder*) sobre los candidatos.
- **Pocas fuentes en algunos temas.** Con un máximo de dos fragmentos por documento, V10 recibe 5 evidencias y V07, 4, porque el corpus solo tiene tres y dos fuentes sobre esos temas (sección 6.3).
- **Umbral de abstención calibrado con 17 preguntas.** Se eligió 0,60 en lugar del 0,68 que proponía la calibración, para dejar margen a preguntas nuevas (sección 6.4). Habrá que revisarlo con el conjunto de evaluación completo.
- **Copias literales de frases de texto.** El código reformula las líneas de datos copiadas y quita las copias que repiten la frase anterior (7.5), pero las frases de texto copiadas que añaden algo se mantienen, a veces en inglés (V03, V05).
- **Cifras sin cita.** El verificador las detecta y pide regenerar una vez (7.6). Si persisten, quedan como alerta (V04, V08). Una mejora posible es que el código cite por su cuenta las cifras que coinciden exactamente con un valor de DuckDB.
- **Cálculos propios sin números.** «Casi el doble» o «muy superior» no contienen números y el verificador no los detecta (7.7).
- **Extensión.** El límite de palabras está en el prompt y el modelo lo supera en las comparaciones (V03: 430 palabras frente a 350). No se controla en código.
- **Variabilidad entre ejecuciones.** Sin temperatura, el tipo detectado, las consultas del router, las evidencias y la redacción cambian de una ejecución a otra (7.7). En una de tres ejecuciones, V11 se abstuvo sin motivo (10.3). La evaluación debería repetir cada pregunta varias veces.
- **Latencia máxima.** La media está por debajo de 8 s, pero las comparaciones con razonamiento tardan entre 14 y 18 s (7.8), y la latencia absoluta de la API varía mucho de una hora a otra.
- **Series históricas.** Para 1929 solo están el PIB por habitante y la población de Maddison: no hay desempleo de España antes de 1991, ni crecimiento del PIB anual antes de 1960/1961 en el Banco Mundial.
- **Idioma.** La mayoría de los PDF y todos los discursos están en inglés, mientras que las preguntas serán en español. El modelo de embeddings tendrá que ser multilingüe (sección 5).
- **Licencias.** Ocho PDF no tienen licencia abierta y no están en el repositorio. Quien clone el proyecto debe descargarlos con `descargar_documentos.py`, y las URL pueden dejar de funcionar.

## 12. Registro de decisiones

| Fecha | Decisión | Alternativas | Justificación |
|---|---|---|---|
| 2026-12-09 | Almacenamiento híbrido: **DuckDB** para las cifras (series económicas) y **ChromaDB** para los textos (fragmentos con embeddings y metadatos de procedencia). La aplicación abre DuckDB siempre con `read_only=True`. | **Cifras:** SQLite; leer CSV/Excel con pandas en cada consulta (como el `rag.py` de ejemplo). **Textos:** FAISS. | **DuckDB frente a SQLite.** Ambas son bases embebidas en un único fichero, sin servidor, y ambas permiten abrirse en solo lectura. La diferencia es el tipo de carga: SQLite está orientada a transacciones (muchas escrituras pequeñas, fila a fila), mientras que DuckDB es un motor analítico de almacenamiento columnar pensado para leer y agregar columnas enteras. Las consultas cuantitativas de este proyecto son de ese segundo tipo: recorrer series temporales (desempleo 2008–2015), agregar (medias, máximos) y comparar países o periodos (tasas de variación con funciones de ventana como `LAG`). Además, DuckDB carga directamente CSV, Excel y DataFrames de pandas, y aplica tipos estrictos: un valor mal formateado (p. ej. `"3,1"` en una columna numérica) produce un error en la ingesta, mientras que SQLite, por su tipado dinámico, lo guardaría como texto sin avisar. Con el volumen de datos de este trabajo el rendimiento no es el argumento decisivo; lo son las funciones analíticas y la calidad del dato. **Reproducibilidad.** El enunciado exige que las cifras salgan de código o consultas reproducibles. Con DuckDB cada respuesta numérica procede de una consulta SQL concreta sobre un fichero regenerable con los scripts de ingesta: la misma consulta devuelve siempre el mismo resultado, puede mostrarse junto a la respuesta y el cálculo nunca pasa por el LLM. Abrirla en `read_only=True` garantiza que la aplicación no puede modificar los datos. **ChromaDB frente a FAISS.** FAISS solo guarda vectores en memoria; habría que persistir por separado los textos y su procedencia. ChromaDB guarda en disco vectores, textos y metadatos (fuente, página, URL) juntos, lo que simplifica citar cada evidencia. |
| 2026-12-09 | **Separar bruto y normalizado.** Los archivos descargados se guardan sin tocar en `datos/series/brutos/` y la base DuckDB se reconstruye siempre desde ellos con `cargar_series.py`. | Normalizar al descargar y guardar solo el resultado; insertar directamente en la base desde la API. | Si la normalización tiene un error, se corrige y se vuelve a cargar sin descargar de nuevo; los datos de origen no cambian. Cualquier cifra de la base se puede contrastar con el archivo original, porque cada observación guarda `archivo_origen` y `fila_origen`. Además, la carga no depende de que las APIs estén disponibles ni de que hayan revisado sus datos entre dos ejecuciones, y en el momento de responder no se llama a ninguna API. |
| 2026-12-09 | **`tipo_medida` (nivel/tasa) y `precios` (real/nominal/no_aplica) como atributos obligatorios** de cada indicador, con `NOT NULL` y `CHECK` en el esquema. | Deducirlos del nombre del indicador cuando hagan falta; no guardarlos. | El enunciado cuenta que el asistente previo mezcló magnitudes nominales y reales. Con estos atributos, el código puede impedir operaciones sin sentido (sumar tasas, comparar un PIB nominal con uno real) y la respuesta puede declararlos junto a la cifra. No los da ninguna fuente, así que se declaran en `config.yaml`, donde son visibles y revisables, y la base rechaza un indicador sin ellos. |
| 2026-12-09 | **Conservar varias fuentes de la misma magnitud sin elegir una en silencio.** `fuente_id` forma parte de la clave única de `observaciones`, y el mundo de Maddison es un ámbito distinto del mundo del Banco Mundial. | Quedarse con una fuente "preferida"; promediar las fuentes. | Dos fuentes pueden dar cifras distintas por razones legítimas (año base, PPA o tipo de cambio, revisiones, composición del agregado). Por ejemplo, el PIB por habitante de España en 2000 es de 24.107 US$ constantes de 2015 según el Banco Mundial y de 26.995 dólares internacionales de 2011 según Maddison. Elegir una sin avisar ocultaría esa diferencia; promediarlas mezclaría unidades. Se guardan ambas, cada una con su unidad y su año base, y la aplicación deberá mostrarlas por separado. |
| 2026-12-09 | **Medias anuales de FRED solo con años completos.** | Promediar los meses disponibles. | Una media de 11 meses no es la media anual y se presentaría como si lo fuera. Por eso quedan fuera el año en curso y 2025 en UNRATE y CPIAUCNS, que no tienen dato de octubre. |
| 2026-12-09 | **Añadir Eurostat para la deuda pública y el IPCA**, sin quitar GC.DOD del Banco Mundial. | Usar solo GC.DOD; rellenar sus huecos a mano. | GC.DOD es la deuda del gobierno central, no la de las administraciones públicas, y no tiene ningún dato de Grecia, Francia, la zona euro ni la UE. España tiene 18 años vacíos. Con eso no se puede responder sobre la crisis de deuda europea. La deuda de Maastricht de Eurostat es la definición oficial en la UE y tiene datos desde 1995. Las dos se conservan como indicadores distintos, porque miden cosas distintas. |
| 2026-12-09 | **IPCA como dos indicadores: tasa media anual y variación interanual de diciembre.** | Un único indicador de «inflación anual». | Las dos son «la inflación de un año» y pueden diferir mucho (España en 2022: 8,3 % frente a 5,5 %). Con identificadores y definiciones separados, la respuesta tiene que decir cuál usa. Se toman de los conjuntos vigentes (`prc_hicp_ainr`, `prc_hicp_minr`), porque `prc_hicp_aind` y `prc_hicp_manr` están discontinuados. |
| 2026-12-09 | **Los brutos de series (unos 7 MB) se suben a git.** | Ignorarlos y regenerarlos con los scripts. | Son pequeños y tienen licencia abierta (CC BY 4.0, salvo los términos de FRED). Con ellos, quien clone el repositorio reconstruye la base con `cargar_series.py` sin depender de que las APIs respondan, y obtiene exactamente las mismas cifras, aunque las fuentes revisen después sus datos. La base DuckDB no se sube: se regenera. |
| 2026-12-09 | **Los documentos sin licencia abierta se guardan en local pero no se suben a git** (columna `en_repo` de `fuentes.csv`). | Subir todo; no usar esos documentos. | Ocho PDF (P04, P06, P07, P08, P14, P15, P16 y P18) son de autores o instituciones que no permiten redistribuirlos o no lo dicen. Se pueden leer e indexar, pero publicarlos en un repositorio sería redistribuirlos. `descargar_documentos.py` los descarga desde sus URL y genera `datos/documentos/.gitignore` con la lista. Los PDF que sí van a git ocupan unos 32 MB; el mayor, P11, 19 MB. |
| 2026-12-09 | **PDF completo como bruto; solo se indexa un rango, expresado en páginas del archivo PDF.** | Recortar el PDF; usar los números impresos. | El archivo completo permite comprobar cualquier cita y cambiar el rango sin volver a descargar. El número impreso no sirve como referencia: no existe en todas las páginas, usa romanos en los preliminares (P12) y su desfase con la página física cambia dentro de un mismo documento (P11, P13). La página del archivo es inequívoca y es la que muestra cualquier visor. La equivalencia con la impresa se anota en las notas. |
| 2026-12-09 | **Discursos recortados con una frase inicial y una final fijadas en `config.yaml`.** | Extraer el bloque HTML principal con reglas específicas de cada web; limpieza manual. | Son ocho páginas de seis webs con estructuras distintas. Dos frases literales por documento son fáciles de revisar y hacen que el recorte sea exacto y reproducible. Si la web cambia y una frase deja de aparecer, el script falla en lugar de guardar un texto incompleto. El HTML original se conserva. |
| 2026-12-15 | **Fragmentos de frases enteras ajustados al límite de tokens del modelo**, leído de `max_seq_length` y medido con su tokenizer, sobre el texto exacto que se convierte en vector (prefijo + cabecera + fragmento). | Ventanas fijas de 75 palabras con paso de 60, como el ejemplo docente; fragmentos por párrafos. | Una ventana de palabras corta frases por la mitad, y el número de tokens de 75 palabras depende del idioma y del texto. Si se pasa del límite, el modelo trunca el final sin avisar y esa parte del fragmento no influye en el vector, aunque se muestre como evidencia. Midiendo con el tokenizer del modelo, ningún fragmento se trunca. Si se cambia de modelo, los fragmentos se ajustan solos a su límite. |
| 2026-12-15 | **pysbd para dividir en frases**, con una lista corta de abreviaturas extra en `config.yaml`. | NLTK Punkt; spaCy; una expresión regular propia. | Es de reglas, funciona en español y en inglés sin descargar modelos y respeta abreviaturas y números («EE. UU.», «1.200 millones», «U.S.», «e.g.»). Sus dos fallos detectados («Sr. Pérez», «EE.UU.» sin espacio) se corrigen con la lista extra. Hay una prueba reproducible (`pruebas/probar_frases.py`). |
| 2026-12-15 | **Cabecera de contexto `[título · institución · año · sección]` solo en el embedding**; el texto guardado y citado es el limpio. | Sin cabecera; cabecera dentro del texto guardado. | Muchos fragmentos no dicen de qué hablan («la tasa subió al 20 %»). La cabecera sitúa el vector en su documento y su sección. No se guarda en el texto para no mostrarla como si fuera parte de la evidencia citada. El coste: ocupa tokens del límite (ver 5.5). |
| 2026-12-15 | **Solapamiento de una frase entre fragmentos consecutivos.** | Sin solapamiento; solapamiento en palabras. | Una idea que empieza al final de un fragmento conserva su contexto inmediato en el siguiente. Una frase entera es la unidad mínima con sentido, y solapar palabras sueltas crearía fragmentos que empiezan a media frase. |
| 2026-12-15 | **Wikipedia no cruza secciones; los PDF sí cruzan páginas** (con rango «12–13»). | Trocear todo como texto continuo; cortar siempre en cada página. | Una sección de Wikipedia es una unidad temática con su propio título, que va en la cabecera. Un salto de página en un PDF no es una frontera de sentido: cortar ahí partiría frases y párrafos. El rango de páginas permite citar con exactitud. |
| 2026-12-15 | **El índice registra su modelo y `cargar_indice()` exige que coincida con `config.yaml`**; al consultar, el modelo se carga solo de la caché local. | Confiar en que no cambie la configuración. | Si el modelo cambia, los vectores de las preguntas dejan de ser comparables con los del índice y la búsqueda devuelve resultados sin sentido, sin dar ningún error. Con la comprobación, el fallo es inmediato y explica cómo resolverlo (`--rebuild`). Cargar solo de la caché cumple la regla de no llamar a ninguna API al responder. |
| 2026-12-16 | **Claude Haiku 5.5 como único LLM**, mediante el SDK oficial `anthropic`, sin herramientas. | Modelos mayores de la misma familia (Sonnet, Opus); modelos de otros proveedores; un modelo local. | Latencia baja (1,1 s de media al interpretar), buen seguimiento de instrucciones, salida estructurada con esquema JSON y citas nativas con bloques `search_result`, que permiten comprobar en código que cada cita corresponde a una evidencia recuperada. Coste estimado: menos de 0,001 $ por pregunta (sección 7.1). La tarea del LLM es acotada (reformular y redactar a partir de evidencias), así que no hace falta un modelo mayor. |
| 2026-12-16 | **Effort por propósito** (`effort_interpretar: low`, `effort_generar: medium`), sin temperatura; formato e instrucciones en el prompt del sistema. | Un único effort para todo; controlar la variabilidad con la temperatura. | Reformular una pregunta es sencillo y no necesita razonar mucho; redactar contrastando evidencias y citando, sí. Así se ahorra latencia en la llamada que se repite siempre. Haiku 5.5 no admite `temperature`: la API la rechaza. Los valores son provisionales hasta la evaluación. |
| 2026-12-16 | **Si el LLM falla o rechaza la petición, no hay modelo de respaldo**: se registra, se busca con la pregunta original y se muestran las evidencias con la frase de abstención. | Pasar a otro modelo ante un error o un rechazo. | El enunciado exige un único LLM. Mostrar las evidencias sin redactar es una salida honesta: el usuario ve lo que hay en el corpus y no recibe un texto que no se ha podido generar con las reglas del sistema. |
| 2026-12-16 | **Búsqueda bilingüe**: el LLM reformula la pregunta en español y en inglés, y se busca con las dos. | Buscar solo con la pregunta original; traducir el corpus; cambiar a un modelo de embeddings mayor. | La prueba del índice mostró un sesgo de idioma: los documentos en inglés no llegaban al Top-5 (V05, V10). Con la consulta en inglés compiten en su idioma, sin coste añadido, porque va en la misma llamada de interpretación. En V05 y V10 entra P09, un documento en inglés (sección 6.6). |
| 2026-12-16 | **Diversificación por fuente**: como máximo 2 fragmentos por documento en el Top-6, con 20 candidatos por consulta (después se subió a 60: ver más abajo). | Sin diversificar; MMR. | La prueba del índice mostró acaparamiento: los 5 resultados de V10 venían del mismo artículo y P04 ocupaba 4 de los 5 puestos de V02. Un límite fijo por documento es sencillo de explicar y de comprobar. Si el corpus tiene pocas fuentes sobre un tema, se entregan menos evidencias en lugar de rellenar con el mismo documento. |
| 2026-12-16 | **Abstención en tres capas**: umbral de similitud (propuesto 0,68; fijado después en 0,60, ver más abajo), router con la base de cifras y LLM con citas con un verificador. Las tres capas quedaron implementadas en la fase 5. | Solo un umbral de similitud; dejar la abstención al LLM. | La calibración muestra que el umbral separa lo ajeno al corpus (V15, 0,44) y, con poco margen, V14 (0,64), pero no V16 (0,83), que es una predicción con un tema parecido al de muchos textos. Cada capa atrapa un tipo de fallo distinto: falta de textos, falta de cifras o predicciones, y evidencias que no responden a la pregunta. El umbral es el punto medio entre la peor pregunta válida (V13, 0,714) y V14 (sección 6.4). |
| 2026-12-16 | **Umbral de abstención por similitud: 0,60** (revisa la decisión anterior, que proponía 0,68). | 0,68, punto medio entre V13 y V14. | El umbral es solo la primera de tres capas y debe atrapar únicamente lo claramente fuera de tema (V15, 0,429). Con 0,68 el margen respecto a la peor pregunta válida es de 0,034, demasiado pequeño para preguntas nuevas en la demostración. Con 0,60 es de 0,114. V14 y V16 los atrapa el router (sección 6.4). |
| 2026-12-16 | **`n_candidatos` de 20 a 60** (revisa la decisión de diversificación). | Mantener 20; quitar la diversificación. | Con 20 candidatos, un documento largo (P04 en V02) se lleva todos los candidatos, y la diversificación deja solo 2 evidencias. Con 60 se llenan las 6 plazas, y la consulta sigue tardando unos 25 ms (sección 6.3). |
| 2026-12-16 | **Router en la misma llamada que la interpretación**, con salida estructurada y los campos declarados en `CAMPOS`. | Una llamada aparte para clasificar; reglas con palabras clave. | Una sola llamada ahorra latencia y coste. Las reglas por palabras clave no resuelven ambigüedades como «Europa» ni distinguen una predicción. El esquema obliga a devolver un JSON válido, y el código lo valida igualmente. |
| 2026-12-16 | **Catálogo cerrado en el prompt y validación de ids en el código**; el LLM nunca escribe SQL. | Que el LLM genere SQL (*text-to-SQL*) y validarlo. | Con dos consultas fijas parametrizadas y la base en solo lectura no hay inyección posible, y cada cifra procede de una consulta auditable. El LLM solo elige ids de una lista; un id inválido se trata como «sin datos», nunca se sustituye por otro. La guía pide permisos de solo lectura y validación si se genera SQL con el LLM. Aquí, directamente, no se genera. |
| 2026-12-16 | **Cálculos en Python según el tipo de medida**: variación porcentual para niveles, puntos porcentuales para tasas, crecimiento acumulado componiendo (1 + g/100) solo para tasas de variación, y sin interpolar nunca. | Dejar los cálculos al LLM; sumar tasas. | El enunciado exige cifras reproducibles. Un LLM puede equivocarse al restar o al componer, y sumar tasas da un crecimiento acumulado incorrecto. Las proporciones (desempleo, deuda sobre el PIB) no se componen, y el sistema explica por qué. |
| 2026-12-16 | **Varias fuentes de la misma magnitud se devuelven todas, por separado** (`magnitudes` y `ambitos_equivalentes` en config). | Devolver solo la que elija el router. | Es coherente con la decisión del 2026-12-09 de no elegir una fuente en silencio. En V13, la inflación de España en 2022 es del 8,39 % (Banco Mundial), 8,3 % (IPCA medio) o 5,5 % (IPCA de diciembre), y la respuesta debe explicar la diferencia. |
| 2026-12-16 | **Evidencias como bloques `search_result` con citas nativas**; cada línea de un resultado numérico es un bloque de texto citable. | Pedir al modelo que escriba identificadores («[P12, p. 18]»); un bloque por resultado. | Las citas nativas indican qué evidencia respalda cada trozo y su texto literal, y el código puede comprobarlo. Al dividir los resultados numéricos en líneas, la cita de una cifra devuelve exactamente esa cifra. |
| 2026-12-16 | **Verificador posterior**: números sin respaldo, cifras sin cita y respuestas sin ninguna cita (que pasan a ser abstención). | Confiar en el prompt. | El prompt reduce los fallos, pero no los elimina. El verificador detectó años añadidos por el modelo (V13: «2021»; V03: «1933»), referencias escritas a mano (V10) y cifras sin cita (V05). Las alertas se muestran al usuario y quedan en el Excel de auditoría. |
| 2026-12-16 | **Caché del prompt del sistema.** | Sin caché. | El prompt del router incluye el catálogo (unos 6.000 tokens) y no cambia entre preguntas. Con la caché, la interpretación pasa de 0,00088 $ a 0,00022 $. |
| 2026-12-16 | **Las preguntas cuantitativas no pasan por la búsqueda de textos.** | Buscar siempre en las dos rutas. | Las cifras salen de la base. Un fragmento con otra cifra de otra fuente (por ejemplo, el paro de la EPA) mezclaría definiciones sin declararlo. Las preguntas mixtas usan las dos rutas. |
| 2026-12-16 | **Columna `unidad_es` en `indicadores`**, declarada en `config.yaml`; los bloques de evidencia usan la unidad en español y la tabla mostrada, las dos. | Traducir la unidad en el prompt; dejarla en el idioma de la fuente. | El modelo copiaba «% of total labor force» en la respuesta. Ninguna fuente da la unidad en español, así que se declara a mano, y la carga falla si falta alguna. |
| 2026-12-16 | **Cifras de las evidencias redondeadas por código** (1 decimal en tasas, 0 en niveles; cálculos a 1 decimal, sin el detalle); la tabla mostrada conserva el valor exacto. | Pasar el valor exacto y pedir al modelo que redondee. | El modelo copiaba «26,094 %» o redondeaba de forma desigual. Redondear en código es reproducible, y el verificador compara contra lo mismo que recibió el modelo. La auditoría no pierde precisión. |
| 2026-12-16 | **Subconsultas por elemento y por aspecto** en las comparaciones, con cuota por elemento (`min_por_subconsulta: 4`), asignación de cada fragmento al elemento más parecido, alternancia de aspectos y un fragmento por documento (`max_por_fuente_comparacion: 1`). | Una sola consulta; cuota de 3 repartiendo `top_k` 6, como se pidió; MMR. | Con una consulta, V03 solo recuperaba 2008. Con cuota 3, la política económica quedaba fuera; con 2 por fuente, un documento ocupaba dos plazas de una crisis. Con 4 y 1, V03 recibe 8 evidencias de 8 documentos que cubren causas, política y consecuencias de las dos crisis (6.7). |
| 2026-12-16 | **Pista de indicadores anteriores a 1960 en el prompt del router**, generada desde el catálogo. | Confiar en la columna de años del catálogo. | Para 1929, el router elegía indicadores que empiezan en 1947 o 1961. Con la lista explícita usa Maddison (8.1). |
| 2026-12-16 | **`effort: low` en todos los propósitos y razonamiento desactivado en `interpretar` y `generar`, adaptativo en `comparar`** (revisa la decisión de *effort* por propósito). | `medium` con razonamiento (12,4 s de media); `low` con razonamiento (9,8 s); sin razonamiento en todo (4,4 s). | Objetivo: bajar de 8 s. `medium` no mejoraba la calidad lo bastante para justificar el doble de latencia. Sin razonamiento, el router decide igual o mejor y la generación simple sale bien con el verificador; las comparaciones, en cambio, eran inestables, y el razonamiento solo en ellas las corrige con una media de 5,9–6,5 s (7.8). |
| 2026-12-16 | **`max_tokens` de 4.000 a 8.000.** | Mantener 4.000. | El razonamiento cuenta dentro de `max_tokens`; con `medium`, V03 y V05 se cortaban y acababan en abstención. |
| 2026-12-16 | **Límite de extensión en el prompt**: 150–250 palabras, hasta 350 en comparaciones, con un apartado por elemento. | Sin límite; limitar con `max_tokens`. | Respuestas de hasta 550 palabras y más latencia. Cortar con `max_tokens` dejaría respuestas incompletas. El modelo lo supera a veces en las comparaciones (10.3). |
| 2026-12-16 | **Prompt para un investigador**: parafrasear sin dejar de citar, sin comentar el proceso, suposiciones en una frase y diferencias en positivo. | El prompt anterior. | Respuestas con frases copiadas, «según la suposición indicada», «las evidencias recibidas» y dobles negaciones (7.4). |
| 2026-12-16 | **Frases de cálculo en positivo y legibles** («En 2019, Mundo tuvo 1,4 puntos porcentuales menos que…»). | «2019: Mundo, −1,4 puntos…». | El modelo copia a menudo la línea del cálculo; si ya es una frase natural, la copia se lee bien y no hay doble negación. |
| 2026-12-16 | **Limpieza de copias literales al montar el texto**: quitar las que repiten la frase anterior y reformular las líneas de datos copiadas con una plantilla. | Aceptar la repetición; pedirlo solo en el prompt. | El prompt no basta, y prohibir con más fuerza la repetición hacía que el modelo dejara de citar. La limpieza no cambia ninguna cifra, el texto literal sigue en la lista de fuentes y el verificador usa la respuesta original (7.5). |
| 2026-12-16 | **Verificador con un reintento**: si hay números sin respaldo (y también cifras sin cita, `reintentar_si_cifras_sin_cita`), se regenera una vez indicando qué cifras fallan; si persisten números sin respaldo, aviso visible. | Solo alertar; reintentar varias veces. | Un reintento corrige la mayoría de los casos (V13 «2021», V08 «5,9») con un coste acotado. La extensión a cifras sin cita va más allá de lo pedido y se puede desactivar. El aviso garantiza que una cifra no verificada nunca se muestra sin advertencia (7.6). |
