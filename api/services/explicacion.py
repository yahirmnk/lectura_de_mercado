"""Explicación en lenguaje natural de un resultado: Claude (SDK anthropic) o plantilla."""

import json
import logging
from typing import Any

from api.schemas.comun import AVISO
from core.config import Settings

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
    "3. La nota de moneda (en qué moneda está la proyección y qué no incluye).\n"
    "Reglas: son escenarios, no promesas; no recomiendes comprar, vender ni mantener ningún "
    "instrumento; no inventes datos que no estén en la entrada; no uses tablas. Termina "
    f'siempre con el aviso literal: "{AVISO}"'
)

CAMPOS_PROMPT = (
    "instrumento",
    "indice",
    "monto",
    "plazo_anios",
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
)


def _moneda(resultado: dict[str, Any], settings: Settings) -> str:
    """MXN para CETES, USD para el resto."""
    es_cetes = str(resultado.get("instrumento", "")).upper() == settings.cetes_instrument.upper()
    return "MXN" if es_cetes else "USD"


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
    partes.append(AVISO)
    return "\n\n".join(partes)


def _crear_cliente(settings: Settings) -> Any:
    """Cliente del SDK `anthropic` con tiempo de espera y reintentos acotados."""
    import anthropic

    return anthropic.Anthropic(
        api_key=settings.anthropic_api_key,
        timeout=settings.llm_timeout_s,
        max_retries=settings.llm_max_retries,
    )


def explicacion_llm(resultado: dict[str, Any], settings: Settings) -> str:
    """Pide la explicación a Claude. Lanza excepción si falla o responde vacío."""
    datos = {k: resultado[k] for k in CAMPOS_PROMPT if resultado.get(k) is not None}
    datos["moneda"] = _moneda(resultado, settings)
    cliente = _crear_cliente(settings)
    respuesta = cliente.messages.create(
        model=settings.llm_model,
        max_tokens=settings.llm_max_tokens,
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": "Explica este resultado de simulación:\n"
                + json.dumps(datos, ensure_ascii=False, indent=2),
            }
        ],
    )
    texto = "".join(
        getattr(b, "text", "") for b in respuesta.content if getattr(b, "type", "") == "text"
    ).strip()
    if not texto:
        raise ValueError("El LLM devolvió una respuesta vacía.")
    if AVISO not in texto:
        texto = f"{texto}\n\n{AVISO}"
    return texto


def explicar(resultado: dict[str, Any], settings: Settings) -> tuple[str, str, str | None]:
    """(texto, fuente, modelo_llm). Usa Claude si hay llave; si no o si falla, la plantilla."""
    if settings.anthropic_api_key:
        try:
            return explicacion_llm(resultado, settings), "llm", settings.llm_model
        except Exception as exc:  # noqa: BLE001 - cualquier fallo cae a la plantilla
            log.warning("Fallo la llamada al LLM, se usa plantilla: %s", type(exc).__name__)
    return explicacion_plantilla(resultado, settings), "plantilla", None
