"""Pruebas de scripts/s3_sync.py con un cliente S3 falso (sin red ni AWS)."""

from pathlib import Path

from scripts import s3_sync


class ClienteFalso:
    """Imita lo mínimo de boto3 S3: upload_file, paginador y download_file."""

    def __init__(self) -> None:
        self.objetos: dict[str, bytes] = {}

    def upload_file(self, origen: str, bucket: str, clave: str) -> None:
        self.objetos[clave] = Path(origen).read_bytes()

    def get_paginator(self, _nombre: str) -> "ClienteFalso":
        return self

    def paginate(self, Bucket: str, Prefix: str):  # noqa: N803 - firma de boto3
        yield {"Contents": [{"Key": k} for k in sorted(self.objetos) if k.startswith(Prefix)]}

    def download_file(self, bucket: str, clave: str, destino: str) -> None:
        Path(destino).write_bytes(self.objetos[clave])


def _crear(ruta: Path, contenido: str = "x") -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(contenido, encoding="utf-8")


def test_clave_s3_usa_separadores_posix(tmp_path: Path) -> None:
    archivo = tmp_path / "v2" / "p50.joblib"
    assert s3_sync.clave_s3("models", archivo, tmp_path) == "models/v2/p50.joblib"


def test_subir_y_bajar_ida_y_vuelta(tmp_path: Path) -> None:
    origen = tmp_path / "laptop"
    _crear(origen / "models" / "v2" / "metadata.json", "{}")
    _crear(origen / "data" / "processed" / "series" / "GSPC.parquet", "pq")
    _crear(origen / "data" / "raw" / "fred" / "DGS10.parquet", "raw")
    _crear(origen / "models" / "__pycache__" / "x.pyc", "no")

    cliente = ClienteFalso()
    assert s3_sync.subir(cliente, "bucket", origen) == 3
    assert "models/v2/metadata.json" in cliente.objetos
    assert "raw/fred/DGS10.parquet" in cliente.objetos
    assert not any("__pycache__" in k for k in cliente.objetos)

    destino = tmp_path / "ec2"
    assert s3_sync.bajar(cliente, "bucket", destino) == 2  # solo processed y models
    assert (destino / "models" / "v2" / "metadata.json").read_text() == "{}"
    assert (destino / "data" / "processed" / "series" / "GSPC.parquet").exists()
    assert not (destino / "data" / "raw").exists()


def test_bajar_si_falta_no_sobrescribe(tmp_path: Path) -> None:
    cliente = ClienteFalso()
    cliente.objetos["models/v2/p50.joblib"] = b"nuevo"
    cliente.objetos["processed/series/GSPC.parquet"] = b"pq"
    _crear(tmp_path / "models" / "v2" / "p50.joblib", "local")

    n = s3_sync.bajar(cliente, "bucket", tmp_path, solo_si_falta=True)

    assert n == 1  # solo processed, que estaba vacía
    assert (tmp_path / "models" / "v2" / "p50.joblib").read_text() == "local"


def test_carpeta_vacia(tmp_path: Path) -> None:
    assert s3_sync.carpeta_vacia(tmp_path / "no-existe")
    (tmp_path / "vacia" / "sub").mkdir(parents=True)
    assert s3_sync.carpeta_vacia(tmp_path / "vacia")
    _crear(tmp_path / "llena" / "a.txt")
    assert not s3_sync.carpeta_vacia(tmp_path / "llena")
