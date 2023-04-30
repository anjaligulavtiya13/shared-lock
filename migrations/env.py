from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from shared_lock.config import Settings
from shared_lock.database import database_url
from shared_lock.entities import Base

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=database_url(Settings.from_env().database_url),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    settings = Settings.from_env()
    engine = create_engine(
        database_url(settings.database_url),
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={"connect_timeout": settings.postgres_connect_timeout_seconds},
    )
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
