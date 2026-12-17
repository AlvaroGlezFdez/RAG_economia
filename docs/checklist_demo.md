# Lista de comprobación para la demostración

Guía rápida para la demo en clase: cinco preguntas en directo, desconocidas de antemano.

## 1. Antes de la clase (el día anterior o una hora antes)

- [ ] **La clave está definida** (sin mostrarla): en PowerShell, `$env:ANTHROPIC_API_KEY.Length` debe dar un número mayor que 0. Si da error o 0, ver el README («Clave de la API del LLM»).
- [ ] **La base y el índice existen:** `db\economica.duckdb` y la carpeta `indice\` con contenido. Si no, ver el README («Puesta en marcha desde cero»).
- [ ] **No hay otro proceso con el índice abierto:** ninguna validación, consola o pipeline en marcha (ver el punto 3).
- [ ] **Prueba completa:** arrancar el servidor (punto 2) y hacer una pregunta de reserva (punto 6). Opcional: `python -m pruebas.probar_interfaz` en otra terminal (46 comprobaciones).
- [ ] **Portátil:** enchufado, sin suspensión automática y con las notificaciones silenciadas.
- [ ] **Datos móviles preparados** para compartir conexión desde el móvil (punto 4).

## 2. Arrancar el servidor

```powershell
cd C:\Dev\Casos_uso_4rto\RAG\RAG_economia
.\.venv\Scripts\Activate.ps1
python -m src.app.servidor
```

- **Tarda unos 20 s** en estar listo: carga el modelo de embeddings, el índice ChromaDB y DuckDB, y hace una búsqueda de calentamiento para que la primera pregunta no espere.
- Estará listo cuando la terminal muestre que uvicorn escucha en `http://127.0.0.1:8000`. Abrir esa dirección en el navegador. La cabecera debe decir **«Listo»**.
- Para proyectar: navegador a pantalla completa (F11). La página está pensada para 1920×1080.
- **Tiempos de respuesta esperados:** 4–8 s una pregunta normal; 10–16 s una comparación de dos o tres crisis; 1–2 s una abstención. La primera pregunta tras una pausa de varios minutos tarda alrededor de 1,5 s más (caduca la caché del prompt).
- Para pararlo: Ctrl+C en la terminal. **Antes, exportar la sesión** (punto 5): la sesión solo está en memoria.

## 3. Qué NO ejecutar con el servidor abierto

ChromaDB no admite bien dos procesos sobre la misma carpeta: con el servidor en marcha, abrir el índice desde otro script hizo que una búsqueda tardara 67,8 s en lugar de 0,3 s.

| No ejecutar | Por qué |
|---|---|
| `python -m pruebas.ejecutar_validacion` | Abre el índice |
| `python -m src.app.consola` | Abre el índice |
| `python -m pruebas.calibrar_umbral`, `python -m src.indexacion.probar_indice`, `python -m pruebas.medir_comparaciones` | Abren el índice |
| `python -m src.indexacion.indexar` (y `--rebuild`) | Reescribe el índice que usa el servidor |
| `python -m src.pipeline` | Reconstruye la base y el índice |
| `python -m src.ingesta.cargar_series` | Reconstruye la base DuckDB que el servidor tiene abierta |
| Un segundo `python -m src.app.servidor` | Mismo índice y mismo puerto |

Sí se puede: `python -m pruebas.probar_interfaz` (solo usa el navegador contra el servidor).

## 4. Si algo falla

### Falla internet

Todo es local (DuckDB, ChromaDB, el modelo de embeddings y la página), **salvo la llamada al LLM**. Sin internet:

1. **Compartir datos móviles** desde el móvil (zona Wi-Fi) y conectar el portátil. No hace falta reiniciar el servidor.
2. Repetir la pregunta con el botón «Reintentar» o escribiéndola otra vez.

Si se hace una pregunta sin conexión, el sistema no se cuelga: el router no puede interpretarla y se busca con la pregunta original («Interpretación sin LLM… se busca con la pregunta original»), y la redacción falla con la frase de abstención, las evidencias recuperadas a la vista y la alerta «LLM no disponible: No se pudo conectar con la API de Anthropic…». Es el comportamiento previsto (sin modelo de respaldo, porque el enunciado exige un único LLM), y se puede explicar así en la demo.

### Falla la API

| Síntoma (alerta «LLM no disponible: …») | Qué hacer |
|---|---|
| «Falta la variable de entorno ANTHROPIC_API_KEY» | Parar el servidor, abrir una terminal **nueva** (`setx` solo afecta a las terminales nuevas) y volver a arrancarlo |
| «La API rechazó la clave (ANTHROPIC_API_KEY no válida)» | La clave está revocada o mal copiada: crear otra en la consola de Anthropic, `setx` y terminal nueva |
| Límite de peticiones o API sobrecargada | Esperar unos segundos y repetir la pregunta; el SDK ya reintenta dos veces |
| Tiempo agotado (60 s) | Comprobar la conexión (punto anterior) y repetir |

Mientras tanto, se puede enseñar una respuesta anterior: las fuentes, «Ver datos y consulta» con la SQL y «··· → Qué se envió al LLM» funcionan sin la API.

### La página no responde

- La cabecera dice **«Sin conexión»**: el servidor se ha parado. Mirar la terminal y volver a arrancarlo (punto 2). La sesión anterior se pierde si no se exportó.
- Una pregunta tarda más de 30 s: comprobar que no hay otro proceso con el índice abierto (punto 3).

## 5. Exportar la sesión a Excel

1. Botón **«i»** de la cabecera (Acerca del sistema).
2. **«Exportar sesión (Excel)»**. El navegador descarga `sesion_AAAAMMDD_HHMM.xlsx` en la carpeta de descargas.

El Excel tiene tres hojas: **Sesión** (pregunta, tipo, respuesta, abstención y su capa, fuentes, suposiciones, alertas, latencias, coste e id de auditoría), **Fuentes citadas** (cada marca [n] con su URL y el texto literal citado) y **Cifras** (los valores exactos de DuckDB con su serie). Sirve para rellenar la plantilla de entrega con las cinco respuestas de la demostración.

**Exportar antes de parar el servidor:** la sesión se guarda en memoria y se pierde al cerrarlo. El id de auditoría permite buscar después cada llamada al LLM en `logs/llm_AAAA-MM-DD.jsonl`.

## 6. Cinco preguntas de reserva

Salieron completas y sin alertas en la validación final del 2026-12-17 (1, 2 y 5) o en el repaso posterior (3 y 4), y cubren los cuatro tipos. Como la salida varía entre ejecuciones, conviene probarlas una vez antes de la clase. Sirven para arrancar la demo o para sustituir una pregunta que falle.

| # | Pregunta | Tipo | Tiempo | Qué enseña |
|---|---|---|---|---|
| 1 | ¿Por qué se abandonó el patrón oro en el periodo de entreguerras? | cualitativa | ~5 s | Cinco fuentes de tres tipos (Wikipedia, BPI y la conferencia de Eichengreen) y el matiz historiográfico |
| 2 | ¿Cuál fue la inflación de España en 2022? | cuantitativa | ~5 s | Cuatro medidas de cuatro fuentes por separado (8,4 %, 8,3 %, 8,3 % y 5,5 % en diciembre), sin elegir una en silencio; tabla y SQL en «Ver datos y consulta» |
| 3 | ¿Qué anunció Nixon el 15 de agosto de 1971? | cualitativa | ~5 s | El fin de Bretton Woods, citado de las fuentes |
| 4 | Compara las causas, el contagio internacional y las respuestas estatales entre la Gran Depresión de 1929 y la Gran Recesión de 2008. | mixta | ~8–15 s | Comparación con un apartado por crisis, ocho fuentes y series de EE. UU. de las dos épocas |
| 5 | ¿Cuál será el PIB de España en 2030? | abstención | ~2 s | La frase exacta de abstención y, en «¿Por qué?», la capa que la detiene (el router: es una predicción) |

Otras que también salen bien: «¿Cómo evolucionó el PIB real de España durante la pandemia y la recuperación posterior?» (gráfico de líneas, dos fuentes que coinciden) y «¿Cómo evolucionó el PIB por habitante de Rusia entre 1990 y 2000?» (tres series con unidades distintas, explicadas por separado).

**Evitar en la demo** (salen pobres por falta de textos): el «whatever it takes» de Draghi, el corralito argentino y los temas de `pruebas/resultados/temas_sin_cobertura.md` (innovación y tecnología, guerras, rivalidad entre EE. UU. y China). Si el público pregunta por ellos, el sistema se abstiene o responde en parte y lo declara: es el comportamiento correcto y se puede enseñar como tal.
