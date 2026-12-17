/* La memoria económica — lógica de la interfaz (JavaScript sin frameworks).
 *
 * - Envía la pregunta a POST /api/preguntar y lee la respuesta en streaming (Server-Sent
 *   Events): un evento «paso» por cada paso del asistente y un evento final «respuesta».
 * - Pinta la respuesta: texto con citas [n] interactivas, tipo, latencia y coste,
 *   suposiciones, alertas, cifras (tabla, gráfico y SQL) y la tarjeta de abstención.
 * - Panel derecho: las fuentes de la respuesta seleccionada.
 * - «Qué se envió al LLM»: modal con las llamadas de la pregunta (GET /api/auditoria/{id}).
 * Todo el texto que llega del servidor se escapa antes de insertarlo en la página.
 */
"use strict";

const PASOS = [
  ["interpretar", "Interpretar"], ["buscar", "Buscar"], ["datos", "Datos"],
  ["redactar", "Redactar"], ["verificar", "Verificar"],
];
const TIPOS = { cualitativa: "Cualitativa", cuantitativa: "Cuantitativa", mixta: "Mixta", fuera_de_alcance: "Fuera de alcance" };
// Paleta categórica validada (contraste, daltonismo y separación entre vecinos): orden fijo.
const SERIES = ["#1f4f96", "#c4761c", "#008a7a", "#c0453a", "#7b4fc4", "#5a7d0c"];
const APARTADO_NO_RESPONDIDO = "Lo que no se puede responder";

const $ = (selector, raiz = document) => raiz.querySelector(selector);
const estado = { ocupado: false, respuestas: new Map(), seleccionada: null, numero: 0, modelo: "", graficos: new Map() };

/* ---------------------------------------------------------------- utilidades */
function esc(texto) {
  return String(texto ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
const fmtEntero = n => Number(n).toLocaleString("es-ES", { useGrouping: "always" });
const fmtSeg = s => `${Number(s).toLocaleString("es-ES", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} s`;
const fmtCoste = c => `${Number(c).toLocaleString("es-ES", { minimumFractionDigits: 4, maximumFractionDigits: 4 })} US$`;
const fmtSim = s => Number(s).toLocaleString("es-ES", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
const claseTipoFuente = t => (t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const icono = {
  reloj: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>',
  moneda: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M14.8 9.2c-.5-.9-1.6-1.4-2.8-1.4-1.6 0-2.8.8-2.8 2.1 0 2.9 5.8 1.5 5.8 4.3 0 1.3-1.3 2.1-3 2.1-1.3 0-2.4-.6-2.9-1.5M12 6v1.8M12 16.3V18"/></svg>',
  fuentes: '<svg viewBox="0 0 24 24"><path d="M5 4.5h9l5 5v10H5z M14 4.5v5h5"/></svg>',
  auditoria: '<svg viewBox="0 0 24 24"><path d="M4 6.5h16v11H4z M4 7l8 6 8-6"/></svg>',
  alerta: '<svg viewBox="0 0 24 24"><path d="M12 4l9 15.5H3z M12 10v4.2 M12 17h.01"/></svg>',
  info: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M12 11v5 M12 8h.01"/></svg>',
  enlace: '<svg viewBox="0 0 24 24"><path d="M14 5h5v5 M19 5l-8 8 M17 13.5V19H5V7h5.5"/></svg>',
  check: '<svg viewBox="0 0 24 24"><path d="M5.5 12.5l4 4 9-9"/></svg>',
  abstencion: '<svg viewBox="0 0 24 24"><path d="M7 12h10"/></svg>',
};

/* ---------------------------------------------------------------- estado del sistema */
async function cargarEstado() {
  try {
    const r = await fetch("/api/estado");
    if (!r.ok) throw new Error(r.status);
    const e = await r.json();
    estado.modelo = e.modelo_llm;
    $("#e-llm").textContent = e.modelo_llm;
    $("#e-emb").textContent = e.modelo_embeddings.split("/").pop();
    $("#e-emb").title = e.modelo_embeddings;
    $("#e-umbral").textContent = `${String(e.umbral).replace(".", ",")} · ${e.top_k}`;
    $("#e-frag").textContent = fmtEntero(e.fragmentos);
    $("#e-docs").textContent = fmtEntero(e.documentos);
    $("#e-obs").textContent = fmtEntero(e.observaciones);
    $("#e-ind").textContent = fmtEntero(e.indicadores);
    $("#e-amb").textContent = fmtEntero(e.ambitos);
    $("#v-textos").textContent = `${fmtEntero(e.documentos)} documentos en ${fmtEntero(e.fragmentos)} fragmentos: Wikipedia, informes institucionales, artículos académicos y discursos`;
    $("#v-datos").textContent = `${fmtEntero(e.observaciones)} observaciones de ${e.indicadores} indicadores en ${e.ambitos} ámbitos: Banco Mundial, FMI, Maddison, FRED y Eurostat`;
    pintarEjemplos(e.ejemplos);
    ponerEstado(estado.ocupado ? "ocupado" : "listo");
  } catch {
    ponerEstado("caido");
    setTimeout(cargarEstado, 4000);
  }
}

function ponerEstado(clase) {
  const textos = { listo: "Listo · índice y base cargados", ocupado: "Respondiendo…", caido: "Sin conexión con el servidor" };
  $("#punto-estado").className = `punto ${clase}`;
  $("#texto-estado").textContent = textos[clase];
}

function pintarEjemplos(ejemplos) {
  const caja = $("#ejemplos");
  caja.innerHTML = ejemplos.map((e, i) => `<button type="button" class="ejemplo" data-i="${i}">
      <span class="tipo-ejemplo">${esc(e.tipo)}</span><span class="texto-ejemplo">${esc(e.pregunta)}</span></button>`).join("");
  caja.querySelectorAll(".ejemplo").forEach(b => b.addEventListener("click", () => preguntar(ejemplos[b.dataset.i].pregunta)));
  bloquear(estado.ocupado);
}

function bloquear(ocupado) {
  estado.ocupado = ocupado;
  $("#entrada").disabled = ocupado;
  $("#enviar").disabled = ocupado;
  $("#enviar").classList.toggle("girando", ocupado);
  document.querySelectorAll(".ejemplo").forEach(b => (b.disabled = ocupado));
  if (!$("#punto-estado").classList.contains("caido")) ponerEstado(ocupado ? "ocupado" : "listo");
}

/* ---------------------------------------------------------------- preguntar (streaming) */
async function preguntar(pregunta) {
  pregunta = pregunta.trim();
  if (!pregunta || estado.ocupado) return;
  $("#vacio")?.remove();
  $("#entrada").value = "";
  ajustarEntrada();
  bloquear(true);

  estado.numero += 1;
  const bloque = document.createElement("section");
  bloque.className = "intercambio";
  bloque.innerHTML = `<div class="pregunta"><span class="pregunta-num">${estado.numero}</span>
      <h3 class="pregunta-texto">${esc(pregunta)}</h3></div>
      <article class="respuesta" tabindex="-1"></article>`;
  $("#conversacion").appendChild(bloque);
  const tarjeta = $(".respuesta", bloque);
  const progreso = new Progreso(tarjeta);
  requestAnimationFrame(() => bloque.scrollIntoView({ behavior: "smooth", block: "start" }));

  let final = null;
  try {
    const r = await fetch("/api/preguntar", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pregunta }),
    });
    if (!r.ok) throw new Error(`El servidor respondió ${r.status}: ${(await r.text()).slice(0, 300)}`);
    await leerEventos(r.body, (nombre, datos) => {
      if (nombre === "paso") progreso.paso(datos);
      else if (nombre === "respuesta") final = datos;
      else if (nombre === "error") throw new Error(datos.mensaje);
    });
    if (!final) throw new Error("La conexión terminó sin respuesta.");
    progreso.terminar();
    pintarRespuesta(tarjeta, final, progreso);
  } catch (error) {
    progreso.terminar(true);
    pintarError(tarjeta, error.message || String(error), pregunta);
    if (error instanceof TypeError) { ponerEstado("caido"); cargarEstado(); }
  } finally {
    bloquear(false);
    $("#entrada").focus();
  }
}

/* Lee un flujo SSE (fetch no admite EventSource con POST): bloques separados por línea en blanco. */
async function leerEventos(cuerpo, alRecibir) {
  const lector = cuerpo.getReader();
  const decodificador = new TextDecoder();
  let pendiente = "";
  for (;;) {
    const { value, done } = await lector.read();
    if (done) break;
    pendiente += decodificador.decode(value, { stream: true });
    let corte;
    while ((corte = pendiente.indexOf("\n\n")) !== -1) {
      const bloque = pendiente.slice(0, corte);
      pendiente = pendiente.slice(corte + 2);
      let nombre = "message", datos = "";
      for (const linea of bloque.split("\n")) {
        if (linea.startsWith("event:")) nombre = linea.slice(6).trim();
        else if (linea.startsWith("data:")) datos += linea.slice(5).trim();
      }
      if (datos) alRecibir(nombre, JSON.parse(datos));
    }
  }
}

/* ---------------------------------------------------------------- línea de progreso */
class Progreso {
  constructor(tarjeta) {
    this.tarjeta = tarjeta;
    this.inicio = performance.now();
    this.estados = Object.fromEntries(PASOS.map(([c]) => [c, { estado: "pendiente" }]));
    tarjeta.innerHTML = `<div class="progreso">
        <ol class="pasos">${PASOS.map(([c, n], i) => `<li class="paso" data-paso="${c}">
          <span class="paso-marca">${i + 1}</span><span class="paso-nombre">${n}</span>
          <span class="paso-tiempo"></span></li>`).join("")}</ol>
        <div class="progreso-pie"><ul class="bitacora"><li class="vivo">Enviando la pregunta</li></ul>
          <div class="reloj"><span>0,0 s</span><small>tiempo total</small></div></div>
        <div class="esqueleto" hidden><span></span><span></span><span></span><span></span></div>
      </div>`;
    this.temporizador = setInterval(() => this.latir(), 100);
  }
  nodo(paso) { return this.tarjeta.querySelector(`.paso[data-paso="${paso}"]`); }
  anotar(texto, vivo = false) {
    const bitacora = this.tarjeta.querySelector(".bitacora");
    if (!bitacora) return;
    bitacora.querySelectorAll(".vivo").forEach(li => li.classList.remove("vivo"));
    const li = document.createElement("li");
    li.textContent = texto;
    if (vivo) li.classList.add("vivo");
    bitacora.appendChild(li);
  }
  paso(d) {
    const e = this.estados[d.paso];
    if (!e) return;
    const nodo = this.nodo(d.paso);
    if (d.estado === "inicio") {
      Object.assign(e, { estado: "activo", desde: performance.now() });
      nodo.className = "paso activo";
      const textos = {
        interpretar: "Interpretando la pregunta (router)", buscar: "Buscando en el índice de textos",
        datos: "Consultando DuckDB", verificar: "Verificando cifras y citas",
        redactar: `Redactando con ${estado.modelo || "el LLM"} a partir de ${d.evidencias} fragmento${d.evidencias === 1 ? "" : "s"} y ${d.series} serie${d.series === 1 ? "" : "s"}`,
      };
      this.anotar(textos[d.paso], true);
      this.tarjeta.querySelector(".esqueleto").hidden = d.paso !== "redactar";
    } else if (d.estado === "fin" || d.estado === "error") {
      Object.assign(e, { estado: d.estado === "fin" ? "hecho" : "error", duracion: d.duracion_s });
      nodo.className = `paso ${e.estado}`;
      nodo.querySelector(".paso-marca").innerHTML = d.estado === "fin" ? icono.check : "!";
      nodo.querySelector(".paso-tiempo").textContent = fmtSeg(d.duracion_s);
      const detalle = {
        interpretar: () => `Tipo detectado: ${TIPOS[d.tipo] || d.tipo}` + (d.elementos?.length ? ` · compara ${d.elementos.join(" / ")}` : ""),
        buscar: () => d.evidencias ? `${d.evidencias} fragmentos · mejor similitud ${fmtSim(d.mejor_similitud)} (umbral ${String(d.umbral).replace(".", ",")})`
                                   : `Ningún fragmento supera el umbral (mejor similitud ${fmtSim(d.mejor_similitud)})`,
        datos: () => `${d.series} serie${d.series === 1 ? "" : "s"} · ${fmtEntero(d.observaciones)} observaciones`,
        redactar: () => `Texto recibido (${fmtEntero(d.tokens_salida)} tokens de salida)`,
        verificar: () => d.reintentos ? "El verificador pidió una revisión de la respuesta" : "Cifras y citas comprobadas",
      };
      this.anotar(d.estado === "error" ? `Error: ${d.detalle}` : detalle[d.paso]());
      if (d.paso === "redactar") this.tarjeta.querySelector(".esqueleto").hidden = true;
    } else if (d.estado === "omitido") {
      e.estado = "omitido";
      nodo.className = "paso omitido";
      nodo.querySelector(".paso-marca").textContent = "–";
      nodo.querySelector(".paso-tiempo").textContent = "no aplica";
    }
  }
  latir() {
    const ahora = performance.now();
    const reloj = this.tarjeta.querySelector(".reloj span");
    if (reloj) reloj.textContent = fmtSeg((ahora - this.inicio) / 1000);
    for (const [clave, e] of Object.entries(this.estados)) {
      if (e.estado === "activo") this.nodo(clave).querySelector(".paso-tiempo").textContent = fmtSeg((ahora - e.desde) / 1000);
    }
  }
  terminar(conError = false) {
    clearInterval(this.temporizador);
    for (const [clave, e] of Object.entries(this.estados)) {
      if (e.estado === "pendiente" || e.estado === "activo") e.estado = conError ? "error" : "omitido";
    }
  }
}

/* ---------------------------------------------------------------- texto con formato y citas */
function enLinea(texto, numerosDatos) {
  return esc(texto)
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s.,;:)]|$)/g, "$1<em>$2</em>")
    .replace(/\[(\d+)\]/g, (_, n) => `<button type="button" class="cita${numerosDatos.has(Number(n)) ? " datos" : ""}" data-n="${n}" aria-label="Fuente ${n}">${n}</button>`);
}

/* Markdown mínimo de las respuestas: párrafos, títulos (### o una línea en negrita), listas. */
function formatear(texto, numerosDatos) {
  const salida = [];
  let parrafo = [], lista = null;
  const cerrarParrafo = () => { if (parrafo.length) salida.push(`<p>${enLinea(parrafo.join(" "), numerosDatos)}</p>`); parrafo = []; };
  const cerrarLista = () => { if (lista) salida.push(`</${lista}>`); lista = null; };
  for (const bruta of texto.split("\n")) {
    const linea = bruta.trim();
    let m;
    if (!linea) { cerrarParrafo(); cerrarLista(); continue; }
    if ((m = linea.match(/^#{1,6}\s+(.+)$/)) || (m = linea.match(/^\*\*([^*]+)\*\*:?$/))) {
      cerrarParrafo(); cerrarLista(); salida.push(`<h4>${enLinea(m[1].replace(/:$/, ""), numerosDatos)}</h4>`); continue;
    }
    if ((m = linea.match(/^[-*•]\s+(.+)$/)) || (m = linea.match(/^\d+[.)]\s+(.+)$/))) {
      cerrarParrafo();
      const tipo = /^\d/.test(linea) ? "ol" : "ul";
      if (lista !== tipo) { cerrarLista(); salida.push(`<${tipo}>`); lista = tipo; }
      salida.push(`<li>${enLinea(m[1], numerosDatos)}</li>`); continue;
    }
    cerrarLista(); parrafo.push(linea);
  }
  cerrarParrafo(); cerrarLista();
  return salida.join("");
}

/* El apartado final («Lo que no se puede responder…») y el aviso de cifras, con su propio estilo.
   El modelo lo escribe como título, como línea suelta o en negrita al principio de un párrafo. */
function realzarApartados(contenedor) {
  let titulo = [...contenedor.children].find(h => h.textContent.trim().startsWith(APARTADO_NO_RESPONDIDO));
  if (titulo) {
    if (titulo.tagName === "P" && /^Lo que no se puede responder[^.]*[.:]?$/.test(titulo.textContent.trim())) {
      const h4 = document.createElement("h4");
      h4.textContent = titulo.textContent.trim().replace(/[.:]$/, "");
      titulo.replaceWith(h4);
      titulo = h4;
    }
    const caja = document.createElement("div");
    caja.className = "no-respondido";
    titulo.before(caja);
    while (caja.nextSibling) caja.appendChild(caja.nextSibling);
  }
  contenedor.querySelectorAll("p").forEach(p => { if (p.textContent.startsWith("Atención: las siguientes cifras")) p.classList.add("aviso-cifras"); });
}

/* ---------------------------------------------------------------- respuesta */
function pintarRespuesta(tarjeta, d, progreso) {
  estado.respuestas.set(d.id, d);
  tarjeta.dataset.id = d.id;
  tarjeta.classList.add("seleccionable");
  const numerosDatos = new Set(d.fuentes.filter(f => f.clase === "datos").map(f => f.numero));
  const partes = [];

  partes.push(`<header class="meta-respuesta">
      <span class="chip-tipo ${esc(d.tipo)}">${esc(TIPOS[d.tipo] || d.tipo)}</span>
      <span class="metrica" title="Latencia total">${icono.reloj}${fmtSeg(d.latencias.total)}</span>
      <span class="metrica" title="Coste estimado de las llamadas al LLM">${icono.moneda}${fmtCoste(d.coste_usd)}</span>
      ${d.fuentes.length ? `<span class="metrica">${icono.fuentes}${d.fuentes.length} fuente${d.fuentes.length === 1 ? "" : "s"} citada${d.fuentes.length === 1 ? "" : "s"}</span>` : ""}
      <span class="separador"></span>
      <button type="button" class="boton-texto auditar">${icono.auditoria}Qué se envió al LLM</button>
    </header>`);

  if (d.suposiciones.length && !d.abstencion) {
    partes.push(`<div class="suposiciones">${icono.info}<div><strong>Supuestos de la consulta.</strong>
        <ul>${d.suposiciones.map(s => `<li>${esc(s)}</li>`).join("")}</ul></div></div>`);
  }
  if (d.alertas.length) {
    const delVerificador = a => /^(Verificador|Número sin respaldo|Cifra sin cita|La respuesta no tenía)/.test(a);
    const graves = d.alertas.some(a => a.startsWith("Número sin respaldo") || a.startsWith("LLM no disponible"));
    const titulo = d.alertas.some(delVerificador) ? "Alertas del verificador" : "Avisos del sistema";
    partes.push(`<div class="alertas${graves ? " graves" : ""}" role="note"><p class="alertas-titulo">${icono.alerta}${titulo}</p>
        <ul>${d.alertas.map(a => `<li>${delVerificador(a) ? '<span class="origen">Verificador</span>' : ""}${esc(a.replace(/^Verificador:\s*/, ""))}</li>`).join("")}</ul></div>`);
  }

  if (d.abstencion) partes.push(tarjetaAbstencion(d));
  else partes.push(`<div class="texto-respuesta">${formatear(d.texto, numerosDatos)}</div>`);

  if (d.resultados.length) partes.push(`<section class="seccion-datos"></section>`);
  partes.push(desglose(d, progreso));
  tarjeta.innerHTML = partes.join("");
  if (!d.abstencion) realzarApartados($(".texto-respuesta", tarjeta));
  if (d.resultados.length) pintarDatos($(".seccion-datos", tarjeta), d);

  $(".auditar", tarjeta).addEventListener("click", ev => { ev.stopPropagation(); abrirAuditoria(d); });
  tarjeta.addEventListener("click", ev => { if (!ev.target.closest("button, a, summary, details, table, canvas")) seleccionar(d.id); });
  seleccionar(d.id);
  const total = estado.respuestas.size;
  $("#exportar").disabled = false;
  $("#contador-sesion").textContent = `${total} pregunta${total === 1 ? "" : "s"} en esta sesión`;
}

function tarjetaAbstencion(d) {
  // Cadena de capas que puede detener una respuesta; se marca la que la ha detenido.
  const capas = [["router", "Router"], ["umbral", "Umbral de similitud"], ["datos", "Datos (DuckDB)"], ["redactor", "Redactor (LLM)"], ["verificador", "Verificador"]];
  const detienen = d.capa_abstencion === "umbral y datos" ? ["umbral", "datos"] : [d.capa_abstencion];
  const nombres = { router: "el router: la pregunta queda fuera de alcance", umbral: "el umbral de similitud: ningún texto es suficientemente parecido",
    datos: "los datos: no hay cifras para lo que se pide", "umbral y datos": "el umbral de similitud y los datos: ni textos ni cifras",
    redactor: "el redactor (LLM): las evidencias no responden a la pregunta", verificador: "el verificador: la respuesta no tenía citas",
    "llm no disponible": "el LLM no está disponible" };
  const primera = Math.min(...detienen.map(c => capas.findIndex(([k]) => k === c)).filter(i => i >= 0));
  const lista = capas.map(([clave, nombre], i) => {
    const clase = detienen.includes(clave) ? "detiene" : (i < primera ? "pasada" : "");
    return `<li class="capa ${clase}">${esc(nombre)}</li>`;
  }).join("");
  return `<div class="abstencion" role="status">
      <div class="abstencion-icono">${icono.abstencion}</div>
      <div><p class="abstencion-etiqueta">Abstención</p>
        <p class="abstencion-frase">${esc(d.texto)}</p>
        <p class="abstencion-motivo"><strong>Lo ha detenido</strong> ${esc(nombres[d.capa_abstencion] || d.capa_abstencion)}.</p>
        <p class="abstencion-detalle">${esc(d.motivo_abstencion)}</p>
        <ol class="capas" aria-label="Capas de control">${lista}</ol></div></div>`;
}

function desglose(d, progreso) {
  const lat = { interpretar: d.latencias.interpretar, buscar: d.latencias.buscar, datos: d.latencias.sql,
                redactar: d.latencias.redactar, verificar: d.latencias.verificar };
  const items = PASOS.map(([clave, nombre]) => {
    const omitido = progreso.estados[clave].estado === "omitido" || lat[clave] === undefined;
    return `<span class="${omitido ? "omitido" : ""}">${nombre} <strong>${omitido ? "—" : fmtSeg(lat[clave])}</strong></span>`;
  }).join("");
  const reintento = d.reintentos ? `<span>Revisión del verificador <strong>sí</strong></span>` : "";
  return `<footer class="desglose">${items}${reintento}<span class="total">Total <strong>${fmtSeg(d.latencias.total)}</strong></span></footer>`;
}

function pintarError(tarjeta, mensaje, pregunta) {
  tarjeta.innerHTML = `<div class="error-tarjeta" role="alert"><h3>No se ha podido completar la respuesta</h3>
      <p>${esc(mensaje)}</p><button type="button" class="boton-reintentar">Reintentar</button></div>`;
  $(".boton-reintentar", tarjeta).addEventListener("click", () => { tarjeta.closest(".intercambio").remove(); estado.numero -= 1; preguntar(pregunta); });
}

/* ---------------------------------------------------------------- cifras: selector, gráfico, tabla y SQL */
function pintarDatos(caja, d) {
  const series = [...d.resultados].sort((a, b) => (a.numero ?? 999) - (b.numero ?? 999));
  caja.innerHTML = `<div class="datos-cabecera"><h4>Cifras de la base de datos</h4>
      <span>${series.length} serie${series.length === 1 ? "" : "s"} consultada${series.length === 1 ? "" : "s"} en DuckDB · valores exactos</span></div>
    ${series.length > 1 ? `<div class="selector-series" role="tablist">${series.map((s, i) => `<button type="button" role="tab" class="serie-chip" data-i="${i}">
        ${s.numero ? `<span class="cita datos">${s.numero}</span>` : ""}<span class="nombre">${esc(s.indicador)}</span>
        <small>${esc(abreviarInstitucion(s.institucion))}</small></button>`).join("")}</div>` : ""}
    <div class="serie-detalle"></div>`;
  const mostrar = i => {
    caja.querySelectorAll(".serie-chip").forEach(b => b.classList.toggle("activa", Number(b.dataset.i) === i));
    pintarSerie($(".serie-detalle", caja), series[i], d.id);
  };
  caja.querySelectorAll(".serie-chip").forEach(b => b.addEventListener("click", () => mostrar(Number(b.dataset.i))));
  caja.mostrarSerie = source => { const i = series.findIndex(s => s.source === source); if (i >= 0) mostrar(i); };
  mostrar(0);
}

function abreviarInstitucion(texto) {
  const cortos = [["Banco Mundial", "Banco Mundial"], ["Fondo Monetario", "FMI"], ["Federal Reserve", "FRED"],
                  ["Eurostat", "Eurostat"], ["Maddison", "Maddison"], ["Groningen", "Maddison"]];
  return (cortos.find(([clave]) => texto.includes(clave)) || [null, texto])[1];
}

function pintarSerie(caja, s, idRespuesta) {
  const ambitos = [...new Set(s.filas.map(f => f.ambito))];
  const anios = [...new Set(s.filas.map(f => f.anio))].sort((a, b) => a - b);
  const valor = new Map(s.filas.map(f => [`${f.ambito}|${f.anio}`, f]));
  const periodo = s.periodo[0] === s.periodo[1] ? s.periodo[0] : `${s.periodo[0]}–${s.periodo[1]}`;

  // Forma: serie temporal (≥ 3 años) -> líneas; varios ámbitos con 1-2 años -> barras;
  // un solo ámbito con 1-2 valores -> cifras destacadas (no hace falta un gráfico).
  let visual = "";
  if (anios.length >= 3) visual = "lineas";
  else if (ambitos.length >= 2) visual = "barras";
  else if (s.filas.length) visual = "destacados";

  const partes = [`<p class="serie-titulo">${s.numero ? `<span class="cita datos" style="pointer-events:none">${s.numero}</span> ` : ""}${esc(s.indicador)}
      <small>${esc(ambitos.join(", ") || s.ambitos.join(", "))} · periodo consultado ${periodo} · ${esc(s.institucion)}</small></p>`];
  if (visual === "destacados") {
    partes.push(`<div class="destacados">${s.filas.map(f => `<div class="destacado"><div class="etiqueta">${esc(f.ambito)}, ${f.anio}</div>
        <div class="valor">${esc(f.texto)}</div><div class="unidad">${esc(s.unidad)}</div></div>`).join("")}</div>`);
  } else if (visual) {
    const nombres = visual === "lineas" ? ambitos : anios.map(String);
    partes.push(`<div class="grafico"><canvas role="img" aria-label="${esc(`Gráfico de ${s.indicador}`)}"></canvas></div>`);
    if (nombres.length >= 2) {
      partes.push(`<div class="leyenda">${nombres.slice(0, SERIES.length).map((n, i) => `<span><i class="${visual === "barras" ? "barra" : ""}" style="background:${SERIES[i]}"></i>${esc(n)}</span>`).join("")}
        ${nombres.length > SERIES.length ? `<span>(+${nombres.length - SERIES.length} en la tabla)</span>` : ""}</div>`);
    }
  }

  // Tabla: años en filas y ámbitos en columnas, con los valores tal como están en DuckDB.
  partes.push(`<div class="tabla-envoltorio"><table class="tabla"><thead><tr><th>Año</th>${ambitos.map(a => `<th>${esc(a)}</th>`).join("")}</tr></thead>
      <tbody>${anios.map(anio => `<tr><td>${anio}</td>${ambitos.map(a => {
        const f = valor.get(`${a}|${anio}`);
        return f ? `<td>${esc(f.texto)}</td>` : `<td class="vacio-celda">—</td>`;
      }).join("")}</tr>`).join("")}</tbody></table></div>`);

  partes.push(`<dl class="serie-meta">
      <dt>Unidad</dt><dd>${esc(s.unidad)} <span style="color:var(--texto-3)">(en la fuente: ${esc(s.unidad_fuente)})</span></dd>
      <dt>Año base</dt><dd>${esc(s.anio_base || "no aplica")}</dd>
      <dt>Precios</dt><dd>${esc({ real: "reales (constantes)", nominal: "nominales (corrientes)", no_aplica: "no aplica" }[s.precios] || s.precios)}</dd>
      <dt>Fuente</dt><dd>${esc(s.institucion)} — ${esc(s.fuente_nombre)} · <a href="${esc(s.url)}" target="_blank" rel="noopener">URL de descarga</a> · descargado el ${esc(s.fecha_descarga)}</dd>
      <dt>Indicador</dt><dd><code>${esc(s.indicador_id)}</code> · operación <code>${esc(s.operacion)}</code>${s.origen !== "router" ? ` · ${esc(s.origen)}` : ""}</dd>
      ${s.composiciones.map(c => `<dt>Agregado</dt><dd>${esc(c)}</dd>`).join("")}
    </dl>`);
  if (s.calculos.length) partes.push(`<ul class="lista-notas calculos">${s.calculos.map(c => `<li>${esc(c)}</li>`).join("")}</ul>`);
  if (s.avisos.length) partes.push(`<ul class="lista-notas avisos">${s.avisos.map(a => `<li>${esc(a)}</li>`).join("")}</ul>`);
  partes.push(`<details class="sql"><summary>Consulta SQL y parámetros (${s.sql.length})</summary>
      <pre>${s.sql.map(q => `${esc(q.sql)}\n<span class="param">parámetros: ${esc(JSON.stringify(q.parametros))}</span>`).join("\n\n")}</pre></details>`);
  caja.innerHTML = partes.join("");

  const clave = idRespuesta;            // un gráfico vivo por respuesta: el de la serie elegida
  estado.graficos.get(clave)?.destroy();
  estado.graficos.delete(clave);
  if (visual === "lineas" || visual === "barras") {
    const grafico = dibujarGrafico($("canvas", caja), s, visual, ambitos, anios, valor);
    if (grafico) estado.graficos.set(clave, grafico);
  }
}

function dibujarGrafico(lienzo, s, visual, ambitos, anios, valor) {
  if (!window.Chart) return null;
  const formato = v => Number(v).toLocaleString("es-ES", { maximumFractionDigits: 2 });
  const comunes = {
    responsive: true, maintainAspectRatio: false, animation: { duration: 450 },
    interaction: { mode: visual === "lineas" ? "index" : "nearest", intersect: false },
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: "#0a1730", titleColor: "#fff", bodyColor: "#e7e2d4", padding: 10, cornerRadius: 6, boxPadding: 4,
        titleFont: { family: "Segoe UI, system-ui, sans-serif", size: 13, weight: "600" },
        bodyFont: { family: "Segoe UI, system-ui, sans-serif", size: 13 },
        callbacks: {
          label: c => {
            const f = visual === "lineas" ? valor.get(`${c.dataset.label}|${c.label}`) : valor.get(`${c.label}|${c.dataset.label}`);
            return ` ${c.dataset.label}: ${f ? f.texto : formato(c.parsed.y)} ${s.unidad}`;
          },
        },
      },
    },
    scales: {
      x: { grid: { display: false }, border: { color: "#d8ceb8" }, ticks: { color: "#475063", font: { size: 12 }, autoSkipPadding: 12, maxRotation: 0 } },
      y: {
        grid: { color: "#eee7d8" }, border: { display: false },
        ticks: { color: "#475063", font: { size: 12 }, callback: v => formato(v), maxTicksLimit: 6 },
        title: { display: true, text: s.unidad, color: "#636b7b", font: { size: 12 } },
      },
    },
  };
  let datos;
  if (visual === "lineas") {
    const muchos = anios.length > 24;
    datos = {
      labels: anios.map(String),
      datasets: ambitos.slice(0, SERIES.length).map((a, i) => ({
        label: a, data: anios.map(anio => valor.get(`${a}|${anio}`)?.valor ?? null),
        borderColor: SERIES[i], backgroundColor: SERIES[i], borderWidth: 2, tension: 0, spanGaps: false,
        pointRadius: muchos ? 0 : 4, pointHoverRadius: 6, pointBorderColor: "#fffefb", pointBorderWidth: 2,
        borderJoinStyle: "round", borderCapStyle: "round",
      })),
    };
  } else {
    datos = {
      labels: ambitos,
      datasets: anios.slice(0, SERIES.length).map((anio, i) => ({
        label: String(anio), data: ambitos.map(a => valor.get(`${a}|${anio}`)?.valor ?? null),
        backgroundColor: SERIES[i], borderRadius: 4, borderSkipped: "start", maxBarThickness: 26,
        categoryPercentage: .7, barPercentage: .9, borderColor: "#fffefb", borderWidth: { left: 1, right: 1 },
      })),
    };
  }
  return new Chart(lienzo, { type: visual === "lineas" ? "line" : "bar", data: datos, options: comunes });
}

/* ---------------------------------------------------------------- panel de evidencias */
function seleccionar(id) {
  const d = estado.respuestas.get(id);
  if (!d) return;
  estado.seleccionada = id;
  document.querySelectorAll(".respuesta").forEach(t => t.classList.toggle("seleccionada", t.dataset.id === id));
  const lista = $("#lista-evidencias");
  const nTexto = d.evidencias.length;
  $("#evidencias-resumen").textContent = d.fuentes.length
    ? `${d.fuentes.length} fuente${d.fuentes.length === 1 ? "" : "s"} citada${d.fuentes.length === 1 ? "" : "s"}` + (nTexto ? ` · ${nTexto} recuperada${nTexto === 1 ? "" : "s"} sin citar` : "")
    : (nTexto ? `${nTexto} fragmentos recuperados, ninguno citado` : "Esta respuesta no tiene fuentes");
  if (!d.fuentes.length && !nTexto) {
    lista.innerHTML = `<div class="evidencias-vacio"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M8 12h8"/></svg>
        <p>No se ha recuperado ninguna fuente para esta pregunta: ${esc(d.abstencion ? "el sistema se ha abstenido." : "")}</p></div>`;
    return;
  }
  const citadas = d.fuentes.map(f => tarjetaEvidencia(f, d.id)).join("");
  const resto = nTexto ? `<details class="recuperadas"${d.fuentes.length ? "" : " open"}><summary>Recuperadas y enviadas al LLM, sin citar (${nTexto})</summary>
      ${d.evidencias.map(e => tarjetaEvidencia(e, d.id)).join("")}</details>` : "";
  lista.innerHTML = (citadas ? `<p class="grupo-titulo">Citadas en la respuesta</p>${citadas}` : "") + resto;
  lista.scrollTop = 0;
  lista.querySelectorAll(".boton-ver-datos").forEach(b => b.addEventListener("click", () => {
    const tarjeta = document.querySelector(`.respuesta[data-id="${d.id}"]`);
    const caja = tarjeta?.querySelector(".seccion-datos");
    if (caja) { caja.mostrarSerie(b.dataset.source); caja.scrollIntoView({ behavior: "smooth", block: "start" }); }
    cerrarPanelMovil();
  }));
}

// Citas de una serie de datos: la API devuelve cada cita con el texto de las líneas que abarca
// («España, 2012: …; España, 2013: …»), así que la misma línea puede venir en dos citas. Se
// muestra cada línea una sola vez, en el orden en que aparece; los grupos que quedan vacíos se omiten.
function lineasDatos(citado) {
  const vistas = new Set();
  return citado.map(c => c.split(/;\s+/).map(l => l.trim().replace(/;$/, "")).filter(l => {
    if (!l || vistas.has(l)) return false;
    vistas.add(l);
    return true;
  })).filter(g => g.length).map(g => g.map(esc).join("<br>"));
}

function tarjetaEvidencia(f, idRespuesta) {
  const datos = f.clase === "datos";
  const citado = (f.citado?.length ? f.citado : (f.texto ? [f.texto] : [])).map(c => datos ? c : esc(c));
  const meta = datos
    ? [f.institucion, (f.ambitos || []).join(", "), f.periodo ? `${f.periodo[0]}–${f.periodo[1]}` : ""].filter(Boolean)
    : [f.institucion, f.anio, f.lugar].filter(Boolean);
  const umbral = Number($("#e-umbral").textContent.split(" ")[0].replace(",", ".")) || 0.6;
  const similitud = datos
    ? `<span>Consulta SQL exacta · sin similitud</span>`
    : `<span class="similitud" title="Similitud coseno con la consulta (la marca indica el umbral)">similitud ${fmtSim(f.similitud)}
        <span class="medidor"><b style="width:${Math.max(0, Math.min(1, f.similitud)) * 100}%"></b><i style="left:${umbral * 100}%"></i></span></span>`;
  const enlace = f.url ? `<a class="ev-enlace" href="${esc(f.url)}" target="_blank" rel="noopener">${datos ? "URL de descarga" : "Abrir la fuente"}${icono.enlace}</a>` : "";
  return `<article class="ev${f.numero ? "" : " no-citada"}" id="ev-${idRespuesta}-${esc(f.numero ?? f.source)}">
      <div class="ev-cabecera">${f.numero ? `<span class="ev-num${datos ? " datos" : ""}">${f.numero}</span>` : ""}
        <span class="etiqueta-fuente ${claseTipoFuente(f.tipo)}">${esc(f.tipo || "Texto")}</span>
        <span class="ev-id">${esc(datos ? f.indicador_id : f.fuente_id)}</span></div>
      <h3 class="ev-titulo">${esc(datos ? f.indicador : f.titulo)}</h3>
      <p class="ev-meta">${meta.map(esc).join(" · ")}</p>
      ${(datos ? lineasDatos(citado) : citado).map(c => `<blockquote class="ev-cita${datos ? " lineas" : ""}">${c}</blockquote>`).join("")}
      <div class="ev-pie${datos ? " datos" : ""}">${similitud}${datos ? `<button type="button" class="boton-ver-datos" data-source="${esc(f.source)}">Ver tabla y SQL</button>` : ""}${enlace}</div>
    </article>`;
}

function resaltarFuente(idRespuesta, n) {
  if (estado.seleccionada !== idRespuesta) seleccionar(idRespuesta);
  abrirPanelMovil();
  const tarjeta = document.getElementById(`ev-${idRespuesta}-${n}`);
  if (!tarjeta) return;
  document.querySelectorAll(".ev.resaltada").forEach(t => t.classList.remove("resaltada"));
  document.querySelectorAll(".cita.activa").forEach(c => c.classList.remove("activa"));
  document.querySelectorAll(`.respuesta[data-id="${idRespuesta}"] .cita[data-n="${n}"]`).forEach(c => c.classList.add("activa"));
  void tarjeta.offsetWidth;            // reinicia la animación si se pulsa dos veces
  tarjeta.classList.add("resaltada");
  tarjeta.scrollIntoView({ behavior: "smooth", block: "center" });
}

/* ---------------------------------------------------------------- tarjeta flotante de una cita */
const flotante = $("#flotante");
let citaBajoRaton = null;
function mostrarFlotante(boton) {
  const tarjeta = boton.closest(".respuesta");
  const d = estado.respuestas.get(tarjeta?.dataset.id);
  const f = d?.fuentes.find(x => x.numero === Number(boton.dataset.n));
  if (!f) return;
  const datos = f.clase === "datos";
  const citado = (f.citado || []).join(" · ");
  const recorte = citado.length > 420 ? `${citado.slice(0, 420).trimEnd()}…` : citado;
  const meta = datos ? [f.institucion, f.periodo ? `${f.periodo[0]}–${f.periodo[1]}` : ""] : [f.institucion, f.anio, f.lugar];
  flotante.innerHTML = `<div class="f-cabecera"><span class="f-num">${f.numero}</span><span class="f-tipo">${esc(f.tipo || "")}</span></div>
      <p class="f-titulo">${esc(datos ? f.indicador : f.titulo)}</p>
      <p class="f-meta">${meta.filter(Boolean).map(esc).join(" · ")}</p>
      <p class="f-cita${datos ? " lineas" : ""}">${esc(recorte)}</p>
      <p class="f-pie">Texto literal citado · clic para verla en el panel de evidencias</p>`;
  flotante.hidden = false;
  const caja = boton.getBoundingClientRect();
  const ancho = flotante.offsetWidth, alto = flotante.offsetHeight;
  let x = Math.min(Math.max(12, caja.left + caja.width / 2 - ancho / 2), innerWidth - ancho - 12);
  let y = caja.bottom + 10;
  if (y + alto > innerHeight - 12) y = caja.top - alto - 10;
  flotante.style.left = `${x}px`;
  flotante.style.top = `${Math.max(12, y)}px`;
  requestAnimationFrame(() => flotante.classList.add("visible"));
}
function ocultarFlotante() { flotante.classList.remove("visible"); flotante.hidden = true; }

document.addEventListener("mouseover", ev => {
  const cita = ev.target.closest(".texto-respuesta .cita");
  if (cita && cita !== citaBajoRaton) { citaBajoRaton = cita; mostrarFlotante(cita); }
  else if (!cita && citaBajoRaton) { citaBajoRaton = null; ocultarFlotante(); }
});
document.addEventListener("focusin", ev => { const cita = ev.target.closest(".texto-respuesta .cita"); if (cita) mostrarFlotante(cita); });
document.addEventListener("focusout", ev => { if (ev.target.closest(".cita")) ocultarFlotante(); });
document.addEventListener("click", ev => {
  const cita = ev.target.closest(".texto-respuesta .cita");
  if (cita) { ev.stopPropagation(); resaltarFuente(cita.closest(".respuesta").dataset.id, cita.dataset.n); }
}, true);
$("#conversacion").addEventListener("scroll", ocultarFlotante, { passive: true });

/* ---------------------------------------------------------------- modal de auditoría */
const PROPOSITOS = { interpretar: "Interpretar (router)", generar: "Redactar", comparar: "Redactar (comparación)", revisar: "Revisión del verificador" };

async function abrirAuditoria(d) {
  const modal = $("#modal");
  $("#modal-sub").textContent = `Pregunta ${d.id}`;
  $("#modal-pestanas").innerHTML = "";
  $("#modal-cuerpo").innerHTML = `<p class="cargando">Leyendo el registro de auditoría…</p>`;
  modal.showModal();
  try {
    const r = await fetch(`/api/auditoria/${encodeURIComponent(d.id)}`);
    if (!r.ok) throw new Error((await r.json()).detail || r.status);
    const a = await r.json();
    $("#modal-sub").textContent = `Pregunta ${a.id} · ${a.archivo} · ${a.llamadas.length} llamada${a.llamadas.length === 1 ? "" : "s"} al LLM`;
    $("#modal-pestanas").innerHTML = a.llamadas.map((l, i) => `<button type="button" role="tab" class="pestana" data-i="${i}">
        ${i + 1} · ${esc(PROPOSITOS[l.proposito] || l.proposito)}<small>${fmtSeg(l.latencia_s || 0)}</small></button>`).join("");
    const mostrar = i => {
      document.querySelectorAll(".pestana").forEach(p => p.classList.toggle("activa", Number(p.dataset.i) === i));
      $("#modal-cuerpo").innerHTML = vistaLlamada(a.llamadas[i]);
      $("#modal-cuerpo").scrollTop = 0;
    };
    document.querySelectorAll(".pestana").forEach(p => p.addEventListener("click", () => mostrar(Number(p.dataset.i))));
    // Se abre en la llamada de redacción, la que recibe las evidencias.
    const redaccion = a.llamadas.findIndex(l => l.proposito !== "interpretar");
    mostrar(redaccion >= 0 ? redaccion : 0);
  } catch (error) {
    $("#modal-cuerpo").innerHTML = `<div class="error-tarjeta"><h3>No se ha podido leer la auditoría</h3><p>${esc(error.message)}</p></div>`;
  }
}

function vistaLlamada(l) {
  const ficha = [
    ["Modelo", l.modelo], ["Effort", l.effort], ["Razonamiento", l.razonamiento],
    ["Tokens de entrada", `${fmtEntero(l.tokens_entrada ?? 0)}${l.tokens_cache_leidos ? ` (${fmtEntero(l.tokens_cache_leidos)} de caché)` : ""}`],
    ["Tokens de salida", `${fmtEntero(l.tokens_salida ?? 0)}${l.tokens_razonamiento ? ` (${fmtEntero(l.tokens_razonamiento)} de razonamiento)` : ""}`],
    ["Latencia", fmtSeg(l.latencia_s ?? 0)], ["Coste", fmtCoste(l.coste_usd ?? 0)], ["Herramientas", "ninguna"],
  ];
  const mensajes = l.mensajes.map(m => {
    const bloques = typeof m.content === "string" ? [{ type: "text", text: m.content }] : m.content;
    return bloques.map(b => b.type === "search_result"
      ? `<div class="bloque-busqueda"><header><b>${esc(b.source)}</b><span>${esc(b.title)}</span></header>
           <pre>${esc(b.content.map(c => c.text).join("\n"))}</pre></div>`
      : `<pre class="bloque-codigo">${esc(b.text)}</pre>`).join("");
  }).join("");
  const nBusqueda = l.mensajes.flatMap(m => (typeof m.content === "string" ? [] : m.content)).filter(b => b.type === "search_result").length;
  let texto = l.respuesta_texto || "";
  if (l.salida_estructurada) { try { texto = JSON.stringify(JSON.parse(texto), null, 2); } catch { /* se deja tal cual */ } }
  return `<div class="ficha-llamada">${ficha.map(([k, v]) => `<div><span>${esc(k)}</span><strong>${esc(v)}</strong></div>`).join("")}</div>
    ${l.nota ? `<p class="alertas" style="margin-bottom:1rem"><strong>Nota:</strong> ${esc(l.nota)}</p>` : ""}
    ${l.error ? `<div class="error-tarjeta" style="margin-bottom:1rem"><h3>Error de la llamada</h3><p>${esc(l.error)}</p></div>` : ""}
    <section class="seccion-modal"><h3>Prompt del sistema <small>${fmtEntero(l.sistema.length)} caracteres · igual en todas las preguntas (en caché)</small></h3>
      <details class="plegable"><summary>Mostrar el prompt del sistema completo</summary><pre class="bloque-codigo">${esc(l.sistema)}</pre></details></section>
    <section class="seccion-modal"><h3>Mensaje del usuario <small>${nBusqueda ? `${nBusqueda} bloques search_result con las citas activadas + la pregunta` : "la pregunta"}</small></h3>${mensajes}</section>
    <section class="seccion-modal"><h3>Respuesta del LLM <small>stop_reason: ${esc(l.stop_reason || "—")}</small></h3>
      <pre class="bloque-codigo">${esc(texto)}</pre>
      <details class="plegable" style="margin-top:.6rem"><summary>Bloques de la respuesta con sus citas (JSON de la API)</summary>
        <pre class="bloque-codigo">${esc(JSON.stringify(l.respuesta_bloques, null, 2))}</pre></details></section>`;
}

$("#modal-cerrar").addEventListener("click", () => $("#modal").close());
$("#modal").addEventListener("click", ev => { if (ev.target === ev.currentTarget) ev.currentTarget.close(); });

/* ---------------------------------------------------------------- panel en pantallas estrechas */
function abrirPanelMovil() { $("#panel-evidencias").classList.add("abierto"); }
function cerrarPanelMovil() { $("#panel-evidencias").classList.remove("abierto"); }
$("#abrir-panel").addEventListener("click", abrirPanelMovil);
$("#cerrar-panel").addEventListener("click", cerrarPanelMovil);

/* ---------------------------------------------------------------- entrada: Enter envía, Mayús+Enter salto */
function ajustarEntrada() {
  const t = $("#entrada");
  t.style.height = "auto";
  t.style.height = `${Math.min(t.scrollHeight, 9 * parseFloat(getComputedStyle(document.documentElement).fontSize))}px`;
}
$("#entrada").addEventListener("input", ajustarEntrada);
$("#entrada").addEventListener("keydown", ev => {
  if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); preguntar($("#entrada").value); }
});
$("#formulario").addEventListener("submit", ev => { ev.preventDefault(); preguntar($("#entrada").value); });
$("#exportar").addEventListener("click", () => { window.location.href = "/api/exportar"; });

if (window.Chart) {
  Chart.defaults.font.family = '"Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif';
  Chart.defaults.color = "#475063";
}
cargarEstado();
$("#entrada").focus();
