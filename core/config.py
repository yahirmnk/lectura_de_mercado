"""Configuración central del proyecto. Única fuente de variables de entorno."""

from functools import lru_cache
from urllib.parse import quote_plus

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
    # Acciones individuales (Mejora 2). Lista aparte de `yf_tickers` para no alterar a
    # quienes ya iteran `yf_tickers` (K-Means, Inicio). Precios ajustados (auto_adjust).
    yf_acciones: list[str] = ["MSFT", "NVDA", "WALMEX.MX"]
    # Metadatos por ticker para las capas de arriba. Sin entrada: `moneda_ticker` -> USD.
    ticker_moneda: dict[str, str] = {
        "^GSPC": "USD",
        "^IXIC": "USD",
        "SPY": "USD",
        "QQQ": "USD",
        "VOO": "USD",
        "^VIX": "USD",
        "MSFT": "USD",
        "NVDA": "USD",
        "WALMEX.MX": "MXN",  # cotiza en la BMV
    }
    ticker_tipo: dict[str, str] = {
        "^GSPC": "indice",
        "^IXIC": "indice",
        "SPY": "etf",
        "QQQ": "etf",
        "VOO": "etf",
        "^VIX": "volatilidad",
        "MSFT": "accion",
        "NVDA": "accion",
        "WALMEX.MX": "accion",
    }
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
    # Variables relativas entre índices (correlación/beta 63d, momentum relativo): ticker -> par.
    etl_pares_cruzados: dict[str, str] = {"^GSPC": "^IXIC", "^IXIC": "^GSPC"}
    # Referencia de mercado de cada acción para las mismas columnas cruzadas. WALMEX.MX
    # también usa ^GSPC: el ETL no tiene índice mexicano (cálculo en moneda local).
    etl_referencia_acciones: dict[str, str] = {
        "MSFT": "^GSPC",
        "NVDA": "^GSPC",
        "WALMEX.MX": "^GSPC",
    }

    # --- ML: modelo supervisado (LightGBM cuantílico) ---
    models_dir: str = "models"
    model_version: str = "v1"  # versión que genera `ml.train` (experimento evaluado)
    # Versión que se sirve (API / Monte Carlo por defecto) y versión evaluada de la que
    # `ml.train_produccion` copia conjunto de variables e hiperparámetros.
    model_version_produccion: str = "v2"
    model_version_base_produccion: str = "v1"
    ml_target: str = "target_ret_12m"  # log-rendimiento futuro a 12 meses
    ml_horizon_days: int = 252
    ml_quantiles: list[float] = [0.1, 0.5, 0.9]
    # Solo los índices entran al entrenamiento; los ETFs usan las variables de su índice.
    ml_train_tickers: list[str] = ["^GSPC", "^IXIC"]
    ml_etf_index_map: dict[str, str] = {"SPY": "^GSPC", "VOO": "^GSPC", "QQQ": "^IXIC"}
    # Niveles no estacionarios que identifican la época más que el régimen (fuga espuria).
    ml_excluded_features: list[str] = ["close", "inpc", "tipo_cambio_fix"]
    # Conjuntos candidatos: columnas que se quitan ADEMÁS de `ml_excluded_features`.
    # A: todas (historia 2008+ por tasa_objetivo). B: sin tasa objetivo (~1992+).
    # C: B sin niveles de tasas (con tendencia secular en la muestra); conserva diferenciales.
    ml_featuresets: dict[str, list[str]] = {
        "A": [],
        "B": ["tasa_objetivo", "spread_cetes_objetivo"],
        "C": ["tasa_objetivo", "spread_cetes_objetivo", "cetes28", "fed_funds", "us10y"],
    }
    ml_index_indicator: bool = True  # agrega `indice_ixic` (0 = ^GSPC, 1 = ^IXIC)
    ml_test_years: float = 3.0  # últimos años de fechas con target disponible
    ml_purge_days: int = 252  # hueco entre fin del train e inicio del test
    ml_cv_splits: int = 5
    ml_cv_gap: int = 252  # hueco entre train y validación en cada fold (en fechas)
    ml_cv_test_size: int = 504  # fechas por ventana de validación (igual para A y B)
    ml_n_trials: int = 30  # trials de Optuna por cuantil
    ml_seed: int = 42
    ml_n_jobs: int = 4
    ml_shap_sample: int = 5000
    # Baseline: cuantiles históricos expansivos (None) o móviles de N días.
    ml_baseline_window: int | None = None
    ml_baseline_min_obs: int = 252
    # Variables técnicas de corto plazo (etl.features): el modelo de 12 m NO las usa
    # (`columnas_conjunto` las excluye para conservar exactamente sus conjuntos A/B/C).
    ml_technical_features: list[str] = [
        "ret_1w",
        "ret_2w",
        "rsi_14",
        "dist_sma20",
        "vol_1w",
        "ratio_vol_1m_12m",
        "z_ret_1m",
        "corr_63d",
        "beta_63d",
        "ret_rel_1m",
        "ret_rel_3m",
    ]

    # --- ML: horizontes cortos (1 y 3 meses), ver ml/train_corto.py y ADR-008 ---
    model_version_corto: str = "corto-v1"  # experimento evaluado (train hasta inicio_test - h)
    model_version_corto_produccion: str = "corto-v1-prod"  # todos los datos, servida
    ml_corto_horizontes: dict[str, int] = {"1m": 21, "3m": 63}  # etiqueta -> días hábiles
    # Mismo periodo de test que v1 (12 m) para comparabilidad; purga = horizonte.
    ml_corto_test_inicio: str = "2022-11-25"
    ml_corto_test_fin: str = "2025-11-25"
    ml_corto_n_trials: int = 30  # trials de Optuna por cuantil y horizonte
    # Conjuntos candidatos: base de 12 m (A/B/C) + grupos extra ("tecnicas", "interacciones").
    ml_corto_conjuntos: dict[str, dict] = {
        "M": {"base": "B", "extras": []},
        "T": {"base": "B", "extras": ["tecnicas"]},
        "TI": {"base": "B", "extras": ["tecnicas", "interacciones"]},
        "TC": {"base": "C", "extras": ["tecnicas"]},
    }
    # Variables que se multiplican por `indice_ixic` en el grupo "interacciones".
    ml_corto_interacciones: list[str] = [
        "ret_1w",
        "ret_1m",
        "rsi_14",
        "dist_sma20",
        "vol_1m",
        "ratio_vol_1m_12m",
        "beta_63d",
        "ret_rel_1m",
    ]

    # --- ML: acciones individuales (Mejora 2), ver ml/train_acciones.py y ADR-008 ---
    model_version_acciones: str = "acciones-v1"  # evaluado (validación + test una vez)
    model_version_acciones_produccion: str = "acciones-v1-prod"  # todos los datos, servida
    # Mismo periodo de test que v1 (12 m); purga = 252 fechas (más purga exacta por acción).
    ml_acciones_test_inicio: str = "2022-11-25"
    ml_acciones_test_fin: str = "2025-11-25"
    ml_acciones_n_trials: int = 20  # trials de Optuna por cuantil (modelo apilado)
    ml_acciones_conjunto_base: str = "B"  # base de 12 m; se agregan técnicas e indicadores

    # --- ML: backtest de estrategia cuantitativa (Mejora 3), ver ml/estrategia.py y ADR-008 ---
    estrategia_version: str = "estrategia-v1"
    estrategia_tickers: list[str] = ["^GSPC", "^IXIC"]  # el primero es el caso principal
    estrategia_conjunto: str = "T"  # conjunto corto (B + técnicas) de `ml_corto_conjuntos`
    estrategia_alpha: float = 0.1  # cuantil que se predice (P10)
    estrategia_horizontes: dict[str, int] = {"1m": 21, "3m": 63}
    estrategia_reentreno_meses: int = 12  # walk-forward expansivo: reentrena cada N meses
    estrategia_min_filas_train: int = 1000
    # Hiperparámetros FIJOS (sin Optuna), elegidos a priori: modelo pequeño y regularizado.
    estrategia_hiperparametros: dict[str, float | int] = {
        "n_estimators": 200,
        "learning_rate": 0.03,
        "num_leaves": 7,
        "max_depth": 3,
        "min_child_samples": 500,
        "subsample": 0.5,
        "colsample_bytree": 0.5,
        "reg_lambda": 10.0,
        "min_split_gain": 0.0,
    }
    estrategia_costo: float = 0.001  # 0.1 % por operación (cada cambio índice <-> CETES)
    # Rejilla de umbrales sobre el P10 predicho (rendimiento simple del horizonte).
    estrategia_umbrales: list[float] = [round(-0.15 + 0.005 * i, 3) for i in range(35)]
    estrategia_suavizado: int = 3  # ventana (umbrales vecinos) para suavizar el Sharpe
    estrategia_max_operaciones_anio: float = 4.0  # por encima se penaliza
    estrategia_penalizacion_operacion: float = 0.1  # Sharpe restado por operación/año extra
    # Validación: meses t -> t+1 con t >= inicio y t+1 <= fin. Test: meses completos dentro.
    estrategia_validacion_inicio: str = "2004-12-31"
    estrategia_validacion_fin: str = "2022-08-31"
    estrategia_test_inicio: str = "2022-11-25"
    estrategia_test_fin: str = "2025-11-25"

    # --- ML: K-Means de perfiles de riesgo ---
    kmeans_k_range: list[int] = [2, 3, 4, 5, 6]
    kmeans_k: int | None = None  # None = elección automática (silueta + DB + codo)
    # K-Means con acciones: k fijado por interpretabilidad (3 perfiles = perfil de riesgo del
    # usuario). El óptimo por métricas se sigue calculando y reportando (ver ADR-009).
    kmeans_k_acciones: int | None = 3
    # Los centroides se ajustan sin las acciones (índices, ETFs y CETES, como en v2) y las
    # acciones solo se clasifican; con ellas en el ajuste, k = 3 junta índices y CETES.
    kmeans_ajuste_sin_acciones: bool = True
    kmeans_start_year: int = 2000
    kmeans_window_days: int = 756  # ventana móvil de 3 años por instrumento
    kmeans_step_days: int = 21  # avance mensual de la ventana
    cetes_instrument: str = "CETES28"

    # --- Monte Carlo ---
    mc_n_sims: int = 10000
    mc_seed: int = 42
    mc_n_paths_plot: int = 50  # trayectorias de muestra para graficar
    # Distribución de los años 2 en adelante: "baseline" (incondicional) o "modelo".
    mc_following_years: str = "baseline"

    # --- LLM (Gemini, SDK google-genai; ver ADR-004) ---
    gemini_api_key: str = ""
    # Flash estable del nivel gratuito según la documentación oficial (nov 2026).
    gemini_model: str = "gemini-3.8-flash"
    # Si el principal falla (saturación 503/504, permiso 403), se prueba el respaldo y
    # después la plantilla. gemini-3.6-flash: Flash estable de la generación anterior.
    gemini_modelos_respaldo: list[str] = ["gemini-3.6-flash"]
    # Incluye los tokens de razonamiento del modelo; con 1024 la respuesta salía cortada.
    llm_max_tokens: int = 2048
    # Por modelo. Peor caso ≈ timeout × modelos; debe quedar bajo el timeout de la app (30 s).
    llm_timeout_s: float = 12.0
    llm_max_retries: int = 0

    api_url: str = "http://localhost:8000"
    # Página de presentación (nginx). Si landing_url está vacío, se arma con el host del navegador
    # y web_port (80 en EC2; 8080 en Windows si el 80 está ocupado).
    landing_url: str = ""
    web_port: int = 80
    # --- API ---
    db_connect_timeout_s: int = 3  # para que /salud no se quede colgado si la BD está caída
    db_echo: bool = False
    api_seed_on_startup: bool = True  # seed idempotente de instrumentos/modelos al arrancar
    api_monto_max: float = 100_000_000.0  # tope razonable del monto (MXN o USD)
    api_plazo_min_anios: float = 1.0
    api_plazo_max_anios: float = 30.0
    api_cors_origins: list[str] = ["http://localhost:8501", "http://127.0.0.1:8501"]

    @property
    def etl_tickers_features(self) -> list[str]:
        """Tickers con tabla de variables y targets: índices/ETFs y luego acciones."""
        return [*self.yf_tickers, *[t for t in self.yf_acciones if t not in self.yf_tickers]]

    def moneda_ticker(self, ticker: str) -> str:
        """Moneda de cotización de un ticker (USD si no está en `ticker_moneda`)."""
        return self.ticker_moneda.get(ticker, "USD")

    def tipo_ticker(self, ticker: str) -> str:
        """Tipo de instrumento: indice, etf, accion o volatilidad ('desconocido' si falta)."""
        return self.ticker_tipo.get(ticker, "desconocido")

    @property
    def database_url(self) -> str:
        """URL de conexión para SQLAlchemy (driver psycopg 3).

        Usuario y contraseña se codifican para soportar caracteres como @, : o /.
        `localhost` se cambia por `127.0.0.1`: en Windows, psycopg intenta primero `::1`
        (donde no escucha el contenedor) y se queda esperando hasta el `connect_timeout`
        o, sin él, indefinidamente (era la causa de que `alembic current` se colgara).
        """
        usuario = quote_plus(self.postgres_user)
        contrasena = quote_plus(self.postgres_password)
        host = "127.0.0.1" if self.postgres_host.lower() == "localhost" else self.postgres_host
        return (
            f"postgresql+psycopg://{usuario}:{contrasena}"
            f"@{host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    """Devuelve la configuración (se crea una sola vez)."""
    return Settings()
