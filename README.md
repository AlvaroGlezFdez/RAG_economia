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
│   ├── ingesta/             scripts de descarga y carga de datos
│   ├── indexacion/          troceado y embeddings
│   ├── recuperacion/        búsqueda semántica y consulta numérica
│   ├── generacion/          LLM y prompts
│   └── app/                 interfaz
├── datos/
│   ├── documentos/pdf/      documentos PDF completos (los sin licencia abierta no se versionan)
│   ├── documentos/txt/      documentos TXT (wikipedia/, discursos/)
│   ├── documentos/brutos/   respuestas de las APIs y páginas HTML de los discursos, sin tocar
│   ├── series/brutos/       series descargadas tal cual (Banco Mundial, Maddison, FRED, Eurostat)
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
python -m src.ingesta.descargar_eurostat        # JSON    -> datos/series/brutos/eurostat/
python -m src.ingesta.cargar_series             # brutos  -> db/economica.duckdb (+ comprobaciones)
```

Los cuatro primeros necesitan conexión y registran cada archivo en `datos/fuentes.csv`. El último solo lee archivos locales y reconstruye la base desde cero.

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

## Validación (17 preguntas)

```powershell
python -m pruebas.ejecutar_validacion            # las 17 preguntas
python -m pruebas.ejecutar_validacion V03 V13    # solo algunas
```

Genera en `pruebas/resultados/` un Excel con las columnas de la plantilla de la guía y un `.txt` con la salida completa de cada pregunta. El nombre lleva la fecha y la configuración del LLM (por ejemplo, `validacion_20261216_2111_low_gen-desactivado_comp-adaptativo_int-desactivado.xlsx`). Las columnas de puntuación (Corrección, Fidelidad y Completitud, de 0 a 2) quedan en blanco para rellenarlas a mano. Una ejecución completa cuesta unos 0,017 $.

Para comparar configuraciones del LLM sin tocar `config.yaml` (los cambios solo valen para esa ejecución):

```powershell
python -m pruebas.ejecutar_validacion --effort-generar medium --razonamiento-generar adaptativo
python -m pruebas.ejecutar_validacion V03 V05 --razonamiento-comparar desactivado --razonamiento-interpretar adaptativo
python -m pruebas.comparar_validaciones pruebas/resultados/validacion_A.xlsx pruebas/resultados/validacion_B.xlsx
```

`comparar_validaciones` no llama al LLM: lee los Excel y muestra, para cada ejecución, la latencia media y máxima, las palabras, las alertas, los reintentos, las abstenciones, los aciertos de tipo y el coste, y la latencia de cada pregunta.
