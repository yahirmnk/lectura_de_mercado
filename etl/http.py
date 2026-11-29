"""Utilidades de red: sesión HTTP con reintentos y reintento genérico de funciones."""

import logging
import time
from collections.abc import Callable

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


def crear_sesion(reintentos: int = 3, backoff: float = 2.0) -> requests.Session:
    """Crea una sesión `requests` con reintentos exponenciales ante 429/5xx."""
    retry = Retry(
        total=reintentos,
        backoff_factor=backoff,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        raise_on_status=False,
    )
    sesion = requests.Session()
    adaptador = HTTPAdapter(max_retries=retry)
    sesion.mount("https://", adaptador)
    sesion.mount("http://", adaptador)
    sesion.headers.update({"Accept": "application/json", "User-Agent": "etl-client/0.1"})
    return sesion


def con_reintentos[T](
    funcion: Callable[[], T],
    intentos: int = 3,
    espera: float = 2.0,
    descripcion: str = "",
) -> T:
    """Ejecuta `funcion` reintentando con espera exponencial; relanza el último error."""
    ultimo_error: Exception | None = None
    for intento in range(1, intentos + 1):
        try:
            return funcion()
        except Exception as error:  # noqa: BLE001 - se relanza al final
            ultimo_error = error
            logger.warning("Fallo %s (intento %d/%d): %s", descripcion, intento, intentos, error)
            if intento < intentos:
                time.sleep(espera * 2 ** (intento - 1))
    assert ultimo_error is not None
    raise ultimo_error
