"""Cliente de la API FastAPI de ProyectaIA para la interfaz Streamlit.

Toda la información de la app sale de aquí (nunca de archivos locales). Las lecturas (GET)
se guardan en caché con `st.cache_data`; las simulaciones (POST) no se cachean porque cada
una crea un registro nuevo: la página las guarda en `st.session_state` del usuario.
"""

from typing import Any

import requests
import streamlit as st

from core.config import get_settings

TIMEOUT_GET_S = 8.0
TIMEOUT_POST_S = 30.0

MENSAJE_SIN_CONEXION = (
    "No pudimos conectar con el servicio de ProyectaIA. Verifica que la API esté encendida "
    "e inténtalo de nuevo en unos segundos."
)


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
        return f"La API respondió con un error ({respuesta.status_code})."
    if isinstance(detalle, list):  # errores de validación 422
        return "; ".join(str(d.get("msg", d)) for d in detalle if isinstance(d, dict)) or str(
            detalle
        )
    return str(detalle or f"La API respondió con un error ({respuesta.status_code}).")


def solicitar(metodo: str, ruta: str, **kwargs: Any) -> dict[str, Any]:
    """Hace la petición HTTP y devuelve el JSON. Lanza `ErrorAPI` con un mensaje amable."""
    timeout = TIMEOUT_POST_S if metodo.upper() == "POST" else TIMEOUT_GET_S
    try:
        r = requests.request(metodo, f"{url_base()}{ruta}", timeout=timeout, **kwargs)
    except requests.Timeout as exc:
        raise ErrorAPI("La API tardó demasiado en responder. Inténtalo de nuevo.") from exc
    except requests.RequestException as exc:
        raise ErrorAPI(MENSAJE_SIN_CONEXION) from exc
    if r.status_code >= 400:
        raise ErrorAPI(_detalle(r), r.status_code)
    try:
        return r.json()
    except ValueError as exc:
        raise ErrorAPI("La API devolvió una respuesta no válida.") from exc


# --- Lecturas en caché ---


@st.cache_data(ttl=30, show_spinner=False)
def salud() -> dict[str, Any]:
    """GET /salud (estado de API, modelo y BD)."""
    return solicitar("GET", "/salud")


@st.cache_data(ttl=600, show_spinner="Cargando catálogo…")
def instrumentos() -> list[dict[str, Any]]:
    """GET /instrumentos → lista de instrumentos con perfil de riesgo."""
    return solicitar("GET", "/instrumentos").get("instrumentos", [])


@st.cache_data(ttl=900, show_spinner="Cargando datos de mercado…")
def mercado(desde: int = 2000) -> dict[str, Any]:
    """GET /mercado/resumen (indicadores, cotizaciones e historia mensual)."""
    return solicitar("GET", "/mercado/resumen", params={"desde": int(desde)})


@st.cache_data(ttl=3600, show_spinner="Cargando métricas del modelo…")
def metricas_modelo() -> dict[str, Any]:
    """GET /modelo/metricas."""
    return solicitar("GET", "/modelo/metricas")


@st.cache_data(ttl=3600, show_spinner=False)
def obtener_simulacion(simulacion_id: str) -> dict[str, Any]:
    """GET /simulaciones/{id} (una simulación guardada no cambia: se puede cachear)."""
    return solicitar("GET", f"/simulaciones/{simulacion_id.strip()}")


@st.cache_data(ttl=3600, show_spinner=False)
def explicar(simulacion_id: str) -> dict[str, Any]:
    """POST /explicacion por id; el texto de una simulación dada es estable."""
    return solicitar("POST", "/explicacion", json={"simulacion_id": simulacion_id})


# --- Escrituras sin caché ---


def simular(monto: float, plazo_anios: float, instrumento: str) -> dict[str, Any]:
    """POST /simulaciones (crea un registro; no se cachea)."""
    cuerpo = {"monto": float(monto), "plazo_anios": float(plazo_anios), "instrumento": instrumento}
    return solicitar("POST", "/simulaciones", json=cuerpo)


def simular_en_sesion(monto: float, plazo_anios: float, instrumento: str) -> dict[str, Any]:
    """Simula una vez por combinación de parámetros y sesión (evita repetir en cada rerun).

    Además guarda la simulación en el historial de la sesión para el Asistente IA.
    """
    llave = (round(float(monto), 2), round(float(plazo_anios), 2), instrumento)
    memo: dict = st.session_state.setdefault("_simulaciones_memo", {})
    if llave not in memo:
        memo[llave] = simular(monto, plazo_anios, instrumento)
        registrar_simulacion(memo[llave])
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
