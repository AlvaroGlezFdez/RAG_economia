"""Prueba de principio a fin de la interfaz web, como la usaría una persona, con capturas.

Necesita el servidor en marcha (python -m src.app.servidor) y Playwright, que maneja el
Microsoft Edge instalado en Windows (no descarga navegadores):
    pip install playwright
    python -m pruebas.probar_interfaz                 # V02, V04, V03 y V15
    python -m pruebas.probar_interfaz V02 V15 --ver   # otras preguntas; --ver abre la ventana

Por cada pregunta escribe el texto y pulsa Enter, y comprueba:
- streaming: los pasos se marcan antes de que llegue la respuesta final (captura a mitad);
- citas: al pasar el ratón por una marca [n] aparece la tarjeta con el texto citado, y al
  hacer clic se resalta esa fuente en el panel de evidencias;
- cifras: tabla con valores, gráfico (o cifra destacada) y la SQL con sus parámetros;
- auditoría: el modal «Qué se envió al LLM» muestra las llamadas y los bloques enviados;
- abstención: la tarjeta con la frase exacta del enunciado y la capa que la detiene.
Al final exporta la sesión a Excel y comprueba que tiene una fila por pregunta.
Capturas en pruebas/resultados/interfaz/.
"""

import argparse
import time

import openpyxl
import pandas as pd
from playwright.sync_api import sync_playwright

from src.config import cargar_config, ruta

RESULTADOS = []


def comprobar(nombre, condicion, detalle=""):
    RESULTADOS.append((nombre, bool(condicion), detalle))
    print(f"  {'OK   ' if condicion else 'FALLO'} {nombre}" + (f" · {detalle}" if detalle else ""), flush=True)


def preguntar(pagina, carpeta, id_, pregunta, n):
    print(f"\n{id_}: {pregunta}", flush=True)
    previas = pagina.locator(".respuesta[data-id]").count()
    # Streaming: un observador anota, con su instante, cada cambio de estado de los pasos y la
    # llegada de la respuesta final; así se ve el orden aunque la respuesta tarde poco.
    pagina.evaluate("""() => {
        window.__eventos = [];
        window.__observador?.disconnect();
        window.__observador = new MutationObserver(cambios => { for (const c of cambios) {
            const t = c.target;
            if (t.classList?.contains('paso')) window.__eventos.push([t.dataset.paso, t.className, performance.now()]);
            if (c.attributeName === 'data-id') window.__eventos.push(['final', '', performance.now()]);
        }});
        window.__observador.observe(document.querySelector('#conversacion'),
                                    {subtree: true, attributes: true, attributeFilter: ['class', 'data-id']});
    }""")
    pagina.fill("#entrada", pregunta)
    inicio = time.perf_counter()
    pagina.press("#entrada", "Enter")
    tarjeta = pagina.locator(".respuesta").nth(n)
    try:     # captura a mitad de respuesta, con un paso en curso
        pagina.wait_for_selector(".paso.hecho", timeout=6000)
        pagina.wait_for_timeout(500)      # fin del desplazamiento suave hasta la pregunta
        if pagina.locator(".paso.activo").count():
            pagina.screenshot(path=carpeta / f"{id_}_1_progreso.png")
    except Exception:
        pass

    pagina.wait_for_function(f"document.querySelectorAll('.respuesta[data-id]').length > {previas}", timeout=180000)
    segundos = time.perf_counter() - inicio
    eventos = pagina.evaluate("window.__eventos")
    final = next(t for paso, _, t in eventos if paso == "final")
    hechos = [(paso, t) for paso, clase, t in eventos if "hecho" in clase and t < final]
    comprobar("streaming: pasos marcados antes de la respuesta final", hechos,
              " · ".join(f"{paso} a {(t - eventos[0][2]) / 1000:.1f} s" for paso, t in hechos)
              + f" · respuesta a {(final - eventos[0][2]) / 1000:.1f} s")
    pagina.wait_for_timeout(700)       # animaciones del gráfico
    tarjeta.scroll_into_view_if_needed()
    tipo = tarjeta.locator(".chip-tipo").inner_text()
    comprobar("respuesta con tipo, latencia y coste", tarjeta.locator(".metrica").count() >= 2,
              f"{tipo}, {segundos:.1f} s en el navegador")
    return tarjeta


def revisar_citas(pagina, carpeta, id_, tarjeta):
    citas = tarjeta.locator(".texto-respuesta .cita")
    comprobar("marcas [n] interactivas en el texto", citas.count() > 0, f"{citas.count()} marcas")
    if not citas.count():
        return
    cita = citas.nth(min(1, citas.count() - 1))
    cita.scroll_into_view_if_needed()
    cita.hover()
    pagina.wait_for_selector("#flotante.visible", timeout=3000)
    texto = pagina.locator("#flotante .f-cita").inner_text()
    pagina.screenshot(path=carpeta / f"{id_}_3_cita.png")
    comprobar("tarjeta flotante con el texto citado", len(texto) > 20, texto[:70] + "…")
    cita.click()
    pagina.wait_for_selector(".ev.resaltada", timeout=3000)
    n = cita.get_attribute("data-n")
    resaltada = pagina.locator(".ev.resaltada .ev-num").inner_text()
    comprobar("clic: se resalta la fuente en el panel", resaltada == n, f"[{n}] -> tarjeta {resaltada}")
    pagina.mouse.move(5, 5)


def revisar_datos(pagina, carpeta, id_, tarjeta):
    datos = tarjeta.locator(".seccion-datos")
    if not datos.count():
        return
    datos.scroll_into_view_if_needed()
    filas = datos.locator("table.tabla tbody tr").count()
    lienzo = datos.locator("canvas").count()
    destacados = datos.locator(".destacado").count()
    comprobar("tabla de cifras con valores exactos", filas > 0, f"{filas} filas")
    comprobar("gráfico automático o cifra destacada", lienzo or destacados,
              "gráfico" if lienzo else f"{destacados} cifras destacadas")
    datos.locator("details.sql summary").click()
    sql = datos.locator("details.sql pre").inner_text()
    comprobar("desplegable con la SQL y sus parámetros", "SELECT" in sql and "parámetros" in sql)
    datos.locator(".serie-titulo").evaluate("e => e.scrollIntoView({block: 'start'})")
    pagina.wait_for_timeout(600)
    pagina.screenshot(path=carpeta / f"{id_}_4_cifras.png")


def revisar_auditoria(pagina, carpeta, id_, tarjeta):
    tarjeta.locator(".auditar").click()
    pagina.wait_for_selector("#modal .pestana", timeout=10000)
    pestanas = pagina.locator("#modal .pestana").all_inner_texts()
    bloques = pagina.locator("#modal .bloque-busqueda").count()
    pagina.wait_for_timeout(300)
    pagina.screenshot(path=carpeta / f"{id_}_5_auditoria.png")
    comprobar("modal «Qué se envió al LLM»", len(pestanas) >= 1,
              f"{len(pestanas)} llamadas: {' | '.join(' '.join(p.split()) for p in pestanas)}; {bloques} bloques search_result")
    pagina.click("#modal-cerrar")


def main():
    argumentos = argparse.ArgumentParser(description="Prueba de la interfaz web con capturas")
    argumentos.add_argument("ids", nargs="*", default=["V02", "V04", "V03", "V15"])
    argumentos.add_argument("--ver", action="store_true", help="abre la ventana del navegador")
    args = argumentos.parse_args()
    config = cargar_config()
    url = f"http://{config['interfaz']['host']}:{config['interfaz']['puerto']}"
    preguntas = pd.read_csv(ruta(config["rutas"]["preguntas_validacion"]), dtype=str).set_index("id")
    carpeta = ruta(config["rutas"]["resultados_validacion"], "interfaz")
    carpeta.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        navegador = p.chromium.launch(channel="msedge", headless=not args.ver)
        pagina = navegador.new_page(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
        errores_js, externas = [], []
        pagina.on("pageerror", lambda e: errores_js.append(str(e)))
        # La página no debe pedir nada fuera del servidor local (ni CDN ni fuentes externas).
        pagina.on("request", lambda r: externas.append(r.url) if not r.url.startswith(url) else None)
        pagina.goto(url)
        pagina.wait_for_function("document.querySelector('#e-frag').textContent !== '—'", timeout=20000)
        pagina.wait_for_timeout(400)
        pagina.screenshot(path=carpeta / "00_inicio.png")
        comprobar("estado del sistema cargado", True, pagina.locator("#texto-estado").inner_text())
        for n, id_ in enumerate(args.ids):
            tarjeta = preguntar(pagina, carpeta, id_, preguntas.loc[id_, "pregunta"], n)
            pagina.screenshot(path=carpeta / f"{id_}_2_respuesta.png")
            if tarjeta.locator(".abstencion").count():
                frase = tarjeta.locator(".abstencion-frase").inner_text()
                capa = tarjeta.locator(".capa.detiene").all_inner_texts()
                comprobar("tarjeta de abstención con la frase exacta", frase == config["mensajes"]["abstencion"],
                          f"«{frase}» · capa: {', '.join(c.split(chr(10))[0] for c in capa)}")
                tarjeta.screenshot(path=carpeta / f"{id_}_3_abstencion.png")
            else:
                revisar_citas(pagina, carpeta, id_, tarjeta)
                revisar_datos(pagina, carpeta, id_, tarjeta)
            revisar_auditoria(pagina, carpeta, id_, tarjeta)

        with pagina.expect_download() as descarga:
            pagina.click("#exportar")
        archivo = carpeta / descarga.value.suggested_filename
        descarga.value.save_as(archivo)
        hoja = openpyxl.load_workbook(archivo)["Sesión"]
        comprobar("exportación de la sesión a Excel", hoja.max_row - 1 >= len(args.ids),
                  f"{archivo.name}: {hoja.max_row - 1} preguntas")

        portatil = navegador.new_page(viewport={"width": 1366, "height": 768})
        portatil.goto(url)
        portatil.wait_for_function("document.querySelector('#e-frag').textContent !== '—'", timeout=20000)
        portatil.screenshot(path=carpeta / "06_portatil_1366.png")
        comprobar("sin errores de JavaScript", not errores_js, "; ".join(errores_js)[:200])
        comprobar("ninguna petición fuera del servidor local", not externas, ", ".join(externas)[:200])
        navegador.close()

    fallos = [r for r in RESULTADOS if not r[1]]
    print(f"\n{len(RESULTADOS) - len(fallos)}/{len(RESULTADOS)} comprobaciones correctas. Capturas en {carpeta}")
    raise SystemExit(1 if fallos else 0)


if __name__ == "__main__":
    main()
