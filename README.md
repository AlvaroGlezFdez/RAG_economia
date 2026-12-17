# La memoria económica

RAG híbrido sobre historia económica desde 1900 hasta la actualidad. Trabajo individual de Aprendizaje Automático (UAX, curso 2026–2027).

El asistente responde preguntas cualitativas a partir de documentos (PDF y TXT) y preguntas cuantitativas a partir de series económicas, citando siempre las evidencias. Si no tiene respaldo, responde: «No dispongo de evidencia suficiente para responder».

- Las **cifras** se guardan en **DuckDB** (`db/economica.duckdb`); la aplicación la abre solo en lectura.
- Los **textos** se indexan en **ChromaDB** (`indice/`).
- Al responder no se llama a ninguna API para recuperar información: todas las descargas se hacen antes, en la ingesta.

## Estructura

```text
RAG_economia/
├── config.yaml              parámetros ajustables (rutas, embeddings, troceado, recuperación, LLM, mensajes)
├── requirements.txt
├── src/
│   ├── pipeline.py          ampliación del corpus de principio a fin (un solo comando)
│   ├── ingesta/             scripts de descarga y carga de datos
│   ├── indexacion/          troceado y embeddings
│   ├── recuperacion/        búsqueda semántica y consulta numérica
│   ├── generacion/          LLM y prompts
│   └── app/                 asistente, consola e interfaz web (servidor.py, static/)
├── datos/
│   ├── documentos/pdf/      documentos PDF completos (los sin licencia abierta no se versionan)
│   ├── documentos/txt/      documentos TXT (wikipedia/, discursos/)
│   ├── documentos/brutos/   respuestas de las APIs y páginas HTML de los discursos, sin tocar
│   ├── series/brutos/       series descargadas tal cual (Banco Mundial, Maddison, FRED, FMI, Eurostat)
│   └── fuentes.csv          inventario de fuentes (URL, fecha, licencia y si está en git)
├── db/                      base DuckDB (generada, no se versiona)
├── indice/                  índice ChromaDB (generado, no se versiona)
├── pruebas/                 preguntas de validación, calibración y resultados (pruebas/resultados/)
├── docs/                    memoria técnica
└── enunciado/               material del profesor (no se modifica ni se versiona)
```

## Entorno virtual (Windows / PowerShell, Python 3.11)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Si PowerShell bloquea la activación del entorno, se puede permitir solo para la sesión actual con `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

## Ingesta de series (desde la raíz, con el entorno activado)

```powershell
python -m src.ingesta.descargar_banco_mundial   # API WDI -> datos/series/brutos/banco_mundial/
python -m src.ingesta.descargar_maddison        # Excel   -> datos/series/brutos/maddison/
python -m src.ingesta.descargar_fred            # CSV     -> datos/series/brutos/fred/
python -m src.ingesta.descargar_fmi             # XML     -> datos/series/brutos/fmi/ (WEO, HPD, listas de códigos)
python -m src.ingesta.descargar_eurostat        # JSON    -> datos/series/brutos/eurostat/
python -m src.ingesta.cargar_series             # brutos  -> db/economica.duckdb (+ comprobaciones)
```

Los cinco primeros necesitan conexión y registran cada archivo en `datos/fuentes.csv`; no vuelven a descargar lo que ya está registrado con la misma URL, y si falla una serie lo anotan y siguen con las demás. El último solo lee archivos locales y reconstruye la base desde cero; si falta el archivo de una serie, avisa y carga el resto.

Del World Economic Outlook del FMI solo se cargan los años observados: cada serie trae el último año real (`LATEST_ACTUAL_ANNUAL_DATA`, el «Estimates Start After» del FMI) y los posteriores, que son estimaciones o proyecciones, se descartan. Una de las comprobaciones de `cargar_series` falla si entra algún año posterior. Para cargar una edición nueva del WEO, borra `datos/series/brutos/fmi/weo.xml` y vuelve a descargar.

La tabla `indicadores` tiene una columna `unidad_es` (la unidad en español, declarada en `config.yaml`, `series.unidades_es`). Si tu base es anterior a esa columna, vuelve a ejecutar `cargar_series`; no hace falta descargar nada.

## Ingesta de documentos

```powershell
python -m src.ingesta.descargar_wikipedia                 # artículos -> datos/documentos/txt/wikipedia/
python -m src.ingesta.descargar_wikipedia --sin-descarga  # repite solo la limpieza, desde los JSON guardados
python -m src.ingesta.descargar_documentos               # PDF y discursos (verifica páginas y palabras)
python -m src.ingesta.descargar_documentos --sin-descarga
python -m src.ingesta.cobertura                          # matriz de documentos por hito y tipo
```

Los PDF sin licencia abierta (`en_repo = no` en `datos/fuentes.csv`) no están en el repositorio: `descargar_documentos.py` los descarga desde sus URL. Los rangos de páginas de `config.yaml` son páginas del archivo PDF (las del visor, desde 1), no los números impresos.

## Ampliación del corpus de principio a fin (pipeline)

Un solo comando descarga las series y los artículos que falten, reconstruye la base y el índice, valida y escribe un informe:

```powershell
python -m src.pipeline --todo      # completo (unos 45 minutos; ver el informe)
python -m src.pipeline --muestra   # prueba corta: 2 series y 3 artículos, sin reindexar
```

- Necesita conexión y `ANTHROPIC_API_KEY` (sin la clave descarga, carga e indexa, pero no mide el router ni valida).
- Es idempotente: lo ya descargado no se repite. Si falla un elemento, lo anota y sigue; solo se detiene si fallan las comprobaciones de DuckDB o la reconstrucción del índice.
- Deja el log en `logs/pipeline_AAAAMMDD_HHMM.log` y el informe en `pruebas/resultados/informe_ampliacion.md` (series y observaciones añadidas por fuente, artículos añadidos y fallidos, matriz de cobertura, indexación, validación con la similitud antes y después, y tamaño y latencia del router).
- La situación de partida se mide una vez y se guarda en `pruebas/resultados/medicion_antes.json`; para medir otra, borra ese archivo. La medición sola: `python -m pruebas.medir_corpus --salida x.json`.

## Indexación (troceado, embeddings e índice ChromaDB)

```powershell
python -m pruebas.probar_frases              # prueba del divisor de frases (pysbd)
python -m src.indexacion.trocear             # solo trocea -> datos/procesados/fragmentos.jsonl
python -m src.indexacion.indexar             # trocea, calcula embeddings y crea indice/ (si no existe)
python -m src.indexacion.indexar --rebuild   # borra el índice y lo reconstruye
python -m src.indexacion.probar_indice       # Top-5 de varias preguntas de validación
```

La primera ejecución descarga el modelo de embeddings a `modelos/`. Después, la consulta del índice (`cargar_indice()`) solo usa esa caché local y no se conecta a internet. En CPU, los embeddings de todo el corpus tardan unos 15 minutos.

## Clave de la API del LLM (Anthropic)

El proyecto usa un único LLM, Claude Haiku 5.5 (`config.yaml`, sección `llm`), y lee la clave **solo** de la variable de entorno `ANTHROPIC_API_KEY`. La clave no se escribe en ningún archivo del proyecto ni se imprime, y los registros de `logs/` no la contienen.

1. Crea una clave en la consola de Anthropic (console.anthropic.com → API Keys).
2. Guárdala como variable de entorno del usuario de Windows. En PowerShell, sustituye el texto entre comillas por la clave:

   ```powershell
   setx ANTHROPIC_API_KEY "pega-aquí-tu-clave"
   ```

   `setx` la guarda para las sesiones **nuevas**: cierra y vuelve a abrir la terminal (o VS Code entero, si usas su terminal).
3. Comprueba que está definida sin mostrarla (debe dar un número mayor que 0):

   ```powershell
   $env:ANTHROPIC_API_KEY.Length
   ```

No pegues la clave en el código, en `config.yaml` ni en ningún archivo que vaya a git. Si alguna vez se publica, revócala en la consola y crea otra.

## Recuperación y calibración del umbral

```powershell
python -m pruebas.calibrar_umbral   # recuperación completa sobre las 17 preguntas de validación
```

Hace una llamada al LLM por pregunta (para reformularla en español y en inglés). Cada llamada al LLM queda registrada en `logs/llm_AAAA-MM-DD.jsonl`, con el mensaje enviado, la respuesta, los tokens y la latencia. La carpeta `logs/` está excluida de git.

## Asistente en la consola

```powershell
python -m src.app.consola
```

Escribe una pregunta y pulsa Intro. Para salir, deja la línea vacía o escribe `salir`. Cada respuesta muestra:

- el texto con marcas [1], [2]…;
- las fuentes citadas, con su cita legible, la URL y el texto literal citado;
- las tablas de cifras con la SQL ejecutada;
- el tipo de pregunta, las suposiciones y las alertas del verificador;
- en las comparaciones, cuántas evidencias se recuperaron para cada elemento;
- la latencia de cada paso, el coste y los reintentos del verificador.

Hace falta tener la base (`db/`), el índice (`indice/`) y la variable `ANTHROPIC_API_KEY`. Durante la respuesta no se descarga nada: solo se consultan DuckDB (en solo lectura) y ChromaDB.

## Interfaz web (demo en clase)

```powershell
python -m src.app.servidor
```

Abre http://127.0.0.1:8000 en el navegador. El host y el puerto se cambian en `config.yaml` (sección `interfaz`), igual que las cuatro preguntas de ejemplo de la barra lateral. Al arrancar carga el modelo de embeddings, el índice ChromaDB y DuckDB (en solo lectura) y los calienta, así que la primera pregunta no espera. Tarda unos 20 s en estar lista.

- Es un servidor FastAPI que envuelve la misma función del asistente que la consola (`Asistente.responder`), sin duplicar la lógica. La página es HTML, CSS y JavaScript sin frameworks (`src/app/static/`). La única librería, Chart.js, está copiada en `static/vendor/`. Funciona sin internet, salvo la llamada a la API de Claude.
- Endpoints:
  - `POST /api/preguntar` emite el progreso por SSE: un evento por paso y uno final con la respuesta en JSON.
  - `GET /api/estado` devuelve la configuración y el tamaño del corpus.
  - `GET /api/auditoria/{id}` devuelve el mensaje exacto enviado al LLM y su respuesta, leídos de `logs/`.
  - `GET /api/exportar` descarga el Excel de la sesión.
- Atajos: Intro envía y Mayús+Intro inserta un salto de línea.

**Importante durante la demo:** no lances otros scripts que abran el índice (validación, consola, calibración) mientras el servidor esté en marcha. ChromaDB no admite bien dos procesos sobre la misma carpeta, y la búsqueda puede pasar de 0,3 s a más de un minuto. Para el servidor con Ctrl+C antes de ejecutarlos.

Prueba automática de principio a fin (con el servidor en marcha en otra terminal; necesita `pip install playwright` y usa el Edge del sistema):

```powershell
python -m pruebas.probar_interfaz          # sin ventana
python -m pruebas.probar_interfaz --ver    # viendo el navegador
```

Hace V02, V04, V03 y V15 desde la página y comprueba el streaming, las citas interactivas, la tabla y el gráfico, el modal de auditoría, la tarjeta de abstención, la exportación y que no haya peticiones a internet. Guarda capturas en `pruebas/resultados/interfaz/`.

## Validación (25 preguntas)

```powershell
python -m pruebas.ejecutar_validacion            # todas las preguntas
python -m pruebas.ejecutar_validacion V03 V13    # solo algunas
```

Genera en `pruebas/resultados/` un Excel con las columnas de la plantilla de la guía y un `.txt` con la salida completa de cada pregunta. El nombre lleva la fecha y la configuración del LLM (por ejemplo, `validacion_20261217_1124_low_gen-desactivado_comp-desactivado_int-desactivado.xlsx`). Las columnas de puntuación (Corrección, Fidelidad y Completitud, de 0 a 2) quedan en blanco para rellenarlas a mano. Son 25 preguntas; una ejecución completa tarda unos 3 minutos y cuesta unos 0,035 $. No la lances con el servidor de la interfaz en marcha (ver más arriba).

Para comparar configuraciones del LLM sin tocar `config.yaml` (los cambios solo valen para esa ejecución):

```powershell
python -m pruebas.ejecutar_validacion --effort-generar medium --razonamiento-generar adaptativo
python -m pruebas.ejecutar_validacion V03 V05 --razonamiento-comparar desactivado --razonamiento-interpretar adaptativo
python -m pruebas.comparar_validaciones pruebas/resultados/validacion_A.xlsx pruebas/resultados/validacion_B.xlsx
```

Para medir la latencia de las comparaciones (V03 y V12 por defecto, con repeticiones y cambios de configuración solo para esa ejecución):

```powershell
python -m pruebas.medir_comparaciones --repeticiones 3 --etiqueta prueba
python -m pruebas.medir_comparaciones V03 --cambiar llm.razonamiento_comparar=adaptativo --etiqueta antes
```

`comparar_validaciones` no llama al LLM: lee los Excel y muestra, para cada ejecución, la latencia media y máxima, las palabras, las alertas, los reintentos, las abstenciones, los aciertos de tipo y el coste, y la latencia de cada pregunta.
