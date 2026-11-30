"""Utilidades comunes de las páginas: encabezado con estado de la API y carga segura."""

from collections.abc import Callable
from typing import Any

import streamlit as st

from app.components import api
from app.components.theme import aviso, encabezado, error_api, titulo_lateral
from app.i18n import t


def estado_api() -> dict[str, Any] | None:
    """Respuesta de /salud o None si la API no responde."""
    try:
        return api.salud()
    except api.ErrorAPI:
        return None


def iniciar(subtitulo: str) -> dict[str, Any] | None:
    """Encabezado de la página con el indicador EN LÍNEA / SIN CONEXIÓN."""
    salud = estado_api()
    encabezado(subtitulo, en_linea=salud is not None)
    return salud


def filtros_laterales(pagina: str) -> None:
    """Título «Filtros · <página>» en la barra lateral (llamar dentro de `st.sidebar`)."""
    titulo_lateral(t("lateral.filtros", pagina=pagina))


def detener_con_error(mensaje: str) -> None:
    """Muestra el error amable, un botón para reintentar, el aviso legal y detiene la página."""
    error_api(mensaje)
    if st.button(t("comun.reintentar"), key="reintentar_api", icon=":material/refresh:"):
        api.limpiar_cache()
        st.rerun()
    aviso()
    st.stop()


def cargar[T](funcion: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """Ejecuta una llamada a la API; si falla, explica el problema y detiene la página."""
    try:
        with st.spinner(t("comun.cargando")):
            return funcion(*args, **kwargs)
    except api.ErrorAPI as exc:
        detener_con_error(exc.mensaje)
        raise  # inalcanzable: st.stop() interrumpe la ejecución
