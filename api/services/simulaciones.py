"""Lógica de simulaciones: llama al Monte Carlo y persiste simulación + predicción."""

import math
import uuid
from typing import Any

from sqlalchemy.orm import Session

from api.models import Prediccion, Simulacion, Usuario
from api.schemas.comun import AVISO
from core.config import Settings
from ml.montecarlo import ContextoMC, simular


class ErrorSimulacion(Exception):
    """Error de negocio con código HTTP sugerido."""

    def __init__(self, mensaje: str, codigo: int = 422) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.codigo = codigo


def _limpiar(valor: Any) -> Any:
    """Reemplaza NaN/inf por None para guardar JSON válido."""
    if isinstance(valor, dict):
        return {str(k): _limpiar(v) for k, v in valor.items()}
    if isinstance(valor, list | tuple):
        return [_limpiar(v) for v in valor]
    if isinstance(valor, float) and (math.isnan(valor) or math.isinf(valor)):
        return None
    return valor


def resolver_usuario(
    db: Session, usuario_id: uuid.UUID | None, alias: str | None
) -> Usuario | None:
    """Usuario anónimo existente (por id) o nuevo (si solo se da alias)."""
    if usuario_id is not None:
        usuario = db.get(Usuario, usuario_id)
        if usuario is None:
            raise ErrorSimulacion(f"No existe el usuario anónimo {usuario_id}.", 404)
        return usuario
    if alias:
        usuario = Usuario(alias=alias)
        db.add(usuario)
        db.flush()
        return usuario
    return None


def crear_simulacion(
    db: Session,
    *,
    monto: float,
    plazo_anios: float,
    instrumento_id: int,
    clave: str,
    contexto: ContextoMC,
    settings: Settings,
    usuario: Usuario | None = None,
) -> Simulacion:
    """Corre el Monte Carlo y guarda la simulación y su predicción."""
    try:
        salida = simular(monto, plazo_anios, clave, settings=settings, contexto=contexto)
    except (ValueError, KeyError) as exc:
        raise ErrorSimulacion(f"No se pudo simular {clave}: {exc}", 422) from exc
    salida = _limpiar(salida)
    sim = Simulacion(
        id=uuid.uuid4(),
        usuario_id=usuario.id if usuario else None,
        instrumento_id=instrumento_id,
        monto=round(monto, 2),
        plazo_anios=float(plazo_anios),
        version_modelo=salida.get("version_modelo"),
        resultado=salida,
    )
    sim.prediccion = Prediccion(
        p10=salida["p10"],
        p50=salida["p50"],
        p90=salida["p90"],
        prob_perdida=salida["prob_perdida"],
        rendimiento_anualizado_p50=salida["rendimiento_anualizado_p50"],
        nota_moneda=salida.get("nota_moneda"),
    )
    db.add(sim)
    db.commit()
    db.refresh(sim)
    return sim


def a_respuesta(sim: Simulacion) -> dict[str, Any]:
    """Diccionario compatible con `SimulacionOut` a partir de la fila guardada."""
    r = dict(sim.resultado or {})
    pred = sim.prediccion
    return {
        **r,
        "id": sim.id,
        "usuario_id": sim.usuario_id,
        "instrumento": r.get("instrumento") or sim.instrumento.clave,
        "monto": float(sim.monto),
        "plazo_anios": sim.plazo_anios,
        "p10": pred.p10 if pred else r["p10"],
        "p50": pred.p50 if pred else r["p50"],
        "p90": pred.p90 if pred else r["p90"],
        "prob_perdida": pred.prob_perdida if pred else r["prob_perdida"],
        "version_modelo": sim.version_modelo,
        "aviso": AVISO,
        "creado_en": sim.creado_en,
    }
