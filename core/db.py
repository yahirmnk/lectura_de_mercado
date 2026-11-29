"""Conexión a PostgreSQL (SQLAlchemy 2 + psycopg 3) compartida por la API y los scripts."""

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from core.config import Settings, get_settings


def crear_engine(settings: Settings | None = None) -> Engine:
    """Engine con `pool_pre_ping` y tiempo de conexión acotado."""
    settings = settings or get_settings()
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        echo=settings.db_echo,
        connect_args={"connect_timeout": settings.db_connect_timeout_s},
    )


# El engine no abre conexiones hasta el primer uso: importar este módulo no requiere BD.
engine = crear_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """Dependencia de FastAPI: una sesión por petición, siempre cerrada al final."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def bd_disponible(db: Session) -> bool:
    """True si la BD responde a `SELECT 1` (nunca lanza excepción)."""
    try:
        db.execute(text("SELECT 1"))
        return True
    except Exception:
        db.rollback()
        return False
