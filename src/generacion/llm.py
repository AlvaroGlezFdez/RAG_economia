"""Cliente del LLM: única puerta de entrada al modelo de lenguaje en todo el proyecto.

Todas las llamadas al LLM pasan por llamar(). Reglas que impone este módulo:
- Un único modelo (config.yaml: llm.modelo), con el SDK oficial de Anthropic.
- La clave se lee SOLO de la variable de entorno ANTHROPIC_API_KEY; nunca se imprime
  ni se escribe en ningún archivo.
- Sin herramientas: llamar() no acepta el parámetro `tools`, así que el modelo no puede
  buscar en la web ni hacer nada más que leer lo que se le envía y escribir texto. El
  enunciado solo permite que el LLM interprete la pregunta y redacte la respuesta.
- Auditoría: cada llamada (también las fallidas) se guarda en logs/llm_AAAA-MM-DD.jsonl
  con el mensaje completo enviado y la respuesta completa, para poder enseñar
  exactamente qué recibe el LLM, con los tokens, el coste estimado y la latencia. Cada
  línea lleva el identificador de la pregunta que la originó (ID_PREGUNTA, lo fija el
  asistente), para recuperar todas las llamadas de una pregunta (interfaz web: /api/auditoria).
- El prompt del sistema se marca para la caché de la API (llm.cachear_prompt_sistema):
  el del router incluye el catálogo de la base y es igual en todas las preguntas.
- Cualquier fallo (sin clave, sin conexión, error de la API, rechazo del modelo o
  respuesta cortada) lanza ErrorLLM con un mensaje claro.
"""

import contextvars
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache

import anthropic

from src.config import cargar_config, ruta

PROPOSITOS = ("interpretar", "generar", "comparar", "revisar")

# Pregunta en curso: el asistente lo fija al empezar a responder y cada llamada lo guarda en
# la auditoría. Es una variable de contexto, así que cada hilo tiene la suya.
ID_PREGUNTA = contextvars.ContextVar("id_pregunta", default="")


class ErrorLLM(Exception):
    """El LLM no ha dado una respuesta utilizable (sin clave, sin conexión, error de la
    API, rechazo o respuesta incompleta). Quien llama decide qué hacer: p. ej. usar la
    pregunta original o mostrar las evidencias con la frase de abstención."""


@dataclass
class RespuestaLLM:
    texto: str
    stop_reason: str
    tokens_entrada: int     # incluye los leídos y escritos en caché
    tokens_salida: int
    latencia_s: float
    coste_usd: float
    bloques: list           # bloques de contenido de la respuesta (con sus citas)


def coste(uso):
    """Coste estimado de una llamada en USD, con los precios de config.yaml."""
    cfg = cargar_config()["llm"]
    leidos = uso.cache_read_input_tokens or 0
    escritos = uso.cache_creation_input_tokens or 0
    entrada = (uso.input_tokens + leidos * cfg["factor_cache_lectura"]
               + escritos * cfg["factor_cache_escritura"])
    return (entrada * cfg["precio_entrada_usd_millon"] + uso.output_tokens * cfg["precio_salida_usd_millon"]) / 1e6


def tokens_entrada(uso):
    return uso.input_tokens + (uso.cache_read_input_tokens or 0) + (uso.cache_creation_input_tokens or 0)


@lru_cache(maxsize=1)
def cliente():
    cfg = cargar_config()["llm"]
    if cfg["proveedor"] != "anthropic":
        raise ErrorLLM(f"Proveedor de LLM no soportado: {cfg['proveedor']}")
    clave = os.environ.get("ANTHROPIC_API_KEY")
    if not clave:
        raise ErrorLLM("Falta la variable de entorno ANTHROPIC_API_KEY (ver README).")
    # Se pasa la clave explícitamente para que el SDK no use otras credenciales del equipo.
    return anthropic.Anthropic(api_key=clave, timeout=cfg["timeout_segundos"],
                               max_retries=cfg["reintentos"])


def registrar(entrada):
    """Añade una línea al registro de auditoría del día (logs/llm_AAAA-MM-DD.jsonl)."""
    carpeta = ruta(cargar_config()["rutas"]["logs"])
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = carpeta / f"llm_{datetime.now():%Y-%m-%d}.jsonl"
    with open(archivo, "a", encoding="utf-8") as f:
        f.write(json.dumps(entrada, ensure_ascii=False, default=str) + "\n")


def llamar(proposito, sistema, mensajes, esquema=None, nota=""):
    """Envía una petición al LLM y devuelve RespuestaLLM.

    proposito: "interpretar", "generar", "comparar" (la generación de una respuesta que compara
    varios elementos) o "revisar" (la regeneración que pide el verificador); elige el effort y el
    razonamiento de config.yaml y queda en la auditoría.
    sistema: prompt del sistema. mensajes: lista de mensajes (el último, del usuario).
    esquema: esquema JSON opcional; si se da, la API garantiza que la respuesta lo cumple
    (salida estructurada).
    nota: texto libre que queda en la auditoría (p. ej. «reintento del verificador»).
    """
    if proposito not in PROPOSITOS:
        raise ValueError(f"Propósito desconocido: {proposito}")
    cfg = cargar_config()["llm"]
    output_config = {"effort": cfg[f"effort_{proposito}"]}
    if esquema is not None:
        output_config["format"] = {"type": "json_schema", "schema": esquema}
    razonamiento = cfg[f"razonamiento_{proposito}"]
    if razonamiento not in ("adaptativo", "desactivado"):
        raise ValueError(f"llm.razonamiento_{proposito} debe ser adaptativo o desactivado")
    # El prompt del sistema se marca para la caché: no cambia entre preguntas.
    bloque_sistema = {"type": "text", "text": sistema}
    if cfg["cachear_prompt_sistema"]:
        bloque_sistema["cache_control"] = {"type": "ephemeral"}
    # Sin `tools` ni `temperature`: ver la cabecera del módulo y config.yaml.
    peticion = {"model": cfg["modelo"], "max_tokens": cfg["max_tokens"], "system": [bloque_sistema],
                "messages": mensajes, "output_config": output_config}
    if razonamiento == "desactivado":   # adaptativo es el comportamiento por defecto del modelo
        peticion["thinking"] = {"type": "disabled"}
    entrada = {"marca_tiempo": datetime.now().isoformat(timespec="milliseconds"),
               "id_pregunta": ID_PREGUNTA.get(), "proposito": proposito, "nota": nota, "peticion": peticion}

    inicio = time.perf_counter()
    try:
        respuesta = cliente().messages.create(**peticion)
    except ErrorLLM as error:
        _fallo(entrada, inicio, str(error))
        raise
    except anthropic.APIConnectionError as error:   # incluye el tiempo de espera agotado
        _fallo(entrada, inicio, f"{type(error).__name__}: {error}")
        raise ErrorLLM(f"No se pudo conectar con la API de Anthropic ({type(error).__name__}).") from error
    except anthropic.AuthenticationError as error:
        _fallo(entrada, inicio, f"AuthenticationError: {error.message}")
        raise ErrorLLM("La API rechazó la clave (ANTHROPIC_API_KEY no válida).") from error
    except anthropic.RateLimitError as error:
        _fallo(entrada, inicio, f"RateLimitError: {error.message}")
        raise ErrorLLM("Límite de peticiones de la API superado; inténtalo más tarde.") from error
    except anthropic.APIStatusError as error:
        _fallo(entrada, inicio, f"{type(error).__name__} ({error.status_code}): {error.message}")
        raise ErrorLLM(f"Error de la API ({error.status_code}): {error.message}") from error
    latencia = time.perf_counter() - inicio

    texto = "".join(b.text for b in respuesta.content if b.type == "text")   # por tipo, no por posición
    uso = respuesta.usage
    detalle_salida = getattr(uso, "output_tokens_details", None)
    registrar({**entrada, "respuesta": respuesta.to_dict(), "stop_reason": respuesta.stop_reason,
               "tokens_entrada": tokens_entrada(uso), "tokens_cache_leidos": uso.cache_read_input_tokens,
               "tokens_cache_escritos": uso.cache_creation_input_tokens, "tokens_salida": uso.output_tokens,
               # de los de salida, los del razonamiento interno (no forman parte del texto)
               "tokens_razonamiento": getattr(detalle_salida, "thinking_tokens", None),
               "coste_usd": round(coste(uso), 6), "latencia_s": round(latencia, 3)})

    if respuesta.stop_reason == "refusal":
        detalle = respuesta.stop_details.category if respuesta.stop_details else None
        raise ErrorLLM(f"El modelo rechazó la petición (categoría: {detalle}).")
    if respuesta.stop_reason == "max_tokens":
        raise ErrorLLM(f"Respuesta cortada al llegar a max_tokens ({cfg['max_tokens']}).")
    if not texto.strip():
        raise ErrorLLM(f"Respuesta sin texto (stop_reason: {respuesta.stop_reason}).")
    return RespuestaLLM(texto, respuesta.stop_reason, tokens_entrada(uso), uso.output_tokens, latencia,
                        coste(uso), list(respuesta.content))


def _fallo(entrada, inicio, error):
    registrar({**entrada, "error": error, "latencia_s": round(time.perf_counter() - inicio, 3)})
