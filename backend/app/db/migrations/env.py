"""Alembic environment.

Connection URL, in order of priority:
  1. config.attributes["url"]  (set by code that runs migrations programmatically, e.g. the tests)
  2. DATABASE_URL / .env       (backend/app/core/config.py)

Migrations only change the SCHEMA. Loading Phase 3 data is a separate step (backend.app.ingestion.cli).
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from backend.app.core.config import get_settings
from backend.app.db import models  # noqa: F401  (registers every table on Base.metadata)
from backend.app.db.base import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _url() -> str:
    return config.attributes.get("url") or get_settings().database_url


def run_migrations_offline() -> None:
    """Generate SQL without connecting:  alembic upgrade head --sql"""
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True,
                      dialect_opts={"paramstyle": "named"}, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
