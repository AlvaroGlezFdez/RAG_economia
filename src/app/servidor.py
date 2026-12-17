"""Interfaz web: servidor FastAPI que envuelve el mismo asistente que usa la consola.

Uso (desde la raíz del proyecto, con el índice y la base construidos y ANTHROPIC_API_KEY):
    python -m src.app.servidor
y abrir http://127.0.0.1:8000 (host y puerto en config.yaml: interfaz).

No duplica lógica: cada pregunta la responde Asistente.responder(), igual que en la consola.
El servidor solo añade el transporte y la presentación:
- POST /api/preguntar          respuesta en streaming (Server-Sent Events): un evento «paso»
                               por cada paso (interpretar, buscar, datos, redactar, verificar;
                               al empezar y al terminar, con su duración) y un evento final
                               «respuesta» con la respuesta completa en JSON.
- GET  /api/estado             modelo LLM, modelo de embeddings, umbral, top_k y cifras del corpus.
- GET  /api/auditoria/{id}     las llamadas al LLM de una pregunta (mensaje exacto enviado y
                               respuesta), leídas del registro de auditoría logs/llm_*.jsonl.
- GET  /api/exportar           las preguntas de la sesión en un Excel.
- /                            la página (src/app/static: HTML, CSS y JavaScript sin frameworks;
                               Chart.js guardado en static/vendor). Funciona sin internet salvo
                               la llamada a la API de Claude que hace el propio asistente.

Al arrancar se cargan el modelo de embeddings, el índice y la conexión a DuckDB (read_only),
y se hace una búsqueda de calentamiento, para que la primera pregunta no pague la carga.
El asistente atiende una pregunta cada vez (un candado): basta para una demostración y evita
usar a la vez la misma conexión a DuckDB desde dos hilos.
"""

import asyncio
import io
import json
import re
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

import pandas as pd
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.app.asistente import Asistente
from src.config import cargar_config, ruta
from src.generacion.interpretar import prompt_sistema as prompt_router
from src.recuperacion.consulta_numerica import catalogo, numero, resumen_composicion

ESTATICOS = ruta("src", "app", "static")
TIPOS_FUENTE = {"secundaria": "Wikipedia", "institucional": "Institucional", "academico": "Académica",
                "primaria": "Discurso", "datos": "Datos"}
PATRON_ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{6}$")

ESTADO = {}            # asistente y cifras del corpus, cargados al arrancar
SESION = []            # Respuesta de cada pregunta de la sesión, en orden
CANDADO = threading.Lock()


# ----------------------------------------------------------------- arranque

def cifras_corpus(asistente):
    con = asistente.con
    observaciones, indicadores, ambitos = (con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                                          for t in ("observaciones", "indicadores", "ambitos"))
    inventario = pd.read_csv(ruta(cargar_config()["rutas"]["inventario_fuentes"]), dtype=str)
    documentos = int(inventario["tipo"].isin(["secundaria", "institucional", "academico", "primaria"]).sum())
    return {"fragmentos": asistente.buscador.coleccion.count(), "documentos": documentos,
            "observaciones": observaciones, "indicadores": indicadores, "ambitos": ambitos}


@asynccontextmanager
async def ciclo_de_vida(app):
    print("Cargando el modelo de embeddings, el índice y la base de datos…", flush=True)
    asistente = Asistente()
    asistente.buscador.candidatos(["calentamiento del modelo"], 1)   # la 1.ª codificación es más lenta
    catalogo()
    prompt_router()       # construye el catálogo del router (texto largo) antes de la 1.ª pregunta
    ESTADO.update(asistente=asistente, corpus=cifras_corpus(asistente))
    cfg = cargar_config()["interfaz"]
    print(f"Listo: abre http://{cfg['host']}:{cfg['puerto']} en el navegador (Ctrl+C para parar).", flush=True)
    yield


app = FastAPI(title="La memoria económica", lifespan=ciclo_de_vida)
app.mount("/static", StaticFiles(directory=ESTATICOS), name="static")


@app.get("/")
def pagina():
    return FileResponse(ESTATICOS / "index.html")


# ----------------------------------------------------------------- respuesta en JSON

def lugar(meta):
    """Página o sección del fragmento (sin repetir el título del artículo)."""
    if meta.get("pagina"):
        return f"{'pp.' if '–' in meta['pagina'] else 'p.'} {meta['pagina']}"
    seccion = meta.get("seccion", "")
    partes = [p.strip() for p in seccion.split("›")]
    return " › ".join(partes[1:]) if len(partes) > 1 else ""


def evidencia_json(e, numeros):
    m = e.metadatos
    return {"source": e.id, "clase": "texto", "numero": numeros.get(e.id), "fuente_id": e.fuente_id,
            "tipo": TIPOS_FUENTE.get(m.get("tipo"), m.get("tipo", "")), "titulo": m.get("titulo", ""),
            "institucion": m.get("autor_institucion", ""), "anio": m.get("anio"), "lugar": lugar(m),
            "url": m.get("url", ""), "similitud": round(e.similitud, 4), "texto": e.texto,
            "elemento": e.elemento, "cita": e.cita}


def resultado_json(x, numeros):
    ind, fuente, cat = x.indicador, x.fuente, catalogo()
    composiciones = list(dict.fromkeys(
        f"{cat['ambitos'][a]['nombre']}: {resumen_composicion(cat['ambitos'][a]['composicion_y_metodo'])}"
        for a in x.consulta.ambito_ids if cat["ambitos"][a]["tipo"] == "agregado"))
    return {"source": x.source, "clase": "datos", "numero": numeros.get(x.source), "tipo": "Datos",
            "titulo": x.titulo, "indicador": ind["nombre"], "indicador_id": ind["indicador_id"],
            "definicion": ind["definicion"], "unidad": ind["unidad_es"], "unidad_fuente": ind["unidad"],
            "anio_base": ind["anio_base"] or "", "precios": ind["precios"], "tipo_medida": ind["tipo_medida"],
            "institucion": fuente["institucion"], "fuente_nombre": fuente["nombre"], "url": fuente["url"],
            "fecha_descarga": str(fuente["fecha_descarga"]), "operacion": x.consulta.operacion,
            "origen": x.consulta.origen, "periodo": [x.consulta.anio_inicio, x.consulta.anio_fin],
            "ambitos": [cat["ambitos"][a]["nombre"] for a in x.consulta.ambito_ids],
            "filas": [{"ambito": f["ambito"], "anio": f["anio"], "valor": f["valor"], "texto": numero(f["valor"])}
                      for f in x.filas],
            "calculos": [c.texto() for c in x.calculos], "avisos": x.avisos, "sql": x.sql,
            "composiciones": composiciones}


def respuesta_json(r):
    """Todo lo que la página necesita de una Respuesta (asistente.py)."""
    numeros = {f.source: f.numero for f in r.fuentes}
    evidencias = {e.id: evidencia_json(e, numeros) for e in r.evidencias}
    resultados = {x.source: resultado_json(x, numeros) for x in r.resultados}
    fuentes = [{**(evidencias.get(f.source) or resultados.get(f.source) or {"titulo": f.cita, "clase": "texto"}),
                "numero": f.numero, "cita": f.cita, "url": f.url, "citado": f.citado} for f in r.fuentes]
    return {"id": r.id, "pregunta": r.pregunta, "tipo": r.tipo, "abstencion": r.abstencion,
            "capa_abstencion": r.capa_abstencion, "motivo_abstencion": r.motivo_abstencion,
            "texto": r.texto, "fuentes": fuentes,
            "evidencias": [e for e in evidencias.values() if e["numero"] is None],   # recuperadas, sin citar
            "resultados": list(resultados.values()), "suposiciones": r.suposiciones,
            "no_disponible": r.no_disponible, "alertas": r.alertas, "elementos": r.elementos,
            "latencias": {k: round(v, 3) for k, v in r.latencias.items()}, "coste_usd": round(r.coste_usd, 6),
            "reintentos": r.reintentos, "hora": datetime.now().strftime("%H:%M:%S")}


# ----------------------------------------------------------------- API

class Peticion(BaseModel):
    pregunta: str


def evento_sse(nombre, datos):
    return f"event: {nombre}\ndata: {json.dumps(datos, ensure_ascii=False, default=str)}\n\n"


@app.post("/api/preguntar")
async def preguntar(peticion: Peticion):
    pregunta = peticion.pregunta.strip()
    if not pregunta:
        raise HTTPException(400, "La pregunta está vacía.")
    if len(pregunta) > 1000:
        raise HTTPException(400, "La pregunta es demasiado larga (máximo 1.000 caracteres).")
    cola, bucle = asyncio.Queue(), asyncio.get_running_loop()

    def enviar(nombre, datos):
        bucle.call_soon_threadsafe(cola.put_nowait, (nombre, datos))

    def trabajar():
        # El asistente se ejecuta en otro hilo para no bloquear el servidor mientras responde.
        with CANDADO:
            try:
                r = ESTADO["asistente"].responder(
                    pregunta, lambda paso, estado, datos: enviar("paso", {"paso": paso, "estado": estado, **datos}))
                SESION.append(r)
                enviar("respuesta", respuesta_json(r))
            except Exception as error:       # se enseña en la página en lugar de cortar el flujo
                enviar("error", {"mensaje": f"{type(error).__name__}: {error}"})
            finally:
                enviar(None, None)

    threading.Thread(target=trabajar, daemon=True).start()

    async def eventos():
        yield evento_sse("inicio", {"pregunta": pregunta})
        while True:
            try:
                nombre, datos = await asyncio.wait_for(cola.get(), timeout=10)
            except asyncio.TimeoutError:
                yield ": latido\n\n"      # comentario SSE: mantiene viva la conexión
                continue
            if nombre is None:
                break
            yield evento_sse(nombre, datos)

    return StreamingResponse(eventos(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/estado")
def estado():
    config = cargar_config()
    return {"modelo_llm": config["llm"]["modelo"], "modelo_embeddings": config["embeddings"]["modelo"],
            "umbral": config["recuperacion"]["umbral_abstencion"], "top_k": config["recuperacion"]["top_k"],
            **ESTADO["corpus"], "ejemplos": config["interfaz"]["ejemplos"], "preguntas_sesion": len(SESION)}


def llamada_json(e):
    p = e["peticion"]
    respuesta = e.get("respuesta") or {}
    return {"marca_tiempo": e["marca_tiempo"], "proposito": e["proposito"], "nota": e.get("nota", ""),
            "modelo": p["model"], "max_tokens": p["max_tokens"], "effort": p["output_config"].get("effort"),
            "razonamiento": "desactivado" if p.get("thinking", {}).get("type") == "disabled" else "adaptativo",
            "salida_estructurada": "format" in p["output_config"],
            "sistema": "".join(b["text"] for b in p["system"]), "mensajes": p["messages"],
            "respuesta_texto": "".join(b.get("text", "") for b in respuesta.get("content", []) if b["type"] == "text"),
            "respuesta_bloques": respuesta.get("content", []), "stop_reason": e.get("stop_reason"),
            "tokens_entrada": e.get("tokens_entrada"), "tokens_cache_leidos": e.get("tokens_cache_leidos"),
            "tokens_salida": e.get("tokens_salida"), "tokens_razonamiento": e.get("tokens_razonamiento"),
            "coste_usd": e.get("coste_usd"), "latencia_s": e.get("latencia_s"), "error": e.get("error")}


@app.get("/api/auditoria/{id_pregunta}")
def auditoria(id_pregunta: str):
    if not PATRON_ID.match(id_pregunta):
        raise HTTPException(400, "Identificador no válido.")
    # El id empieza por la fecha: sus llamadas están en el registro de ese día (o del siguiente,
    # si la pregunta se hizo justo antes de medianoche).
    dia = datetime.strptime(id_pregunta[:8], "%Y%m%d")
    carpeta = ruta(cargar_config()["rutas"]["logs"])
    llamadas = []
    for fecha in (dia, dia + timedelta(days=1)):
        archivo = carpeta / f"llm_{fecha:%Y-%m-%d}.jsonl"
        if archivo.exists():
            with open(archivo, encoding="utf-8") as f:
                llamadas += [llamada_json(e) for e in map(json.loads, f) if e.get("id_pregunta") == id_pregunta]
    if not llamadas:
        raise HTTPException(404, "No hay llamadas al LLM registradas para esta pregunta.")
    return {"id": id_pregunta, "archivo": f"logs/llm_{dia:%Y-%m-%d}.jsonl", "llamadas": llamadas}


@app.get("/api/exportar")
def exportar():
    sesion, fuentes, cifras = [], [], []
    for n, r in enumerate(SESION, 1):
        sesion.append({
            "Nº": n, "Pregunta": r.pregunta, "Tipo detectado": r.tipo, "Abstención": "sí" if r.abstencion else "no",
            "Capa de la abstención": r.capa_abstencion, "Motivo": r.motivo_abstencion, "Respuesta": r.texto,
            "Fuentes citadas": "\n".join(f"[{f.numero}] {f.cita}" + (f" — {f.url}" if f.url else "") for f in r.fuentes),
            "Suposiciones": "\n".join(r.suposiciones), "No disponible": "\n".join(r.no_disponible),
            "Alertas": "\n".join(r.alertas),
            **{f"Latencia {k} (s)": round(r.latencias.get(k, 0), 2)
               for k in ("interpretar", "buscar", "sql", "redactar", "verificar", "total")},
            "Coste (USD)": round(r.coste_usd, 5), "Reintentos verificador": r.reintentos,
            "Id de auditoría": r.id})
        fuentes += [{"Nº pregunta": n, "Marca": f"[{f.numero}]", "Fuente": f.cita, "URL": f.url,
                     "Texto citado (cited_text)": "\n".join(f.citado)} for f in r.fuentes]
        cifras += [{"Nº pregunta": n, "Serie": x.titulo, **fila} for x in r.resultados for fila in x.tabla()]
    salida = io.BytesIO()
    with pd.ExcelWriter(salida, engine="openpyxl") as libro:
        for nombre, filas in (("Sesión", sesion), ("Fuentes citadas", fuentes), ("Cifras", cifras)):
            tabla = pd.DataFrame(filas) if filas else pd.DataFrame({"(sin datos)": []})
            tabla.to_excel(libro, sheet_name=nombre, index=False)
            hoja = libro.sheets[nombre]
            for i, columna in enumerate(tabla.columns, 1):
                ancho = max([len(str(columna))] + [min(len(str(v)), 80) for v in tabla[columna]])
                hoja.column_dimensions[hoja.cell(1, i).column_letter].width = min(max(ancho, 8), 60) + 2
    nombre = f"sesion_{datetime.now():%Y%m%d_%H%M}.xlsx"
    return Response(salida.getvalue(), headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def main():
    cfg = cargar_config()["interfaz"]
    uvicorn.run(app, host=cfg["host"], port=cfg["puerto"], log_level="warning")


if __name__ == "__main__":
    main()
