"""Fixtures de la API: SQLite en memoria, contexto de Monte Carlo falso y metadata sintética."""

import json
from collections.abc import Iterator
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import api.main as api_main
from api.models import Base
from api.services.estado import EstadoModelos
from api.services.seed import sembrar
from core.config import Settings, get_settings
from core.db import get_db
from ml.montecarlo import ContextoAcciones, ContextoCorto, ContextoMC

METRICAS_MODELO = {
    "n": 100,
    "rmse_log": 0.135,
    "r2_log": -2.08,
    "pinball_q10": 0.0400,
    "pinball_q50": 0.0561,
    "pinball_q90": 0.0118,
    "pinball_media": 0.0360,
    "cobertura_p10_p90": 0.853,
}
METRICAS_BASELINE = {
    "n": 100,
    "rmse_log": 0.119,
    "r2_log": -1.40,
    "pinball_q10": 0.0409,
    "pinball_q50": 0.0508,
    "pinball_q90": 0.0121,
    "pinball_media": 0.0346,
    "cobertura_p10_p90": 0.899,
}


def metadata_falsa() -> dict[str, dict]:
    """Metadata mínima de la versión evaluada (v1) y la de producción (v2)."""
    test = {
        "modelo": {k: METRICAS_MODELO for k in ("global", "^GSPC", "^IXIC")},
        "baseline": {k: METRICAS_BASELINE for k in ("global", "^GSPC", "^IXIC")},
    }
    kmeans = {
        "k_elegido": 3,
        "justificacion": "k=3 por silueta y DB",
        "variables": ["rendimiento_anual", "volatilidad_anual", "drawdown_maximo", "sharpe"],
        "metricas_por_k": [
            {"k": 2, "inercia": 3441.4, "silueta": 0.513, "davies_bouldin": 0.720},
            {"k": 3, "inercia": 1940.5, "silueta": 0.510, "davies_bouldin": 0.621},
        ],
        "asignacion": [{"instrumento": "SPY", "perfil": "moderado"}],
    }
    v1 = {
        "version": "v1",
        "fecha_entrenamiento": "2026-11-28T18:24:09",
        "target": "target_ret_12m",
        "conjunto_elegido": "B",
        "criterio_eleccion": "menor pinball media",
        "periodos": {"test": {"inicio": "2022-11-25", "fin": "2025-11-25"}},
        "metricas_validacion": {"modelo": METRICAS_MODELO, "baseline": METRICAS_BASELINE},
        "metricas_test": test,
        "comparacion_conjuntos": {
            c: {
                "n_variables": n,
                "validacion_modelo": METRICAS_MODELO,
                "validacion_baseline": METRICAS_BASELINE,
                "test_modelo": test["modelo"],
                "test_baseline": test["baseline"],
            }
            for c, n in (("A", 31), ("B", 29), ("C", 26))
        },
        "shap_top": [{"variable": "fix_ret_12m", "mean_abs_shap": 0.0157, "proporcion": 0.4}],
        "kmeans": kmeans,
    }
    v2 = {
        "version": "v2",
        "tipo": "produccion",
        "fecha_entrenamiento": "2026-11-28T18:59:32",
        "metricas_reportadas": {"fuente": "v1", "metricas_test": test},
        "kmeans": kmeans,
    }
    return {"v1": v1, "v2": v2}


def contexto_falso() -> ContextoMC:
    """Contexto con cuantiles plausibles (log) y tasa de CETES; no lee archivos."""
    q_mod = {"q10": -0.17, "q50": 0.10, "q90": 0.25}
    q_base = {"q10": -0.18, "q50": 0.09, "q90": 0.27}
    return ContextoMC(
        cuantiles_modelo={"^GSPC": q_mod, "^IXIC": {"q10": -0.21, "q50": 0.10, "q90": 0.32}},
        cuantiles_base={"^GSPC": q_base, "^IXIC": {"q10": -0.22, "q50": 0.14, "q90": 0.33}},
        tasa_cetes=6.2,
        inflacion_anual=0.0375,
        fechas_condiciones={"^GSPC": "2026-11-27", "^IXIC": "2026-11-27"},
        version="v2",
    )


def contexto_falso_con_cortos() -> ContextoMC:
    """Contexto falso con los horizontes cortos de 1 y 3 meses cargados."""
    ctx = contexto_falso()
    for clave, meses, dias, escala in (("corto_1m", 1, 21, 0.3), ("corto_3m", 3, 63, 0.5)):
        ctx.cortos[clave] = ContextoCorto(
            horizonte=clave,
            dias=dias,
            meses=meses,
            cuantiles_modelo={
                i: {"q10": -0.12 * escala, "q50": 0.02 * escala, "q90": 0.13 * escala}
                for i in ("^GSPC", "^IXIC")
            },
            cuantiles_base={
                i: {"q10": -0.13 * escala, "q50": 0.025 * escala, "q90": 0.14 * escala}
                for i in ("^GSPC", "^IXIC")
            },
            fechas_condiciones={"^GSPC": "2026-11-27", "^IXIC": "2026-11-27"},
            version="corto-v1-prod",
        )
    return ctx


def escribir_perfiles(directorio: Path) -> None:
    """CSV de perfiles de riesgo sintético en `directorio/perfiles_riesgo.csv`."""
    directorio.mkdir(parents=True, exist_ok=True)
    filas = [
        ("CETES28", 0.066, 0.0025, 0.0, 0.0, "conservador", 0.0),
        ("SPY", 0.094, 0.183, -0.254, 0.243, "moderado", 0.223),
        ("QQQ", 0.123, 0.229, -0.298, 0.373, "moderado", 0.230),
        ("VOO", 0.142, 0.166, -0.208, 0.508, "moderado", 0.006),
        ("^GSPC", 0.075, 0.183, -0.261, 0.122, "moderado", 0.233),
        ("^IXIC", 0.102, 0.221, -0.303, 0.257, "moderado", 0.286),
    ]
    cols = [
        "instrumento",
        "rendimiento_anual",
        "volatilidad_anual",
        "drawdown_maximo",
        "sharpe",
        "perfil",
        "prop_agresivo",
    ]
    df = pd.DataFrame(filas, columns=cols)
    df["n_ventanas"] = 287
    df.to_csv(directorio / "perfiles_riesgo.csv", index=False)


@pytest.fixture
def settings_api(tmp_path: Path) -> Settings:
    """Configuración aislada (sin .env, sin llave de LLM, modelos en tmp)."""
    s = Settings(
        _env_file=None,
        models_dir=str(tmp_path / "models"),
        data_dir=str(tmp_path / "data"),
        gemini_api_key="",
        mc_n_sims=2000,
    )
    escribir_perfiles(Path(s.models_dir) / s.model_version_produccion)
    return s


@pytest.fixture
def sesiones() -> Iterator[sessionmaker[Session]]:
    """Fábrica de sesiones sobre SQLite en memoria compartida (StaticPool)."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


def _montar(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    sesiones: sessionmaker[Session],
    estado: EstadoModelos | None,
) -> None:
    """Redirige lifespan y dependencias a la configuración, BD y estado de prueba."""

    def _get_db() -> Iterator[Session]:
        db = sesiones()
        try:
            yield db
        finally:
            db.close()

    def _sembrar(s: Settings) -> None:
        with sesiones() as db:
            sembrar(db, s)

    monkeypatch.setattr(api_main, "get_settings", lambda: settings)
    monkeypatch.setattr(api_main, "sembrar_al_arrancar", _sembrar)
    if estado is not None:
        monkeypatch.setattr(api_main, "cargar_estado", lambda s: estado)
    api_main.app.dependency_overrides[get_db] = _get_db
    api_main.app.dependency_overrides[get_settings] = lambda: settings


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch, settings_api: Settings, sesiones: sessionmaker[Session]
) -> Iterator[TestClient]:
    """Cliente con modelo (contexto falso) y BD SQLite sembrada."""
    estado = EstadoModelos(contexto=contexto_falso(), metadata=metadata_falsa())
    _montar(monkeypatch, settings_api, sesiones, estado)
    with TestClient(api_main.app) as c:
        yield c
    api_main.app.dependency_overrides.clear()


@pytest.fixture
def client_con_cortos(
    monkeypatch: pytest.MonkeyPatch, settings_api: Settings, sesiones: sessionmaker[Session]
) -> Iterator[TestClient]:
    """Cliente con contexto falso que incluye los horizontes cortos."""
    estado = EstadoModelos(contexto=contexto_falso_con_cortos(), metadata=metadata_falsa())
    _montar(monkeypatch, settings_api, sesiones, estado)
    with TestClient(api_main.app) as c:
        yield c
    api_main.app.dependency_overrides.clear()


@pytest.fixture
def client_sin_modelo(
    monkeypatch: pytest.MonkeyPatch, settings_api: Settings, sesiones: sessionmaker[Session]
) -> Iterator[TestClient]:
    """Cliente con el `cargar_estado` real apuntando a un models/ sin artefactos."""
    _montar(monkeypatch, settings_api, sesiones, None)
    with TestClient(api_main.app) as c:
        yield c
    api_main.app.dependency_overrides.clear()


ACCIONES = ("MSFT", "NVDA", "WALMEX.MX")


def contexto_falso_con_acciones() -> ContextoMC:
    """Contexto falso con las tres acciones cargadas (cuantiles log plausibles)."""
    ctx = contexto_falso()
    ctx.acciones = ContextoAcciones(
        cuantiles_anio1={
            "MSFT": {"q10": -0.25, "q50": 0.16, "q90": 0.49},
            "NVDA": {"q10": -0.45, "q50": 0.34, "q90": 1.07},
            "WALMEX.MX": {"q10": -0.22, "q50": 0.13, "q90": 0.41},
        },
        cuantiles_base={
            "MSFT": {"q10": -0.12, "q50": 0.20, "q90": 0.59},
            "NVDA": {"q10": -0.45, "q50": 0.34, "q90": 1.07},
            "WALMEX.MX": {"q10": -0.12, "q50": 0.10, "q90": 0.37},
        },
        alternativas={"MSFT": "modelo", "NVDA": "baseline", "WALMEX.MX": "modelo"},
        fechas_condiciones=dict.fromkeys(ACCIONES, "2026-11-27"),
        monedas={"MSFT": "USD", "NVDA": "USD", "WALMEX.MX": "MXN"},
        version="acciones-v1-prod",
    )
    return ctx


def _m(pinball: float) -> dict[str, float]:
    """Bloque de métricas mínimo con la pinball media dada."""
    return {"n": 100, "rmse_log": 0.2, "r2_log": -0.1, "pinball_media": pinball}


KMEANS_ACCIONES = {
    "k_elegido": 3,
    "k_optimo_metricas": 6,
    "justificacion_optimo": "k=6: mejor rango combinado de Silueta y Davies-Bouldin.",
    "ajuste_sin_acciones": True,
    "justificacion": "k=3 fijado por interpretabilidad (ADR-009).",
    "variables": ["rendimiento_anual", "volatilidad_anual", "drawdown_maximo", "sharpe"],
    "n_observaciones": 2430,
    "metricas_por_k": [
        {"k": 2, "inercia": 6543.6, "silueta": 0.431, "davies_bouldin": 1.056},
        {"k": 3, "inercia": 4126.4, "silueta": 0.488, "davies_bouldin": 0.791},
        {"k": 6, "inercia": 1943.2, "silueta": 0.455, "davies_bouldin": 0.699},
    ],
    "asignacion": [
        {"instrumento": "NVDA", "perfil": "moderado"},
        {"instrumento": "SPY", "perfil": "moderado"},
    ],
    "comparacion_version_previa": {
        "version_previa": "v2",
        "k_previo": 3,
        "perfiles": [
            {"instrumento": "CETES28", "cambia": False},
            {"instrumento": "SPY", "cambia": False},
        ],
    },
}


def metadata_acciones_falsa() -> dict[str, dict]:
    """Metadata mínima de acciones-v1 (evaluada) y acciones-v1-prod (producción)."""
    test = {
        "MSFT": {"alternativa_elegida": "modelo", "baseline": _m(0.0527), "modelo": _m(0.0494)},
        "NVDA": {"alternativa_elegida": "baseline", "baseline": _m(0.1299)},
        "WALMEX.MX": {
            "alternativa_elegida": "modelo",
            "baseline": _m(0.0542),
            "modelo": _m(0.0627),
        },
    }
    validacion = {
        a: {"baseline": _m(0.05), "modelo": _m(0.048), "referencia_indices": _m(0.054)}
        for a in ("global", *ACCIONES)
    }
    v1 = {
        "version": "acciones-v1",
        "tipo": "evaluado",
        "fecha_entrenamiento": "2026-11-29T01:08:35",
        "horizonte": "largo_12m",
        "target": "target_ret_12m",
        "acciones": list(ACCIONES),
        "monedas": {"MSFT": "USD", "NVDA": "USD", "WALMEX.MX": "MXN"},
        "nota_sesgo": "Sesgo de supervivencia: se eligieron sabiendo que son exitosas.",
        "criterio_eleccion": "menor pinball media en validación",
        "alternativa_por_accion": {"MSFT": "modelo", "NVDA": "baseline", "WALMEX.MX": "modelo"},
        "periodos": {"test": {"inicio": "2022-11-25", "fin": "2025-11-25"}},
        "metricas_validacion": validacion,
        "metricas_test": test,
    }
    prod = {
        "version": "acciones-v1-prod",
        "tipo": "produccion",
        "fecha_entrenamiento": "2026-11-29T01:08:59",
        "metricas_reportadas": {"fuente": "acciones-v1", "metricas_test": test},
        "kmeans": KMEANS_ACCIONES,
    }
    return {"acciones-v1": v1, "acciones-v1-prod": prod}


def escribir_artefactos_acciones(settings: Settings) -> None:
    """perfiles_riesgo.csv (k = 6) y metadata.json de acciones en el models/ temporal."""
    for version, meta in metadata_acciones_falsa().items():
        carpeta = Path(settings.models_dir) / version
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    perfiles = {
        "CETES28": "conservador",
        "^GSPC": "moderado-conservador",
        "^IXIC": "moderado-conservador",
        "SPY": "moderado-conservador",
        "QQQ": "moderado-conservador",
        "VOO": "moderado-conservador",
        "MSFT": "moderado-conservador",
        "NVDA": "agresivo",
        "WALMEX.MX": "moderado-conservador",
    }
    df = pd.DataFrame(
        {
            "instrumento": list(perfiles),
            "rendimiento_anual": 0.1,
            "volatilidad_anual": 0.2,
            "drawdown_maximo": -0.25,
            "sharpe": 0.3,
            "perfil": list(perfiles.values()),
            "n_ventanas": 287,
            "prop_agresivo": [0.39 if k == "NVDA" else 0.0 for k in perfiles],
            "prop_muy agresivo": [0.24 if k == "NVDA" else 0.0 for k in perfiles],
        }
    )
    df.to_csv(
        Path(settings.models_dir)
        / settings.model_version_acciones_produccion
        / "perfiles_riesgo.csv",
        index=False,
    )


@pytest.fixture
def client_con_acciones(
    monkeypatch: pytest.MonkeyPatch, settings_api: Settings, sesiones: sessionmaker[Session]
) -> Iterator[TestClient]:
    """Cliente con acciones cargadas, K-Means de acciones (k = 6) y su metadata."""
    escribir_artefactos_acciones(settings_api)
    estado = EstadoModelos(
        contexto=contexto_falso_con_acciones(),
        metadata={**metadata_falsa(), **metadata_acciones_falsa()},
    )
    _montar(monkeypatch, settings_api, sesiones, estado)
    with TestClient(api_main.app) as c:
        yield c
    api_main.app.dependency_overrides.clear()
