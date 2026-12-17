"""Prueba de principio a fin de la interfaz web (forma de chat), como la usaría una persona, con capturas.

Necesita el servidor en marcha (python -m src.app.servidor) y Playwright, que maneja el
Microsoft Edge instalado en Windows (no descarga navegadores):
    pip install playwright
    python -m pruebas.probar_interfaz                 # V02, V04, V03 y V15
    python -m pruebas.probar_interfaz V02 V15 --ver   # otras preguntas; --ver abre la ventana

Comprueba:
- pantalla inicial: cuatro sugerencias y, en «Acerca del sistema», la configuración y el corpus;
- streaming: el indicador de «escribiendo» cambia de paso antes de que llegue la respuesta;
- citas: al pasar el ratón por una marca [n] aparece la tarjeta con el texto citado, y al
  hacer clic se despliegan las fuentes bajo la respuesta y se resalta esa tarjeta;
- cifras: gráfico (o cifra destacada) visible; tabla y SQL plegadas en «Ver datos y consulta»;
- menú «···»: «Detalles técnicos» (tipo, latencias, coste) y «Qué se envió al LLM» (modal con
  las llamadas y los bloques enviados);
- abstención: la frase exacta del enunciado, el motivo y, en «¿Por qué?», la capa que la detiene.
Al final exporta la sesión a Excel y comprueba que tiene una fila por pregunta, y repite la
vista en un portátil (1366×768). Capturas en pruebas/resultados/interfaz/.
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


def esperar_quieto(pagina):
    """Espera a que termine un desplazamiento suave, para que la captura no salga a medias."""
    pagina.evaluate("""() => new Promise(listo => {
        let antes = scrollY;
        const mirar = () => { if (scrollY === antes) listo(true); else { antes = scrollY; setTimeout(mirar, 150); } };
        setTimeout(mirar, 150);
    })""")


def al_principio(pagina, localizador):
    """Desplaza la ventana para que el elemento quede arriba, bajo la cabecera."""
    localizador.evaluate("e => e.scrollIntoView({block: 'start'})")
    pagina.wait_for_timeout(450)
    esperar_quieto(pagina)


def preguntar(pagina, carpeta, id_, pregunta, n):
    print(f"\n{id_}: {pregunta}", flush=True)
    # Streaming: un observador anota, con su instante, cada cambio de paso del indicador de
    # «escribiendo» y la llegada de la respuesta final (atributo data-id).
    pagina.evaluate("""() => {
        window.__eventos = [];
        window.__observador?.disconnect();
        window.__observador = new MutationObserver(cambios => { for (const c of cambios) {
            if (c.attributeName === 'data-paso') window.__eventos.push([c.target.dataset.paso, performance.now()]);
            if (c.attributeName === 'data-id') window.__eventos.push(['final', performance.now()]);
        }});
        window.__observador.observe(document.querySelector('#conversacion'),
                                    {subtree: true, attributes: true, attributeFilter: ['data-paso', 'data-id']});
        window.__inicio = performance.now();
    }""")
    pagina.fill("#entrada", pregunta)
    inicio = time.perf_counter()
    pagina.press("#entrada", "Enter")
    try:     # captura a mitad de respuesta, con el indicador en un paso real
        pagina.wait_for_selector(".escribiendo:not([data-paso='enviar'])", timeout=6000)
        pagina.wait_for_timeout(450)
        if pagina.locator(".escribiendo").count():
            pagina.screenshot(path=carpeta / f"{id_}_1_escribiendo.png")
    except Exception:
        pass

    pagina.wait_for_function(f"document.querySelectorAll('.respuesta[data-id]').length > {n}", timeout=180000)
    segundos = time.perf_counter() - inicio
    eventos, t0 = pagina.evaluate("[window.__eventos, window.__inicio]")
    final = next(t for paso, t in eventos if paso == "final")
    pasos = [(paso, t) for paso, t in eventos if paso != "final" and t < final]
    comprobar("streaming: el indicador cambia de paso antes de la respuesta", pasos,
              " · ".join(f"{paso} a {(t - t0) / 1000:.1f} s" for paso, t in pasos)
              + f" · respuesta a {(final - t0) / 1000:.1f} s")
    pagina.wait_for_timeout(700)       # animaciones del gráfico
    tarjeta = pagina.locator(".respuesta[data-id]").nth(n)
    al_principio(pagina, pagina.locator(".intercambio").nth(n))
    pagina.screenshot(path=carpeta / f"{id_}_2_respuesta.png")
    return tarjeta, segundos


def revisar_estructura(tarjeta, segundos):
    """Pregunta en burbuja, respuesta con avatar y sin marco; todo lo demás, plegado."""
    intercambio = tarjeta.locator("xpath=ancestor::section[contains(@class,'intercambio')]")
    comprobar("pregunta en burbuja y respuesta con avatar", intercambio.locator(".burbuja").count() == 1
              and intercambio.locator(".avatar").count() == 1, f"{segundos:.1f} s en el navegador")
    plegados = tarjeta.locator(".plegado.abierto").count()
    comprobar("fuentes y detalles plegados por defecto", plegados == 0)


def revisar_detalles(pagina, carpeta, id_, tarjeta):
    tarjeta.locator(".boton-mas").click()
    tarjeta.locator(".ver-detalles").click()
    pagina.wait_for_timeout(450)
    esperar_quieto(pagina)
    detalles = tarjeta.locator('.plegado[data-panel="detalles"]')
    tipo = detalles.locator(".chip-tipo").inner_text()
    latencias = " ".join(detalles.locator(".latencias").inner_text().split())
    comprobar("«Detalles técnicos»: tipo, latencia por paso y coste", "Total" in latencias and "US$" in detalles.inner_text(),
              f"{tipo} · {latencias}")
    pagina.screenshot(path=carpeta / f"{id_}_6_detalles.png")
    tarjeta.locator(".boton-mas").click()
    tarjeta.locator(".ver-detalles").click()          # se vuelve a plegar


def revisar_citas(pagina, carpeta, id_, tarjeta):
    citas = tarjeta.locator(".texto-respuesta .cita")
    comprobar("marcas [n] interactivas en el texto", citas.count() > 0, f"{citas.count()} marcas")
    if not citas.count():
        return
    boton = tarjeta.locator(".boton-fuentes")
    comprobar("línea «Fuentes (n)» bajo la respuesta", boton.count() == 1, boton.inner_text() if boton.count() else "")
    cita = citas.nth(min(1, citas.count() - 1))
    cita.scroll_into_view_if_needed()
    cita.hover()
    pagina.wait_for_selector("#flotante.visible", timeout=3000)
    pagina.wait_for_timeout(300)          # fin del fundido de la tarjeta
    texto = pagina.locator("#flotante .f-cita").inner_text()
    pagina.screenshot(path=carpeta / f"{id_}_3_cita.png")
    comprobar("tarjeta flotante con el texto citado", len(texto) > 20, texto[:70] + "…")
    cita.click()
    pagina.wait_for_selector(".ev.resaltada", timeout=3000)
    pagina.wait_for_timeout(900)
    esperar_quieto(pagina)
    n = cita.get_attribute("data-n")
    resaltada = pagina.locator(".ev.resaltada .ev-num").inner_text()
    abierto = tarjeta.locator('.plegado[data-panel="fuentes"].abierto').count() == 1
    comprobar("clic: se despliegan las fuentes y se resalta su tarjeta", abierto and resaltada == n,
              f"[{n}] -> tarjeta {resaltada}")
    pagina.screenshot(path=carpeta / f"{id_}_4_fuentes.png")
    pagina.mouse.move(5, 300)
    boton.click()                                      # se vuelven a plegar


def revisar_datos(pagina, carpeta, id_, tarjeta):
    datos = tarjeta.locator(".seccion-datos")
    if not datos.count():
        return
    lienzo = datos.locator(".grafico canvas").count()
    destacados = datos.locator(".destacado").count()
    comprobar("gráfico visible (o cifra destacada)", lienzo or destacados,
              "gráfico" if lienzo else f"{destacados} cifras destacadas")
    comprobar("tabla y SQL plegadas por defecto", datos.locator("details.ver-datos[open]").count() == 0)
    datos.locator("details.ver-datos summary").click()
    pagina.wait_for_timeout(300)
    filas = datos.locator("table.tabla tbody tr").count()
    sql = datos.locator(".sql pre").inner_text()
    comprobar("«Ver datos y consulta»: tabla con valores exactos", filas > 0, f"{filas} filas")
    comprobar("«Ver datos y consulta»: SQL con sus parámetros", "SELECT" in sql and "parámetros" in sql)
    al_principio(pagina, datos)
    pagina.screenshot(path=carpeta / f"{id_}_5_datos.png")
    datos.locator("details.ver-datos summary").click()


def revisar_auditoria(pagina, carpeta, id_, tarjeta):
    tarjeta.locator(".boton-mas").click()
    tarjeta.locator(".auditar").click()
    pagina.wait_for_selector("#modal .pestana", timeout=10000)
    pestanas = pagina.locator("#modal .pestana").all_inner_texts()
    bloques = pagina.locator("#modal .bloque-busqueda").count()
    pagina.wait_for_timeout(300)
    pagina.screenshot(path=carpeta / f"{id_}_7_auditoria.png")
    comprobar("menú «···» → «Qué se envió al LLM»", len(pestanas) >= 1,
              f"{len(pestanas)} llamadas: {' | '.join(' '.join(p.split()) for p in pestanas)}; {bloques} bloques search_result")
    pagina.click("#modal-cerrar")


def revisar_abstencion(pagina, carpeta, id_, tarjeta, frase_exacta):
    frase = tarjeta.locator(".abstencion-frase").inner_text()
    motivo = tarjeta.locator(".abstencion-motivo").inner_text()
    comprobar("abstención con la frase exacta y el motivo", frase == frase_exacta and motivo, f"«{frase}» · {motivo}")
    tarjeta.locator("details.por-que summary").click()
    pagina.wait_for_timeout(300)
    capa = tarjeta.locator(".capa.detiene").all_inner_texts()
    comprobar("«¿Por qué?»: la cadena de capas con la que la detiene", capa, ", ".join(c.split("\n")[0] for c in capa))
    pagina.screenshot(path=carpeta / f"{id_}_3_por_que.png")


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
    for vieja in carpeta.glob("*.png"):
        vieja.unlink()

    with sync_playwright() as p:
        navegador = p.chromium.launch(channel="msedge", headless=not args.ver)
        pagina = navegador.new_page(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
        errores_js, externas = [], []
        pagina.on("pageerror", lambda e: errores_js.append(str(e)))
        # La página no debe pedir nada fuera del servidor local (ni CDN ni fuentes externas).
        pagina.on("request", lambda r: externas.append(r.url) if not r.url.startswith(url) else None)
        pagina.goto(url)
        pagina.wait_for_function("document.querySelector('#e-frag').textContent !== '—'", timeout=20000)
        pagina.wait_for_timeout(700)
        pagina.screenshot(path=carpeta / "00_inicio.png")
        sugerencias = pagina.locator(".sugerencia").all_inner_texts()
        comprobar("pantalla inicial con 4 sugerencias", len(sugerencias) == 4,
                  " | ".join(s.split("\n")[0] for s in sugerencias))
        pagina.click("#boton-acerca")
        pagina.wait_for_timeout(350)
        pagina.screenshot(path=carpeta / "01_acerca.png")
        comprobar("«Acerca del sistema»: estado, configuración y corpus", pagina.locator("#acerca[open]").count(),
                  f"{pagina.locator('#texto-estado').inner_text()} · {pagina.locator('#e-llm').inner_text()} · "
                  f"{pagina.locator('#e-frag').inner_text()} fragmentos")
        pagina.click("#acerca [data-cerrar]")

        for n, id_ in enumerate(args.ids):
            tarjeta, segundos = preguntar(pagina, carpeta, id_, preguntas.loc[id_, "pregunta"], n)
            revisar_estructura(tarjeta, segundos)
            if tarjeta.locator(".abstencion").count():
                revisar_abstencion(pagina, carpeta, id_, tarjeta, config["mensajes"]["abstencion"])
            else:
                revisar_citas(pagina, carpeta, id_, tarjeta)
                revisar_datos(pagina, carpeta, id_, tarjeta)
                revisar_detalles(pagina, carpeta, id_, tarjeta)
            revisar_auditoria(pagina, carpeta, id_, tarjeta)

        pagina.click("#boton-acerca")
        with pagina.expect_download() as descarga:
            pagina.click("#exportar")
        archivo = carpeta / descarga.value.suggested_filename
        descarga.value.save_as(archivo)
        hoja = openpyxl.load_workbook(archivo)["Sesión"]
        comprobar("«Acerca del sistema» → exportación de la sesión a Excel", hoja.max_row - 1 >= len(args.ids),
                  f"{archivo.name}: {hoja.max_row - 1} preguntas")
        pagina.click("#acerca [data-cerrar]")

        # Portátil: la misma conversación a 1366×768, con la primera respuesta arriba.
        pagina.set_viewport_size({"width": 1366, "height": 768})
        pagina.wait_for_timeout(500)
        al_principio(pagina, pagina.locator(".intercambio").nth(len(args.ids) > 2 and 2 or 0))
        pagina.screenshot(path=carpeta / "08_portatil_1366.png")
        portatil = navegador.new_page(viewport={"width": 1366, "height": 768})
        portatil.goto(url)
        portatil.wait_for_function("document.querySelector('#e-frag').textContent !== '—'", timeout=20000)
        portatil.wait_for_timeout(700)
        portatil.screenshot(path=carpeta / "09_portatil_inicio.png")
        comprobar("sin errores de JavaScript", not errores_js, "; ".join(errores_js)[:200])
        comprobar("ninguna petición fuera del servidor local", not externas, ", ".join(externas)[:200])
        navegador.close()

    fallos = [r for r in RESULTADOS if not r[1]]
    print(f"\n{len(RESULTADOS) - len(fallos)}/{len(RESULTADOS)} comprobaciones correctas. Capturas en {carpeta}")
    raise SystemExit(1 if fallos else 0)


if __name__ == "__main__":
    main()
