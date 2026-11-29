"""Lógica de simulaciones: llama al Monte Carlo y persiste simulación + predicción."""

import math
import uuid
from typing import Any

from sqlalchemy.orm import Session

from api.models import Prediccion, Simulacion, Usuario
from api.schemas.comun import AVISO
from api.services.catalogo import info_instrumento
from api.services.horizontes import MENSAJE_CORTO_NO_DISPONIBLE
from core.config import Settings
from ml.montecarlo import (
    HORIZONTE_POR_DEFECTO,
    ContextoMC,
    HorizonteNoDisponibleError,
    InstrumentoNoDisponibleError,
    simular,
    ticker_accion,
)

MENSAJE_ACCION_SOLO_LARGO = (
    "Para acciones individuales por ahora solo está disponible el horizonte de largo plazo "
    "(12 meses)."
)


def mensaje_accion_no_disponible(accion: str) -> str:
    """503 de una acción cuyos modelos no se cargaron al arrancar la API."""
    return (
        f"La acción {accion} no está disponible por ahora: no se cargaron sus modelos "
        "(models/acciones-v1-prod). Puede simular índices, ETFs o CETES mientras tanto."
    )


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
    plazo_anios: float | None,
    instrumento_id: int,
    clave: str,
    contexto: ContextoMC,
    settings: Settings,
    usuario: Usuario | None = None,
    horizonte: str = HORIZONTE_POR_DEFECTO,
) -> Simulacion:
    """Corre el Monte Carlo y guarda la simulación y su predicción.

    En los horizontes cortos `plazo_anios` se ignora: el plazo guardado es meses / 12.
    Lanza `ErrorSimulacion` 503 si el horizonte corto no tiene modelos cargados, si se pide
    una acción con horizonte corto o si los modelos de acciones no se cargaron. El resultado
    guardado siempre trae `tipo`, `moneda`, `nota_sesgo` y `alternativa_anio1` (None salvo
    en acciones).
    """
    if horizonte == HORIZONTE_POR_DEFECTO and plazo_anios is None:
        raise ErrorSimulacion("`plazo_anios` es obligatorio con el horizonte largo_12m.", 422)
    try:
        salida = simular(
            monto,
            plazo_anios or 1.0,  # se ignora en corto
            clave,
            settings=settings,
            contexto=contexto,
            horizonte=horizonte,
        )
    except HorizonteNoDisponibleError as exc:
        es_accion = ticker_accion(clave, settings) is not None
        mensaje = MENSAJE_ACCION_SOLO_LARGO if es_accion else MENSAJE_CORTO_NO_DISPONIBLE
        raise ErrorSimulacion(mensaje, 503) from exc
    except InstrumentoNoDisponibleError as exc:
        raise ErrorSimulacion(mensaje_accion_no_disponible(clave), 503) from exc
    except (ValueError, KeyError) as exc:
        raise ErrorSimulacion(f"No se pudo simular {clave}: {exc}", 422) from exc
    salida = _limpiar(salida)
    plazo = float(salida["plazo_anios"])
    salida.setdefault("horizonte", horizonte)
    salida.setdefault("plazo_meses", 12.0 * plazo)
    for k, v in info_instrumento(clave, settings).items():
        salida.setdefault(k, v)
    salida.setdefault("nota_sesgo", None)
    salida.setdefault("alternativa_anio1", None)
    sim = Simulacion(
        id=uuid.uuid4(),
        usuario_id=usuario.id if usuario else None,
        instrumento_id=instrumento_id,
        monto=round(monto, 2),
        plazo_anios=plazo,
        horizonte=horizonte,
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
        "horizonte": sim.horizonte or r.get("horizonte") or HORIZONTE_POR_DEFECTO,
        "plazo_meses": r.get("plazo_meses", 12.0 * sim.plazo_anios),
        "p10": pred.p10 if pred else r["p10"],
        "p50": pred.p50 if pred else r["p50"],
        "p90": pred.p90 if pred else r["p90"],
        "prob_perdida": pred.prob_perdida if pred else r["prob_perdida"],
        "version_modelo": sim.version_modelo,
        "tipo": r.get("tipo") or (sim.instrumento.tipo if sim.instrumento else None),
        "moneda": r.get("moneda") or (sim.instrumento.moneda if sim.instrumento else None),
        "nota_sesgo": r.get("nota_sesgo"),
        "alternativa_anio1": r.get("alternativa_anio1"),
        "aviso": AVISO,
        "creado_en": sim.creado_en,
    }
