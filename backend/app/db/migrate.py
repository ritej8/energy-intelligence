"""Run Alembic from Python (tests, scripts). The normal way is the command line: alembic upgrade head."""

from alembic import command
from alembic.config import Config

from backend.app.core.config import ROOT


def alembic_config(url: str | None = None) -> Config:
    """Alembic configuration. Without `url`, the database comes from DATABASE_URL / .env."""
    config = Config(str(ROOT / "alembic.ini"))
    if url is not None:
        config.attributes["url"] = url
    return config


def upgrade(url: str | None = None, revision: str = "head") -> None:
    command.upgrade(alembic_config(url), revision)


def downgrade(url: str | None = None, revision: str = "base") -> None:
    command.downgrade(alembic_config(url), revision)
