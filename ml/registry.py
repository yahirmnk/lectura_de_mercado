"""Registro de artefactos: `models/<version>/` local (espejo de `s3://<bucket>/models/<version>/`).

Contenido de una versión:
- `p10.joblib`, `p50.joblib`, `p90.joblib`  modelos LightGBM cuantílicos
- `kmeans.joblib`                           K-Means + StandardScaler + etiquetas de perfil
- `baseline.joblib`                         baseline de cuantiles históricos
- `metadata.json`                           fecha, variables, periodos, métricas, parámetros
- `shap_global.csv/.json/.html`, `kmeans_metricas.csv`, `perfiles_riesgo.csv`
"""

import json
import math
from datetime import date, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from core.config import Settings
from etl.load import load_to_s3

EXTENSIONES_MODELO = (".joblib", ".json", ".csv", ".html")


def directorio_version(settings: Settings, version: str | None = None) -> Path:
    """Ruta local `models/<version>/`."""
    return Path(settings.models_dir) / (version or settings.model_version)


def _a_json(valor: Any) -> Any:
    """Convierte tipos de numpy/pandas/fechas a tipos serializables en JSON."""
    if isinstance(valor, dict):
        return {str(k): _a_json(v) for k, v in valor.items()}
    if isinstance(valor, list | tuple):
        return [_a_json(v) for v in valor]
    if isinstance(valor, np.integer):
        return int(valor)
    if isinstance(valor, np.floating | float):
        valor = float(valor)
        return None if math.isnan(valor) or math.isinf(valor) else valor
    if isinstance(valor, np.bool_):
        return bool(valor)
    if isinstance(valor, pd.Timestamp | datetime | date):
        return valor.isoformat()
    if isinstance(valor, pd.DataFrame):
        return _a_json(valor.to_dict(orient="records"))
    if isinstance(valor, pd.Series):
        return _a_json(valor.to_dict())
    if isinstance(valor, np.ndarray):
        return _a_json(valor.tolist())
    return valor


def guardar_artefactos(directorio: Path, objetos: dict[str, Any]) -> list[Path]:
    """Guarda cada objeto como `<nombre>.joblib` dentro de `directorio`."""
    directorio.mkdir(parents=True, exist_ok=True)
    rutas = []
    for nombre, obj in objetos.items():
        ruta = directorio / f"{nombre}.joblib"
        joblib.dump(obj, ruta)
        rutas.append(ruta)
    return rutas


def guardar_metadata(directorio: Path, metadata: dict[str, Any]) -> Path:
    """Escribe `metadata.json` (UTF-8, legible)."""
    directorio.mkdir(parents=True, exist_ok=True)
    ruta = directorio / "metadata.json"
    ruta.write_text(json.dumps(_a_json(metadata), ensure_ascii=False, indent=2), encoding="utf-8")
    return ruta


def cargar_metadata(directorio: Path) -> dict[str, Any]:
    """Lee `metadata.json`."""
    return json.loads((directorio / "metadata.json").read_text(encoding="utf-8"))


def cargar_artefactos(directorio: Path) -> dict[str, Any]:
    """Carga todos los `.joblib` de una versión y su metadata."""
    if not directorio.exists():
        raise FileNotFoundError(f"No existe la versión de modelo: {directorio}")
    artefactos: dict[str, Any] = {r.stem: joblib.load(r) for r in directorio.glob("*.joblib")}
    artefactos["metadata"] = cargar_metadata(directorio)
    return artefactos


def subir_a_s3(directorio: Path, settings: Settings) -> list[str]:
    """Sube la versión a `s3://<bucket>/models/<version>/` (respeta `s3_upload_enabled`)."""
    prefijo = f"models/{directorio.name}"
    return load_to_s3(directorio, prefijo, settings, extensiones=EXTENSIONES_MODELO)
