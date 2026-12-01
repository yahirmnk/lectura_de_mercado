"""Sincroniza el Data Warehouse local con AWS S3 (subida y descarga).

Estructura en S3 (espejo de las carpetas locales):
- ``raw/...``        <- ``data/raw/``        crudos del ETL
- ``processed/...``  <- ``data/processed/``  series limpias y variables
- ``models/...``     <- ``models/``          artefactos .joblib, metadata y métricas

Uso:
    python -m scripts.s3_sync subir            # desde la laptop (credenciales del Lab)
    python -m scripts.s3_sync bajar            # en EC2 (perfil LabInstanceProfile)
    python -m scripts.s3_sync bajar --si-falta # solo si las carpetas locales están vacías

Las credenciales salen de la cadena por defecto de boto3: ``~/.aws/credentials`` en la
laptop y el perfil de instancia en EC2. Nunca se escriben llaves en el código ni en `.env`.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from core.config import Settings, get_settings

log = logging.getLogger("s3_sync")

# (carpeta local relativa a la raíz del proyecto, prefijo en S3)
MAPEO_SUBIDA: tuple[tuple[str, str], ...] = (
    ("data/raw", "raw"),
    ("data/processed", "processed"),
    ("models", "models"),
)
# En EC2 la API solo necesita los procesados y los modelos.
MAPEO_BAJADA: tuple[tuple[str, str], ...] = (
    ("data/processed", "processed"),
    ("models", "models"),
)


def crear_cliente(settings: Settings) -> Any:
    """Cliente de S3 con la cadena de credenciales por defecto de boto3."""
    import boto3

    return boto3.client("s3", region_name=settings.aws_region)


def carpeta_vacia(ruta: Path) -> bool:
    """True si la carpeta no existe o no contiene ningún archivo (en cualquier nivel)."""
    return not ruta.exists() or not any(p.is_file() for p in ruta.rglob("*"))


def archivos_locales(directorio: Path) -> list[Path]:
    """Archivos de `directorio` (recursivo), ignorando cachés y temporales."""
    if not directorio.exists():
        return []
    return sorted(
        p
        for p in directorio.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and not p.name.startswith(".")
    )


def clave_s3(prefijo: str, archivo: Path, base: Path) -> str:
    """Clave S3 `prefijo/ruta/relativa` con separadores POSIX (también en Windows)."""
    return f"{prefijo.rstrip('/')}/{archivo.relative_to(base).as_posix()}"


def asegurar_bucket(cliente: Any, bucket: str, region: str) -> bool:
    """Crea el bucket privado si no existe. Devuelve True si lo creó."""
    from botocore.exceptions import ClientError

    try:
        cliente.head_bucket(Bucket=bucket)
        return False
    except ClientError as exc:
        codigo = str(exc.response.get("Error", {}).get("Code", ""))
        if codigo not in {"404", "NoSuchBucket", "NotFound"}:
            raise
    if region == "us-east-1":
        cliente.create_bucket(Bucket=bucket)
    else:
        cliente.create_bucket(
            Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": region}
        )
    cliente.put_public_access_block(
        Bucket=bucket,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )
    log.info("Bucket creado (privado): s3://%s", bucket)
    return True


def subir(
    cliente: Any, bucket: str, raiz: Path, mapeo: Iterable[tuple[str, str]] = MAPEO_SUBIDA
) -> int:
    """Sube cada carpeta local a su prefijo. Devuelve el número de archivos subidos."""
    total = 0
    for carpeta, prefijo in mapeo:
        base = raiz / carpeta
        archivos = archivos_locales(base)
        if not archivos:
            log.warning("Sin archivos en %s; se omite", base)
            continue
        for archivo in archivos:
            cliente.upload_file(str(archivo), bucket, clave_s3(prefijo, archivo, base))
        log.info("%s -> s3://%s/%s/ (%d archivos)", carpeta, bucket, prefijo, len(archivos))
        total += len(archivos)
    return total


def listar_claves(cliente: Any, bucket: str, prefijo: str) -> list[str]:
    """Todas las claves bajo `prefijo/` (paginado)."""
    claves: list[str] = []
    paginador = cliente.get_paginator("list_objects_v2")
    for pagina in paginador.paginate(Bucket=bucket, Prefix=f"{prefijo.rstrip('/')}/"):
        claves.extend(obj["Key"] for obj in pagina.get("Contents", []))
    return [c for c in claves if not c.endswith("/")]


def bajar(
    cliente: Any,
    bucket: str,
    raiz: Path,
    mapeo: Iterable[tuple[str, str]] = MAPEO_BAJADA,
    solo_si_falta: bool = False,
) -> int:
    """Descarga cada prefijo a su carpeta local. Devuelve el número de archivos bajados."""
    total = 0
    for carpeta, prefijo in mapeo:
        destino = raiz / carpeta
        if solo_si_falta and not carpeta_vacia(destino):
            log.info("%s ya tiene archivos; no se descarga", carpeta)
            continue
        claves = listar_claves(cliente, bucket, prefijo)
        if not claves:
            log.warning("No hay archivos en s3://%s/%s/", bucket, prefijo)
            continue
        for clave in claves:
            relativa = clave[len(prefijo.rstrip("/")) + 1 :]
            ruta = destino / relativa
            ruta.parent.mkdir(parents=True, exist_ok=True)
            cliente.download_file(bucket, clave, str(ruta))
        log.info("s3://%s/%s/ -> %s (%d archivos)", bucket, prefijo, carpeta, len(claves))
        total += len(claves)
    return total


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada de línea de comandos."""
    parser = argparse.ArgumentParser(description="Sincroniza el Data Warehouse con S3.")
    parser.add_argument("accion", choices=["subir", "bajar"])
    parser.add_argument(
        "--si-falta",
        action="store_true",
        help="(bajar) descargar solo las carpetas locales que estén vacías",
    )
    parser.add_argument("--raiz", default=".", help="raíz del proyecto (por defecto: .)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    if not settings.s3_bucket:
        log.error("Falta S3_BUCKET en .env")
        return 2
    raiz = Path(args.raiz).resolve()

    try:
        cliente = crear_cliente(settings)
        if args.accion == "subir":
            asegurar_bucket(cliente, settings.s3_bucket, settings.aws_region)
            n = subir(cliente, settings.s3_bucket, raiz)
        else:
            n = bajar(cliente, settings.s3_bucket, raiz, solo_si_falta=args.si_falta)
    except Exception as exc:  # noqa: BLE001 - mensaje claro para el usuario
        nombre = type(exc).__name__
        log.error("Error con S3 (%s): %s", nombre, exc)
        if "ExpiredToken" in str(exc):
            log.error("Las credenciales del Learner Lab caducaron: cópialas de nuevo.")
        return 1
    log.info("Listo: %d archivos (%s)", n, args.accion)
    return 0


if __name__ == "__main__":
    sys.exit(main())
