"""Cliente de la API FastAPI de ProyectaIA para la interfaz Streamlit.

Toda la información de la app sale de aquí (nunca de archivos locales). Las lecturas (GET)
se guardan en caché con `st.cache_data`; las simulaciones (POST) no se cachean porque cada
una crea un registro nuevo: la página las guarda en `st.session_state` del usuario.
"""

from typing import Any

import requests
import streamlit as st

from app.i18n import idioma, t
from core.config import get_settings

TIMEOUT_GET_S = 8.0
TIMEOUT_POST_S = 30.0

MENSAJE_SIN_CONEXION = (
    "No pudimos conectar con el servicio de ProyectaIA. Verifica que la API esté encendida "
    "e inténtalo de nuevo en unos segundos."
)


HORIZONTE_LARGO = "largo_12m"
HORIZONTES: dict[str, tuple[str, int]] = {
    "largo_12m": ("Largo plazo (12 meses, proyección a varios años)", 12),
    "corto_3m": ("Corto plazo · 3 meses", 3),
    "corto_1m": ("Corto plazo · 1 mes", 1),
}
MOTIVO_CORTO_NO_DISPONIBLE = "Disponible cuando se entrenen los modelos de corto plazo."


def etiqueta_horizonte(clave: str) -> str:
    """Etiqueta del horizonte en el idioma activo."""
    return t(f"horizonte.{clave}") if clave in HORIZONTES else clave


def motivo_corto() -> str:
    """Motivo amable de un horizonte corto no disponible, en el idioma activo."""
    return t("api.motivo_corto")


class ErrorAPI(Exception):
    """Error amable para mostrar al usuario (sin trazas)."""

    def __init__(self, mensaje: str, codigo: int | None = None) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.codigo = codigo


def url_base() -> str:
    """URL de la API (de `core.config`, que lee API_URL)."""
    return get_settings().api_url.rstrip("/")


def _detalle(respuesta: requests.Response) -> str:
    """Mensaje legible del cuerpo de error de FastAPI."""
    try:
        detalle = respuesta.json().get("detail")
    except ValueError:
        return t("api.error_codigo", codigo=respuesta.status_code)
    if isinstance(detalle, list):  # errores de validación 422
        return "; ".join(str(d.get("msg", d)) for d in detalle if isinstance(d, dict)) or str(
            detalle
        )
    return str(detalle or t("api.error_codigo", codigo=respuesta.status_code))


def solicitar(metodo: str, ruta: str, **kwargs: Any) -> dict[str, Any]:
    """Hace la petición HTTP y devuelve el JSON. Lanza `ErrorAPI` con un mensaje amable."""
    timeout = TIMEOUT_POST_S if metodo.upper() == "POST" else TIMEOUT_GET_S
    try:
        r = requests.request(metodo, f"{url_base()}{ruta}", timeout=timeout, **kwargs)
    except requests.Timeout as exc:
        raise ErrorAPI(t("api.timeout")) from exc
    except requests.RequestException as exc:
        raise ErrorAPI(t("api.sin_conexion")) from exc
    if r.status_code >= 400:
        raise ErrorAPI(_detalle(r), r.status_code)
    try:
        return r.json()
    except ValueError as exc:
        raise ErrorAPI(t("api.invalida")) from exc


# --- Lecturas en caché ---


@st.cache_data(ttl=30, show_spinner=False)
def salud() -> dict[str, Any]:
    """GET /salud (estado de API, modelo y BD)."""
    return solicitar("GET", "/salud")


@st.cache_data(ttl=600, show_spinner=False)
def instrumentos() -> list[dict[str, Any]]:
    """GET /instrumentos → lista de instrumentos con perfil de riesgo."""
    return solicitar("GET", "/instrumentos").get("instrumentos", [])


@st.cache_data(ttl=900, show_spinner=False)
def mercado(desde: int = 2000) -> dict[str, Any]:
    """GET /mercado/resumen (indicadores, cotizaciones e historia mensual)."""
    return solicitar("GET", "/mercado/resumen", params={"desde": int(desde)})


@st.cache_data(ttl=3600, show_spinner=False)
def metricas_modelo() -> dict[str, Any]:
    """GET /modelo/metricas."""
    return solicitar("GET", "/modelo/metricas")


CODIGOS_BACKTEST_NO_DISPONIBLE = (404, 503)
MENSAJE_BACKTEST_NO_DISPONIBLE = (
    "El backtest aún no está disponible. Cuando se genere el backtest de la estrategia, "
    "esta página mostrará sus resultados."
)


@st.cache_data(ttl=3600, show_spinner=False)
def _backtest(ticker: str, moneda: str, idioma_texto: str) -> dict[str, Any]:
    """GET /estrategia/backtest (el idioma de la conclusión forma parte de la llave)."""
    return solicitar(
        "GET",
        "/estrategia/backtest",
        params={"ticker": ticker, "moneda": moneda.upper(), "idioma": idioma_texto},
    )


def backtest_estrategia(
    ticker: str = "^GSPC", moneda: str = "MXN", idioma_texto: str | None = None
) -> dict[str, Any]:
    """Curvas, métricas, rejilla y conclusión (en el idioma activo) de la estrategia P10."""
    return _backtest(ticker, moneda, idioma_texto or idioma())


backtest_estrategia.clear = _backtest.clear  # type: ignore[attr-defined]


@st.cache_data(ttl=3600, show_spinner=False)
def obtener_simulacion(simulacion_id: str) -> dict[str, Any]:
    """GET /simulaciones/{id} (una simulación guardada no cambia: se puede cachear)."""
    return solicitar("GET", f"/simulaciones/{simulacion_id.strip()}")


@st.cache_data(ttl=3600, show_spinner=False)
def _explicar(simulacion_id: str, idioma_texto: str) -> dict[str, Any]:
    """POST /explicacion por id e idioma (el idioma forma parte de la llave de la caché)."""
    return solicitar(
        "POST", "/explicacion", json={"simulacion_id": simulacion_id, "idioma": idioma_texto}
    )


def explicar(simulacion_id: str, idioma_texto: str | None = None) -> dict[str, Any]:
    """Explicación de una simulación en el idioma pedido o en el activo ('es' | 'en')."""
    return _explicar(simulacion_id, idioma_texto or idioma())


explicar.clear = _explicar.clear  # type: ignore[attr-defined]


def horizontes_predeterminados() -> list[dict[str, Any]]:
    """Horizontes conocidos cuando la API no los informa: solo el largo plazo disponible."""
    return [
        {
            "clave": clave,
            "etiqueta": etiqueta_horizonte(clave),
            "meses": meses,
            "disponible": clave == HORIZONTE_LARGO,
            "motivo": None if clave == HORIZONTE_LARGO else motivo_corto(),
        }
        for clave, (_, meses) in HORIZONTES.items()
    ]


def horizontes() -> list[dict[str, Any]]:
    """Horizontes con etiquetas en el idioma activo (la disponibilidad viene de la caché)."""
    lista = [dict(h) for h in _horizontes()]
    for h in lista:
        h["etiqueta"] = etiqueta_horizonte(h["clave"])
    return lista


horizontes.clear = lambda: _horizontes.clear()  # type: ignore[attr-defined]


@st.cache_data(ttl=60, show_spinner=False)
def _horizontes() -> list[dict[str, Any]]:
    """GET /simulaciones/horizontes, siempre con los tres horizontes conocidos.

    Si la ruta no existe (404), el servicio no está listo (503) o la API no responde, se
    asume que solo el largo plazo está disponible (nunca lanza `ErrorAPI`). El largo plazo
    se considera disponible siempre: es el modelo original.
    """
    base = {h["clave"]: h for h in horizontes_predeterminados()}
    try:
        respuesta = solicitar("GET", "/simulaciones/horizontes")
    except ErrorAPI:
        return list(base.values())
    lista = respuesta.get("horizontes", []) if isinstance(respuesta, dict) else respuesta
    for h in lista or []:
        clave = h.get("clave") if isinstance(h, dict) else None
        if clave in base and clave != HORIZONTE_LARGO:  # etiquetas propias de la interfaz
            disponible = bool(h.get("disponible"))
            base[clave]["disponible"] = disponible
            base[clave]["motivo"] = None if disponible else (h.get("motivo") or motivo_corto())
    return list(base.values())


# --- Escrituras sin caché ---


def simular(
    monto: float, plazo_anios: float, instrumento: str, horizonte: str = HORIZONTE_LARGO
) -> dict[str, Any]:
    """POST /simulaciones (crea un registro; no se cachea).

    `horizonte` solo se envía si no es el largo plazo (compatible con la API anterior).
    """
    cuerpo: dict[str, Any] = {
        "monto": float(monto),
        "plazo_anios": float(plazo_anios),
        "instrumento": instrumento,
    }
    if horizonte != HORIZONTE_LARGO:
        cuerpo["horizonte"] = horizonte
    return solicitar("POST", "/simulaciones", json=cuerpo)


def simular_en_sesion(
    monto: float, plazo_anios: float, instrumento: str, horizonte: str = HORIZONTE_LARGO
) -> dict[str, Any]:
    """Simula una vez por combinación de parámetros, horizonte y sesión (sin repetir en reruns).

    En corto plazo el plazo es el horizonte, así que no forma parte de la llave. Además guarda
    la simulación en el historial de la sesión para el Asistente IA.
    """
    plazo_llave = round(float(plazo_anios), 2) if horizonte == HORIZONTE_LARGO else None
    llave = (round(float(monto), 2), plazo_llave, instrumento, horizonte)
    memo: dict = st.session_state.setdefault("_simulaciones_memo", {})
    if llave not in memo:
        sim = simular(monto, plazo_anios, instrumento, horizonte)
        sim.setdefault("horizonte", horizonte)
        memo[llave] = sim
        registrar_simulacion(sim)
    return memo[llave]


def registrar_simulacion(sim: dict[str, Any]) -> None:
    """Agrega la simulación al historial de la sesión (más reciente primero)."""
    historial: list = st.session_state.setdefault("historial_simulaciones", [])
    if all(h.get("id") != sim.get("id") for h in historial):
        historial.insert(0, sim)
        del historial[20:]


def limpiar_cache() -> None:
    """Borra las lecturas en caché (botón 'Reintentar')."""
    st.cache_data.clear()
