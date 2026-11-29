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
    # Carga a S3 desactivada por defecto: el ETL trabaja en local hasta activarla.
    s3_upload_enabled: bool = False

    banxico_token: str = ""
    fred_api_key: str = ""

    # --- ETL ---
    data_dir: str = "data"
    etl_start_date: str = "1985-01-01"  # inicio de consulta para Banxico y FRED
    yf_tickers: list[str] = ["^GSPC", "^IXIC", "SPY", "QQQ", "VOO"]
    yf_vix_ticker: str = "^VIX"
    banxico_base_url: str = "https://www.banxico.org.mx/SieAPIRest/service/v1"
    # id de serie SIE -> nombre de columna
    banxico_series: dict[str, str] = {
        "SF43936": "cetes28",
        "SF61745": "tasa_objetivo",
        "SF43718": "tipo_cambio_fix",
        "SP1": "inpc",
    }
    banxico_chunk_years: int = 10  # tamaño de cada consulta para no exceder límites del SIE
    # id de serie FRED -> nombre de columna
    fred_series: dict[str, str] = {"FEDFUNDS": "fed_funds", "DGS10": "us10y"}
    http_timeout: int = 30
    http_retries: int = 3
    http_backoff: float = 2.0
    # Rezagos de publicación (evitan look-ahead): un dato fechado en t se usa desde t + rezago.
    inpc_publication_lag_days: int = 15  # días después del fin del mes de referencia
    fedfunds_publication_lag_days: int = 7  # días después del fin del mes de referencia
    daily_macro_lag_bdays: dict[str, int] = {
        "cetes28": 0,
        "tasa_objetivo": 0,
        "tipo_cambio_fix": 0,
        "us10y": 1,
        "vix": 0,
    }
    outlier_window: int = 252  # ventana (pasada) para la detección robusta de atípicos
    outlier_mad_k: float = 5.0  # umbral en desviaciones MAD
    target_horizons: list[int] = [21, 63, 126, 252]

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
