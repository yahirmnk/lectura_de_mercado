"""Pruebas de la configuración central."""

from core.config import Settings


def test_database_url_codifica_caracteres_especiales() -> None:
    """La contraseña con @, : o / no debe romper la URL de conexión."""
    s = Settings(
        _env_file=None,
        postgres_user="proyectaia",
        postgres_password="p@ss:w/rd",
        postgres_host="db",
        postgres_port=5432,
        postgres_db="proyectaia",
    )
    assert s.database_url == "postgresql+psycopg://proyectaia:p%40ss%3Aw%2Frd@db:5432/proyectaia"


def test_database_url_evita_localhost_ipv6() -> None:
    """`localhost` se resuelve a 127.0.0.1 para no colgarse intentando ::1 en Windows."""
    s = Settings(_env_file=None, postgres_host="localhost", postgres_port=5433)
    assert "@127.0.0.1:5433/" in s.database_url
    assert "@db:5432/" in Settings(_env_file=None, postgres_host="db").database_url


def test_pruebas_sin_s3() -> None:
    """Aunque el .env active S3 (despliegue), en pruebas queda desactivado (tests/conftest.py)."""
    assert Settings().s3_upload_enabled is False
