"""Explicación en lenguaje natural de un resultado: Gemini (SDK google-genai) o plantilla."""

import json
import logging
from typing import Any

from api.schemas.comun import AVISO, AVISOS
from core.config import Settings
from ml.montecarlo import (
    NOTA_MONEDA_ACCION_MXN,
    NOTA_MONEDA_ACCION_USD,
    NOTA_MONEDA_CETES,
    NOTA_MONEDA_MERCADO,
    NOTA_SESGO_ACCION,
    ticker_accion,
)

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

SYSTEM_PROMPT_EN = (
    "You are a financial educator who explains, in plain and simple English, the results of "
    "an educational investment simulator called ProyectaIA. You will receive the numbers of a "
    "Monte Carlo simulation (some fields may be written in Spanish: translate their meaning, "
    "never copy Spanish text). Explain in 2 to 4 short paragraphs:\n"
    "1. What the P10 (pessimistic: 1 in 10 outcomes ends below it), P50 (central scenario or "
    "median) and P90 (optimistic: only 1 in 10 outcomes beats it) scenarios mean, using the "
    "concrete amounts.\n"
    "2. The probability of ending with less money than invested and the annual return of the "
    "central scenario.\n"
    "3. The currency note (which currency the projection uses and what it excludes). Always "
    "use the currency in the `moneda` field.\n"
    "4. If `tipo` is `accion` (single stock), clearly mention the survivorship bias described "
    "in `nota_sesgo` and that a single company concentrates risk; suggest comparing it with an "
    "index or with CETES, without recommending buying or selling it.\n"
    "Rules: these are scenarios, not promises; do not recommend buying, selling or holding "
    "any instrument; do not invent data; do not use tables. Always end with the literal "
    f'disclaimer: "{AVISOS["en"]}"'
)

PROMPTS = {"es": SYSTEM_PROMPT, "en": SYSTEM_PROMPT_EN}

# Notas fijas de ml.montecarlo traducidas para la plantilla en inglés.
NOTAS_EN = {
    NOTA_MONEDA_MERCADO: (
        "The projection uses the index price changes in US dollars (USD): it excludes "
        "dividends and the peso-dollar exchange-rate effect, and the amount is treated as if "
        "it were invested directly in dollars."
    ),
    NOTA_MONEDA_CETES: (
        "The projection is in Mexican pesos (MXN) and nominal: it assumes the money is "
        "reinvested every 28 days at today's CETES rate, before inflation and taxes."
    ),
    NOTA_MONEDA_ACCION_USD: (
        "The projection uses the stock's adjusted price in US dollars (USD). Adjusting for "
        "dividends and splits makes the history behave as if dividends were reinvested in the "
        "same stock (not received in cash). It excludes taxes, fees and the peso-dollar "
        "exchange-rate effect: the amount is treated as if invested directly in dollars."
    ),
    NOTA_MONEDA_ACCION_MXN: (
        "The projection is in Mexican pesos (MXN), using the stock's adjusted price on the "
        "Mexican Stock Exchange. Adjusting for dividends and splits makes the history behave "
        "as if dividends were reinvested in the same stock (not received in cash). It is "
        "nominal: before inflation, taxes and fees."
    ),
    NOTA_SESGO_ACCION: (
        "Single stock: this company was chosen knowing it is successful today, so its history "
        "may overstate the expected return and hide risks (survivorship bias: companies that "
        "failed do not appear). Investing in a single company also concentrates risk: it can "
        "fall much more than an index and take years to recover, or never do. Compare it with "
        "an index or with CETES."
    ),
}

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


def _traducir_nota(texto: str, idioma: str) -> str:
    """Nota fija en el idioma pedido (las notas vienen en español desde ml.montecarlo)."""
    return NOTAS_EN.get(texto, texto) if idioma == "en" else texto


def _plazo_texto(resultado: dict[str, Any], idioma: str) -> str:
    """'3 años' / '1 mes' o '3 years' / '1 month'."""
    plazo = float(resultado["plazo_anios"])
    if str(resultado.get("horizonte", "largo_12m")).startswith("corto"):
        meses = round(float(resultado.get("plazo_meses") or plazo * 12))
        if idioma == "en":
            return f"{meses} month" + ("" if meses == 1 else "s")
        return f"{meses} mes" + ("" if meses == 1 else "es")
    if idioma == "en":
        return f"{plazo:g} year" + ("" if plazo == 1 else "s")
    return f"{plazo:g} año" + ("" if plazo == 1 else "s")


def explicacion_plantilla(resultado: dict[str, Any], settings: Settings, idioma: str = "es") -> str:
    """Texto determinista construido con los números del resultado (sin red)."""
    m = _moneda(resultado, settings)
    monto = float(resultado["monto"])
    p10, p50, p90 = (float(resultado[k]) for k in ("p10", "p50", "p90"))
    perdida = float(resultado["prob_perdida"])
    anual = resultado.get("rendimiento_anualizado_p50")
    plazo_txt = _plazo_texto(resultado, idioma)
    inst = resultado["instrumento"]
    if idioma == "en":
        partes = [
            f"If you invest {_dinero(monto, m)} in {inst} for {plazo_txt}, the simulator does "
            "not give an exact figure but a range of possible scenarios.",
            f"In the central scenario (P50) you would end with about {_dinero(p50, m)}"
            + (f", equivalent to {float(anual):.1%} per year" if anual is not None else "")
            + f". In a pessimistic scenario (P10) the value would be {_dinero(p10, m)} or "
            f"less (1 in 10 outcomes), and in an optimistic one (P90) {_dinero(p90, m)} or "
            "more (also 1 in 10 outcomes).",
        ]
        if perdida > 0:
            partes.append(
                f"The probability of ending with less money than you invested is {perdida:.0%}."
            )
        else:
            partes.append(
                "In nominal terms no losses are projected, although inflation can reduce "
                "purchasing power."
            )
    else:
        partes = [
            f"Si inviertes {_dinero(monto, m)} en {inst} durante {plazo_txt}, el simulador "
            "no da una cifra exacta sino un rango de escenarios posibles.",
            f"En el escenario central (P50) terminarías con cerca de {_dinero(p50, m)}"
            + (f", equivalente a {float(anual):.1%} anual" if anual is not None else "")
            + f". En un escenario pesimista (P10) el valor sería de {_dinero(p10, m)} o menos "
            f"(1 de cada 10 casos), y en uno optimista (P90) de {_dinero(p90, m)} o más "
            "(también 1 de cada 10 casos).",
        ]
        if perdida > 0:
            partes.append(
                f"La probabilidad de terminar con menos dinero del que invertiste es de "
                f"{perdida:.0%}."
            )
        else:
            partes.append(
                "En términos nominales no se proyectan pérdidas, aunque la inflación puede "
                "reducir el poder de compra."
            )
    if resultado.get("nota_moneda"):
        partes.append(_traducir_nota(str(resultado["nota_moneda"]), idioma))
    sesgo = _nota_sesgo(resultado, settings)
    if sesgo:
        titulo = "Survivorship bias." if idioma == "en" else "Sesgo de supervivencia."
        partes.append(f"{titulo} {_traducir_nota(sesgo, idioma)}")
    partes.append(AVISOS.get(idioma, AVISO))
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
    resultado: dict[str, Any],
    settings: Settings,
    modelo: str | None = None,
    idioma: str = "es",
) -> str:
    """Pide la explicación a Gemini. Lanza excepción si falla o responde vacío."""
    from google.genai import types

    cliente = _crear_cliente(settings)
    respuesta = cliente.models.generate_content(
        model=modelo or settings.gemini_model,
        contents=(
            "Explain this simulation result:\n"
            if idioma == "en"
            else "Explica este resultado de simulación:\n"
        )
        + json.dumps(datos_para_llm(resultado, settings), ensure_ascii=False, indent=2),
        config=types.GenerateContentConfig(
            system_instruction=PROMPTS.get(idioma, SYSTEM_PROMPT),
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
    aviso = AVISOS.get(idioma, AVISO)
    if aviso not in texto:
        texto = f"{texto}\n\n{aviso}"
    return texto


def explicar(
    resultado: dict[str, Any], settings: Settings, idioma: str = "es"
) -> tuple[str, str, str | None]:
    """(texto, fuente, modelo_llm).

    Usa Gemini si hay llave: primero el modelo principal y luego los de respaldo. Si no hay
    llave o todos fallan (límite, red, error o respuesta vacía), devuelve la plantilla.
    """
    if settings.gemini_api_key:
        modelos = [settings.gemini_model, *settings.gemini_modelos_respaldo]
        for modelo in dict.fromkeys(modelos):  # sin duplicados, en orden
            try:
                return explicacion_llm(resultado, settings, modelo, idioma), "llm", modelo
            except Exception as exc:  # noqa: BLE001 - límite, red o error: siguiente opción
                log.warning(
                    "Falló Gemini (%s): %s %s", modelo, type(exc).__name__, getattr(exc, "code", "")
                )
        log.warning("Ningún modelo de Gemini respondió; se usa la plantilla.")
    return explicacion_plantilla(resultado, settings, idioma), "plantilla", None
