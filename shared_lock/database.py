from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.orm import Session, sessionmaker

from shared_lock.config import Settings


def database_url(value: str) -> URL:
    """Use psycopg 3 for both plain PostgreSQL URLs and explicit driver URLs."""
    url = make_url(value)
    if url.drivername not in {"postgres", "postgresql", "postgresql+psycopg"}:
        raise ValueError("DATABASE_URL must use PostgreSQL with the psycopg driver")
    return url.set(drivername="postgresql+psycopg")


def create_database_engine(settings: Settings) -> Engine:
    return create_engine(
        database_url(settings.database_url),
        pool_size=settings.postgres_pool_size,
        max_overflow=0,
        pool_timeout=settings.postgres_pool_timeout_seconds,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": settings.postgres_connect_timeout_seconds,
            "options": f"-c statement_timeout={settings.postgres_statement_timeout_ms}",
        },
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    # Share the factory between workers' threads, never individual sessions.
    return sessionmaker(bind=engine, expire_on_commit=False)
