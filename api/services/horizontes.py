"""Catálogo de horizontes de proyección y su disponibilidad según el contexto cargado."""

from typing import Any

from ml.montecarlo import HORIZONTE_POR_DEFECTO, HORIZONTES, ContextoMC, horizontes_disponibles

ETIQUETAS: dict[str, str] = {
    "largo_12m": "Largo plazo · 12 meses",
    "corto_3m": "Corto plazo · 3 meses",
    "corto_1m": "Corto plazo · 1 mes",
}

MENSAJE_CORTO_NO_DISPONIBLE = (
    "El horizonte de corto plazo aún no está disponible: los modelos no se han entrenado."
)
MOTIVO_SIN_MODELO = "El modelo no está cargado (faltan artefactos en models/ o datos procesados)."
NOTA_HORIZONTES = (
    "En los horizontes cortos el plazo es el horizonte (1 o 3 meses) y `plazo_anios` se "
    "ignora. CETES28 se puede simular en cualquier horizonte aunque no haya modelos de corto "
    "plazo, porque solo usa la tasa vigente."
)


def disponibles(contexto: ContextoMC | None) -> list[str]:
    """Claves de horizonte simulables ahora (vacía si no hay modelo cargado)."""
    return horizontes_disponibles(contexto) if contexto is not None else []


def listar_horizontes(contexto: ContextoMC | None) -> dict[str, Any]:
    """Diccionario compatible con `HorizontesOut` (clave, etiqueta, meses, disponible, motivo)."""
    activos = set(disponibles(contexto))
    filas = []
    for clave, meses in HORIZONTES.items():
        motivo = None
        if clave not in activos:
            if contexto is None:
                motivo = MOTIVO_SIN_MODELO
            else:
                detalle = f" Detalle: {contexto.error_corto}" if contexto.error_corto else ""
                motivo = MENSAJE_CORTO_NO_DISPONIBLE + detalle
        filas.append(
            {
                "clave": clave,
                "etiqueta": ETIQUETAS.get(clave, clave),
                "meses": meses,
                "disponible": clave in activos,
                "motivo": motivo,
            }
        )
    return {"por_defecto": HORIZONTE_POR_DEFECTO, "horizontes": filas, "nota": NOTA_HORIZONTES}
