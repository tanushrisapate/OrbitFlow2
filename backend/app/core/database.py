from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def build_engine(database_url: str) -> Engine:
    normalized_url = (
        database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        if database_url.startswith("postgresql://")
        else database_url.replace("postgres://", "postgresql+psycopg://", 1)
        if database_url.startswith("postgres://")
        else database_url
    )
    is_sqlite = normalized_url.startswith("sqlite")
    cfg = get_settings()
    connect_args: dict[str, object] = {"check_same_thread": False} if is_sqlite else {}
    if not is_sqlite and cfg.db_ssl_mode and "sslmode=" not in normalized_url:
        connect_args["sslmode"] = cfg.db_ssl_mode
    engine_kwargs = (
        {
            "pool_pre_ping": True,
            "pool_size": cfg.db_pool_size,
            "max_overflow": cfg.db_max_overflow,
            "pool_timeout": cfg.db_pool_timeout,
            "pool_recycle": cfg.db_pool_recycle,
        }
        if not is_sqlite
        else {}
    )
    eng = create_engine(normalized_url, connect_args=connect_args, future=True, **engine_kwargs)

    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return eng


settings = get_settings()
engine = build_engine(settings.sqlalchemy_database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional database session per request."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
