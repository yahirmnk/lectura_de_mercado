"""Utilidades comunes de las páginas: encabezado con estado de la API y carga segura."""

from collections.abc import Callable
from typing import Any

import streamlit as st

from app.components import api
from app.components.theme import encabezado, error_api, nota, titulo_lateral
from app.i18n import t

UI_MODOS = ("pro", "basic")
UI_PREDETERMINADO = "pro"


def es_basico() -> bool:
    """True si la interfaz está en «Modo básico» (`st.session_state["uiMode"] == "basic"`)."""
    return st.session_state.get("uiMode", UI_PREDETERMINADO) == "basic"


def ayuda_basica(texto: str, titulo: str | None = None) -> None:
    """Recuadro de ayuda paso a paso que solo aparece en el Modo básico."""
    if es_basico():
        nota(texto, "info", titulo or t("basico.ayuda_t"))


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
    """Muestra el error amable, un botón para reintentar y detiene la página."""
    error_api(mensaje)
    if st.button(t("comun.reintentar"), key="reintentar_api", icon=":material/refresh:"):
        api.limpiar_cache()
        st.rerun()
    st.stop()


def cargar[T](funcion: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """Ejecuta una llamada a la API; si falla, explica el problema y detiene la página."""
    try:
        with st.spinner(t("comun.cargando")):
            return funcion(*args, **kwargs)
    except api.ErrorAPI as exc:
        detener_con_error(exc.mensaje)
        raise  # inalcanzable: st.stop() interrumpe la ejecución
