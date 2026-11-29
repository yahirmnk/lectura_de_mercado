"""Explicación en lenguaje natural de un resultado: Gemini (SDK google-genai) o plantilla."""

import json
import logging
from typing import Any

from api.schemas.comun import AVISO
from core.config import Settings
from ml.montecarlo import NOTA_SESGO_ACCION, ticker_accion

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "Eres un divulgador financiero que explica, en español de México y con lenguaje sencillo, "
    "los resultados de un simulador educativo de inversiones llamado ProyectaIA. Recibirás "
    "los números de una simulación de Monte Carlo. Explica en 2 a 4 párrafos breves:\n"
    "1. Qué significan los escenarios P10 (pesimista: 1 de cada 10 casos termina por debajo), "
    "P50 (escenario central o mediana) y P90 (optimista: solo 1 de cada 10 casos lo supera), "
    "usando los montos concretos.\n"
    "2. La probabilidad de terminar con menos dinero del invertido y el rendimiento anual "
    "del escenario central.\n"
    "3. La nota de moneda (en qué moneda está la proyección y qué no incluye). Usa "
    "siempre la moneda del campo `moneda` (por ejemplo, MXN para una acción de la bolsa "
    "mexicana).\n"
    "4. Si `tipo` es `accion` (acción individual), menciona con claridad el sesgo de "
    "supervivencia descrito en `nota_sesgo` (la empresa se eligió sabiendo que hoy es "
    "exitosa) y que una sola empresa concentra el riesgo; sugiere compararla con un "
    "índice o con CETES, sin recomendar comprarla ni venderla.\n"
    "Reglas: son escenarios, no promesas; no recomiendes comprar, vender ni mantener ningún "
    "instrumento; no inventes datos que no estén en la entrada; no uses tablas. Termina "
    f'siempre con el aviso literal: "{AVISO}"'
)

CAMPOS_PROMPT = (
    "instrumento",
    "indice",
    "monto",
    "plazo_anios",
    "horizonte",
    "plazo_meses",
    "p10",
    "p50",
    "p90",
    "prob_perdida",
    "rendimiento_anualizado_p50",
    "rendimiento_total",
    "nota_moneda",
    "tasa_anual_pct",
    "valor_real_final",
    "inflacion_anual_supuesta",
    "version_modelo",
    "tipo",
    "moneda",
    "nota_sesgo",
)


def _moneda(resultado: dict[str, Any], settings: Settings) -> str:
    """Moneda del resultado; si falta: MXN para CETES y la del ticker en el resto."""
    if resultado.get("moneda") in ("USD", "MXN"):
        return str(resultado["moneda"])
    instrumento = str(resultado.get("instrumento", ""))
    if instrumento.upper() == settings.cetes_instrument.upper():
        return "MXN"
    accion = ticker_accion(instrumento, settings)
    return settings.moneda_ticker(accion or instrumento)


def _nota_sesgo(resultado: dict[str, Any], settings: Settings) -> str | None:
    """Nota de sesgo de supervivencia (solo acciones; se completa si el resultado no la trae)."""
    es_accion = resultado.get("tipo") == "accion" or (
        ticker_accion(str(resultado.get("instrumento", "")), settings) is not None
    )
    if not es_accion:
        return None
    return str(resultado.get("nota_sesgo") or NOTA_SESGO_ACCION)


def _dinero(x: float, moneda: str) -> str:
    """Formato 12,345.67 USD."""
    return f"{x:,.2f} {moneda}"


def explicacion_plantilla(resultado: dict[str, Any], settings: Settings) -> str:
    """Texto determinista construido con los números del resultado (sin red)."""
    m = _moneda(resultado, settings)
    monto, plazo = float(resultado["monto"]), float(resultado["plazo_anios"])
    p10, p50, p90 = (float(resultado[k]) for k in ("p10", "p50", "p90"))
    perdida = float(resultado["prob_perdida"])
    anual = resultado.get("rendimiento_anualizado_p50")
    plazo_txt = f"{plazo:g} año" + ("" if plazo == 1 else "s")
    if str(resultado.get("horizonte", "largo_12m")).startswith("corto"):
        meses = round(float(resultado.get("plazo_meses") or plazo * 12))
        plazo_txt = f"{meses} mes" + ("" if meses == 1 else "es")
    partes = [
        f"Si inviertes {_dinero(monto, m)} en {resultado['instrumento']} durante {plazo_txt}, "
        "el simulador no da una cifra exacta sino un rango de escenarios posibles.",
        f"En el escenario central (P50) terminarías con cerca de {_dinero(p50, m)}"
        + (f", equivalente a {float(anual):.1%} anual" if anual is not None else "")
        + f". En un escenario pesimista (P10) el valor sería de {_dinero(p10, m)} o menos "
        f"(1 de cada 10 casos), y en uno optimista (P90) de {_dinero(p90, m)} o más "
        "(también 1 de cada 10 casos).",
    ]
    if perdida > 0:
        partes.append(
            f"La probabilidad de terminar con menos dinero del que invertiste es de {perdida:.0%}."
        )
    else:
        partes.append(
            "En términos nominales no se proyectan pérdidas, aunque la inflación puede reducir "
            "el poder de compra."
        )
    if resultado.get("nota_moneda"):
        partes.append(str(resultado["nota_moneda"]))
    sesgo = _nota_sesgo(resultado, settings)
    if sesgo:
        partes.append(f"Sesgo de supervivencia. {sesgo}")
    partes.append(AVISO)
    return "\n\n".join(partes)


def _crear_cliente(settings: Settings) -> Any:
    """Cliente del SDK `google-genai` con tiempo de espera y reintentos acotados."""
    from google import genai
    from google.genai import types

    return genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=int(settings.llm_timeout_s * 1000),  # milisegundos
            retry_options=types.HttpRetryOptions(attempts=1 + settings.llm_max_retries),
        ),
    )


def datos_para_llm(resultado: dict[str, Any], settings: Settings) -> dict[str, Any]:
    """Solo los números de la simulación (lista blanca): nunca ids, alias ni datos personales."""
    datos = {k: resultado[k] for k in CAMPOS_PROMPT if resultado.get(k) is not None}
    datos["moneda"] = _moneda(resultado, settings)
    sesgo = _nota_sesgo(resultado, settings)
    if sesgo:
        datos["tipo"] = "accion"
        datos["nota_sesgo"] = sesgo
    return datos


def explicacion_llm(
    resultado: dict[str, Any], settings: Settings, modelo: str | None = None
) -> str:
    """Pide la explicación a Gemini. Lanza excepción si falla o responde vacío."""
    from google.genai import types

    cliente = _crear_cliente(settings)
    respuesta = cliente.models.generate_content(
        model=modelo or settings.gemini_model,
        contents="Explica este resultado de simulación:\n"
        + json.dumps(datos_para_llm(resultado, settings), ensure_ascii=False, indent=2),
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            max_output_tokens=settings.llm_max_tokens,
            # Razonamiento bajo: respuesta rápida sin gastar tokens de salida en pensar.
            # (gemini-3.8-flash no acepta MINIMAL; responde 400 INVALID_ARGUMENT).
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
        ),
    )
    texto = (getattr(respuesta, "text", None) or "").strip()
    if not texto:
        raise ValueError("El LLM devolvió una respuesta vacía.")
    candidatos = getattr(respuesta, "candidates", None) or []
    fin = str(getattr(candidatos[0], "finish_reason", "") if candidatos else "")
    if "MAX_TOKENS" in fin:
        # Texto cortado a la mitad: mejor el respaldo o la plantilla que media explicación.
        raise ValueError("Respuesta truncada por el límite de tokens.")
    if AVISO not in texto:
        texto = f"{texto}\n\n{AVISO}"
    return texto


def explicar(resultado: dict[str, Any], settings: Settings) -> tuple[str, str, str | None]:
    """(texto, fuente, modelo_llm).

    Usa Gemini si hay llave: primero el modelo principal y luego los de respaldo. Si no hay
    llave o todos fallan (límite, red, error o respuesta vacía), devuelve la plantilla.
    """
    if settings.gemini_api_key:
        modelos = [settings.gemini_model, *settings.gemini_modelos_respaldo]
        for modelo in dict.fromkeys(modelos):  # sin duplicados, en orden
            try:
                return explicacion_llm(resultado, settings, modelo), "llm", modelo
            except Exception as exc:  # noqa: BLE001 - límite, red o error: siguiente opción
                log.warning("Falló Gemini (%s): %s", modelo, type(exc).__name__)
        log.warning("Ningún modelo de Gemini respondió; se usa la plantilla.")
    return explicacion_plantilla(resultado, settings), "plantilla", None
