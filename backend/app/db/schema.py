"""Is the database schema the one this code expects? (revision recorded by Alembic vs latest migration)"""

from functools import lru_cache

from alembic.script import ScriptDirectory
from sqlalchemy import Connection, inspect, text

from backend.app.db.migrate import alembic_config


@lru_cache
def head_revision() -> str:
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def schema_problem(connection: Connection) -> str | None:
    """None when the schema is up to date, otherwise a message that says what to do. Never changes anything."""
    head = head_revision()
    if not inspect(connection).has_table("alembic_version"):
        return "The database schema has not been created. Run: alembic upgrade head"
    current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    if current != head:
        return (f"The database schema is at revision {current}, this version of the code expects {head}. "
                "Run: alembic upgrade head")
    return None
