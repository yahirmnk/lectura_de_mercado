"""Pruebas de carga: S3 desactivado por defecto y escritura local."""

import pandas as pd

from core.config import Settings
from etl.load import load_parquet, load_to_s3, nombre_archivo


def test_s3_desactivado_por_defecto() -> None:
    assert Settings.model_fields["s3_upload_enabled"].default is False


def test_load_to_s3_no_llama_aws_si_esta_desactivado(settings, tmp_path, monkeypatch) -> None:
    import boto3

    def _prohibido(*args, **kwargs):
        raise AssertionError("No se debe llamar a AWS con la carga desactivada")

    monkeypatch.setattr(boto3, "client", _prohibido)
    (tmp_path / "a.parquet").write_bytes(b"x")
    assert load_to_s3(tmp_path, "raw/prueba", settings) == []


def test_load_parquet_y_nombres(tmp_path) -> None:
    ruta = load_parquet(pd.Series([1.0, 2.0], name="v"), tmp_path / "x" / "s.parquet")
    assert pd.read_parquet(ruta)["v"].tolist() == [1.0, 2.0]
    assert nombre_archivo("^GSPC") == "GSPC"
