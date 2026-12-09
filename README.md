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
│   ├── documentos/pdf/      documentos PDF
│   ├── documentos/txt/      documentos TXT (wikipedia/, discursos/)
│   ├── documentos/brutos/   respuestas de las APIs de texto, sin tocar
│   ├── series/brutos/       series descargadas tal cual (Banco Mundial, Maddison, FRED)
│   └── fuentes.csv          inventario de fuentes (URL y fecha de descarga)
├── db/                      base DuckDB (generada, no se versiona)
├── indice/                  índice ChromaDB (generado, no se versiona)
├── pruebas/                 preguntas de validación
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
python -m src.ingesta.cargar_series             # brutos  -> db/economica.duckdb (+ comprobaciones)
```

Los tres primeros necesitan conexión y registran cada archivo en `datos/fuentes.csv`. El último solo lee archivos locales y reconstruye la base desde cero.

## Ingesta de documentos

```powershell
python -m src.ingesta.descargar_wikipedia                 # artículos -> datos/documentos/txt/wikipedia/
python -m src.ingesta.descargar_wikipedia --sin-descarga  # repite solo la limpieza, desde los JSON guardados
```

Las instrucciones de indexación y ejecución se añadirán a medida que se implementen.
