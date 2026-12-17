# La memoria económica

RAG híbrido sobre historia económica desde 1900 hasta la actualidad. Trabajo individual de Aprendizaje Automático (UAX, curso 2026–2027).

El asistente responde preguntas cualitativas a partir de documentos (PDF y TXT) y preguntas cuantitativas a partir de series económicas, citando siempre las evidencias. Si no tiene respaldo, responde: «No dispongo de evidencia suficiente para responder».

- Las **cifras** se guardan en **DuckDB** (`db/economica.duckdb`); la aplicación la abre solo en lectura.
- Los **textos** se indexan en **ChromaDB** (`indice/`).
- Al responder no se llama a ninguna API para recuperar información: todas las descargas se hacen antes, en la ingesta. La única conexión al responder es la llamada al LLM, sin herramientas.
- Corpus final: 108 documentos (14.341 fragmentos) y 95.971 observaciones de 31 indicadores y 227 ámbitos.

La documentación técnica está en [docs/memoria.md](docs/memoria.md) y la lista de comprobación para la demostración, en [docs/checklist_demo.md](docs/checklist_demo.md).

## Puesta en marcha desde cero

Todo se ejecuta desde la raíz del proyecto (`RAG_economia/`) en PowerShell, con Python 3.11.

### 1. Entorno virtual e instalación

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Si PowerShell bloquea la activación del entorno, se puede permitir solo para la sesión actual con `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

### 2. Clave de la API del LLM

El proyecto lee la clave **solo** de la variable de entorno `ANTHROPIC_API_KEY`. La clave no se escribe en ningún archivo del proyecto ni se imprime, y los registros de `logs/` no la contienen.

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

### 3. Orden de ejecución

| Paso | Comando | Tiempo | Qué hace |
|---|---|---|---|
| a | `python -m src.ingesta.descargar_documentos` | 1–2 min | Descarga los 8 PDF que no están en git por su licencia (y vuelve a descargar y verificar los demás) |
| b | `python -m src.pipeline --todo` | unos 45 min | Descarga lo que falte de series y Wikipedia, carga DuckDB con sus comprobaciones, reconstruye el índice, mide el router y ejecuta la validación |
| c | `python -m src.app.servidor` | unos 20 s en arrancar | Interfaz web en http://127.0.0.1:8000 |
| d | `python -m pruebas.ejecutar_validacion` | unos 3 min | Las 25 preguntas de validación (con el servidor **parado**) |

- El paso b necesita conexión. Casi todo el tiempo es el cálculo de los embeddings en CPU. La primera vez descarga el modelo de embeddings a `modelos/`; después, al responder, solo se usa esa caché local.
- Los brutos de las series ya están en git, así que la base también se puede reconstruir sin conexión: `python -m src.ingesta.cargar_series` y después `python -m src.indexacion.indexar --rebuild` (este último necesita el modelo en `modelos/`).
- **No ejecutes la validación, la consola ni la calibración con el servidor en marcha.** ChromaDB no admite bien dos procesos sobre la misma carpeta, y la búsqueda puede pasar de 0,3 s a más de un minuto. Para el servidor con Ctrl+C antes.

## Configuración del LLM

Un único LLM en todo el flujo: **Claude Haiku 5.5** (`claude-haiku-5-5`, de Anthropic), mediante el SDK oficial `anthropic`. Interpreta la pregunta (router) y redacta la respuesta a partir de las evidencias que le pasa la aplicación. No tiene herramientas: no puede buscar en internet ni ejecutar nada. No hay modelo de respaldo.

Los parámetros están en `config.yaml`, sección `llm`:

| Parámetro | Valor | Para qué |
|---|---|---|
| `modelo` | `claude-haiku-5-5` | El único LLM del sistema |
| `effort_interpretar`, `effort_generar`, `effort_comparar`, `effort_revisar` | `low` | Esfuerzo de cada propósito: router, respuesta, comparación y reintento del verificador |
| `razonamiento_<propósito>` | `desactivado` en los cuatro | Sin razonamiento interno, que triplicaba la latencia (memoria 7.8 y 7.9) |
| `max_tokens` | 8000 | Límite de salida por llamada |
| `timeout_segundos`, `reintentos` | 60, 2 | Tiempo máximo y reintentos del SDK ante errores transitorios |
| `cachear_prompt_sistema` | `true` | El catálogo del router (unos 33.800 tokens) se lee de la caché de la API |
| `precio_entrada_usd_millon`, `precio_salida_usd_millon` | 0,10 y 0,50 | Para calcular el coste de cada pregunta |

- **Sin temperatura.** Haiku 5.5 no admite `temperature`, `top_p` ni `top_k`. El comportamiento se controla con el *effort* y con los prompts.
- **Prompts.** El del router está en `src/generacion/interpretar.py`. El de la redacción es la función `prompt_sistema()` de `src/generacion/generar.py`, y se puede ver completo con `python -c "from src.generacion.generar import prompt_sistema; print(prompt_sistema())"`. Los dos están en la memoria (8.1 y 7.4).
- **Otros parámetros relacionados:** `verificador` (reintento si hay cifras sin cita y cuántos valores muestra la respuesta desde los datos), `recuperacion` (umbral de similitud 0,60, `top_k`, candidatos) y `mensajes.abstencion` (la frase de abstención).
- **Auditoría.** Cada llamada, con el mensaje enviado, la respuesta, los tokens, el coste y la latencia, se guarda en `logs/llm_AAAA-MM-DD.jsonl` (excluido de git). En la interfaz se ve con «··· → Qué se envió al LLM».

## Estructura

```text
RAG_economia/
├── config.yaml              todos los parámetros ajustables (rutas, fuentes, embeddings, troceado,
│                            recuperación, consulta numérica, LLM, verificador, interfaz, mensajes)
├── requirements.txt
├── src/
│   ├── pipeline.py          ampliación del corpus de principio a fin (un solo comando)
│   ├── config.py            lectura de config.yaml y rutas
│   ├── ingesta/             descarga de series y documentos, carga de DuckDB, matriz de cobertura
│   ├── indexacion/          troceado en frases, embeddings e índice ChromaDB
│   ├── recuperacion/        búsqueda semántica (buscar.py) y consulta numérica (consulta_numerica.py)
│   ├── generacion/          cliente del LLM, router, redacción con citas y verificador
│   └── app/                 asistente, consola e interfaz web (servidor.py, static/)
├── datos/
│   ├── documentos/pdf/      documentos PDF completos (los sin licencia abierta no se versionan)
│   ├── documentos/txt/      documentos TXT (wikipedia/, discursos/)
│   ├── documentos/brutos/   respuestas de las APIs y páginas HTML de los discursos, sin tocar
│   ├── series/brutos/       series descargadas tal cual (Banco Mundial, Maddison, FRED, FMI, Eurostat)
│   ├── procesados/          fragmentos generados (no se versiona)
│   └── fuentes.csv          inventario de fuentes (URL, fecha, licencia y si está en git)
├── db/                      base DuckDB (generada, no se versiona)
├── indice/                  índice ChromaDB (generado, no se versiona)
├── modelos/                 caché del modelo de embeddings (no se versiona)
├── logs/                    auditoría del LLM y logs del pipeline (no se versiona)
├── pruebas/                 preguntas de validación y de demostración, pruebas y resultados
│   └── resultados/          Excel y .txt de cada validación, informes y capturas de la interfaz
├── docs/                    memoria técnica y lista de comprobación de la demo
└── enunciado/               material del profesor (no se modifica ni se versiona)
```

## Referencia de comandos

### Ingesta de series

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

### Ingesta de documentos

```powershell
python -m src.ingesta.descargar_wikipedia                 # artículos -> datos/documentos/txt/wikipedia/
python -m src.ingesta.descargar_wikipedia --sin-descarga  # repite solo la limpieza, desde los JSON guardados
python -m src.ingesta.descargar_documentos               # PDF y discursos (verifica páginas y palabras)
python -m src.ingesta.descargar_documentos --sin-descarga
python -m src.ingesta.cobertura                          # matriz de documentos por hito y tipo
```

Los PDF sin licencia abierta (`en_repo = no` en `datos/fuentes.csv`) no están en el repositorio: `descargar_documentos.py` los descarga desde sus URL. Los rangos de páginas de `config.yaml` son páginas del archivo PDF (las del visor, desde 1), no los números impresos.

### Pipeline

```powershell
python -m src.pipeline --todo      # completo (unos 45 minutos; ver el informe)
python -m src.pipeline --muestra   # prueba corta: 2 series y 3 artículos, sin reindexar
```

- Necesita conexión y `ANTHROPIC_API_KEY` (sin la clave descarga, carga e indexa, pero no mide el router ni valida).
- Es idempotente: lo ya descargado no se repite. Si falla un elemento, lo anota y sigue; solo se detiene si fallan las comprobaciones de DuckDB o la reconstrucción del índice.
- Deja el log en `logs/pipeline_AAAAMMDD_HHMM.log` y el informe en `pruebas/resultados/informe_ampliacion.md`.
- La situación de partida se mide una vez y se guarda en `pruebas/resultados/medicion_antes.json`; para medir otra, borra ese archivo.

### Indexación

```powershell
python -m pruebas.probar_frases              # prueba del divisor de frases (pysbd)
python -m src.indexacion.trocear             # solo trocea -> datos/procesados/fragmentos.jsonl
python -m src.indexacion.indexar             # trocea, calcula embeddings y crea indice/ (si no existe)
python -m src.indexacion.indexar --rebuild   # borra el índice y lo reconstruye
python -m src.indexacion.probar_indice       # Top-5 de varias preguntas de validación
```

### Recuperación y calibración del umbral

```powershell
python -m pruebas.calibrar_umbral   # recuperación completa sobre las 17 preguntas iniciales de validación
```

### Asistente en la consola

```powershell
python -m src.app.consola
```

Escribe una pregunta y pulsa Intro. Para salir, deja la línea vacía o escribe `salir`. Cada respuesta muestra el texto con marcas [1], [2]…, las fuentes citadas con el texto literal, las tablas de cifras con la SQL ejecutada, el tipo de pregunta, las suposiciones, las alertas del verificador, la latencia de cada paso y el coste.

### Interfaz web

```powershell
python -m src.app.servidor
```

Abre http://127.0.0.1:8000. El host, el puerto y las cuatro sugerencias de la pantalla inicial están en `config.yaml` (sección `interfaz`). Al arrancar carga el modelo de embeddings, el índice y DuckDB (en solo lectura) y los calienta: tarda unos 20 s en estar lista.

- Es un servidor FastAPI que envuelve la misma función del asistente que la consola (`Asistente.responder`). La página es HTML, CSS y JavaScript sin frameworks (`src/app/static/`); la única librería, Chart.js, está copiada en `static/vendor/`.
- Endpoints: `POST /api/preguntar` (progreso por SSE y respuesta final en JSON), `GET /api/estado`, `GET /api/auditoria/{id}` (mensaje exacto enviado al LLM, leído de `logs/`) y `GET /api/exportar` (Excel de la sesión).
- La configuración, el corpus y el botón «Exportar sesión (Excel)» están en «Acerca del sistema» (botón «i» de la cabecera).

Prueba automática de la interfaz (con el servidor en marcha en otra terminal; necesita `pip install playwright` y usa el Edge del sistema): `python -m pruebas.probar_interfaz` (añade `--ver` para ver el navegador). Son 46 comprobaciones y guarda capturas en `pruebas/resultados/interfaz/`.

### Validación

```powershell
python -m pruebas.ejecutar_validacion                                       # las 25 preguntas de validación
python -m pruebas.ejecutar_validacion V03 V13                               # solo algunas
python -m pruebas.ejecutar_validacion --preguntas pruebas/preguntas_demo.csv  # las 140 de la demostración
```

Genera en `pruebas/resultados/` un Excel con las columnas de la plantilla de la guía y un `.txt` con la salida completa de cada pregunta. El nombre lleva la fecha y la configuración del LLM (por ejemplo, `validacion_20261217_1612_low_gen-desactivado_comp-desactivado_int-desactivado.xlsx`). Las columnas de puntuación (Corrección, Fidelidad y Completitud, de 0 a 2) quedan en blanco para rellenarlas a mano. Las 25 preguntas tardan unos 3 minutos y cuestan unos 0,03 $; las 140, unos 12 minutos y 0,15 $.

Para comparar configuraciones del LLM sin tocar `config.yaml` (los cambios solo valen para esa ejecución):

```powershell
python -m pruebas.ejecutar_validacion --effort-generar medium --razonamiento-generar adaptativo
python -m pruebas.comparar_validaciones pruebas/resultados/validacion_A.xlsx pruebas/resultados/validacion_B.xlsx
python -m pruebas.medir_comparaciones --repeticiones 3 --etiqueta prueba
```
