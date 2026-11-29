"""Carga: escritura local en parquet y subida (opcional) a S3.

Estructura local (espejo de S3):
- `data/raw/<fuente>/<serie>.parquet`        crudos tal como llegan (Banxico en texto)
- `data/processed/series/<serie>.parquet`    series limpias
- `data/processed/features/<ticker>.parquet` variables + targets por instrumento
- `data/processed/features_all.parquet`      todos los instrumentos (formato largo)
- `data/processed/etl_resumen.csv`           resumen de la última corrida

En S3 las claves llevan la fecha de corrida: `raw/<fuente>/<fecha>/<serie>.parquet` y
`processed/<fecha>/...`. La subida está DESACTIVADA salvo `S3_UPLOAD_ENABLED=true`.
"""

import logging
import re
from pathlib import Path

import pandas as pd

from core.config import Settings

logger = logging.getLogger(__name__)


def nombre_archivo(serie: str) -> str:
    """Nombre de archivo seguro para un ticker o id de serie ('^GSPC' -> 'GSPC')."""
    return re.sub(r"[^A-Za-z0-9_\-]", "", serie) or "serie"


def load_parquet(df: pd.DataFrame | pd.Series, ruta: Path) -> Path:
    """Guarda un DataFrame/Series en parquet creando carpetas si hace falta."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tabla = df.to_frame() if isinstance(df, pd.Series) else df
    tabla.to_parquet(ruta, engine="pyarrow")
    return ruta


def load_to_s3(
    directorio: Path,
    prefijo: str,
    settings: Settings,
    extensiones: tuple[str, ...] = (".parquet", ".csv"),
) -> list[str]:
    """Sube los archivos de `directorio` con esas `extensiones` a `s3://<bucket>/<prefijo>/...`.

    No hace nada (ni importa boto3) si `settings.s3_upload_enabled` es False.
    Devuelve la lista de claves subidas.
    """
    if not settings.s3_upload_enabled:
        logger.info("Carga a S3 desactivada (S3_UPLOAD_ENABLED=false); se omite %s", prefijo)
        return []
    if not settings.s3_bucket:
        raise RuntimeError("S3_UPLOAD_ENABLED=true pero falta S3_BUCKET en la configuración.")

    import boto3

    cliente = boto3.client("s3", region_name=settings.aws_region)
    claves: list[str] = []
    for archivo in sorted(directorio.rglob("*")):
        if archivo.is_file() and archivo.suffix in extensiones:
            clave = f"{prefijo.rstrip('/')}/{archivo.relative_to(directorio).as_posix()}"
            cliente.upload_file(str(archivo), settings.s3_bucket, clave)
            claves.append(clave)
    logger.info("Subidos %d archivos a s3://%s/%s", len(claves), settings.s3_bucket, prefijo)
    return claves
