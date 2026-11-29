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
