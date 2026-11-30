"""Blindaje global de las pruebas: nunca se conectan a AWS.

El `.env` local puede tener `S3_UPLOAD_ENABLED=true` (para el despliegue). Las variables de
entorno tienen prioridad sobre el `.env` en pydantic-settings, así que aquí se fuerza a
`false` antes de cargar cualquier `Settings`, y además cualquier cliente de boto3 falla.
"""

import os
from collections.abc import Iterator

import pytest

os.environ["S3_UPLOAD_ENABLED"] = "false"


@pytest.fixture(autouse=True)
def _sin_aws(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """S3 desactivado y boto3 bloqueado en cada prueba."""
    monkeypatch.setenv("S3_UPLOAD_ENABLED", "false")
    from core.config import get_settings

    get_settings.cache_clear()

    def _prohibido(*args: object, **kwargs: object) -> None:
        raise AssertionError("Las pruebas no deben conectarse a AWS")

    try:
        import boto3

        monkeypatch.setattr(boto3, "client", _prohibido)
        monkeypatch.setattr(boto3, "resource", _prohibido)
        monkeypatch.setattr(boto3, "Session", _prohibido)
    except ImportError:
        pass
    yield
    get_settings.cache_clear()
