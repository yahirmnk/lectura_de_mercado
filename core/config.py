"""Configuración central del proyecto. Única fuente de variables de entorno."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Lee los valores de .env (o de variables de entorno del sistema)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "local"

    postgres_user: str = "proyectaia"
    postgres_password: str = ""
    postgres_db: str = "proyectaia"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    aws_region: str = "us-east-1"
    s3_bucket: str = ""

    banxico_token: str = ""
    fred_api_key: str = ""

    anthropic_api_key: str = ""
    llm_model: str = "claude-haiku-5-5"

    api_url: str = "http://localhost:8000"

    @property
    def database_url(self) -> str:
        """URL de conexión para SQLAlchemy (driver psycopg 3)."""
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    """Devuelve la configuración (se crea una sola vez)."""
    return Settings()
