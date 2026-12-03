"""Fixtures for the API tests. They need a PostgreSQL database:

  - set TEST_DATABASE_URL (for example the Docker Compose database, in a separate database), or
  - install `pgserver` (an embedded PostgreSQL, handy for development: pip install pgserver).

Without either, the database tests are skipped. The tests never touch DATABASE_URL.
"""

import os
import tempfile

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from api_testdata import build_phase3


@pytest.fixture(scope="session")
def database_url():
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        name = (make_url(url).database or "").lower()
        if "test" not in name or url == os.getenv("DATABASE_URL"):
            pytest.exit(f"TEST_DATABASE_URL must point to a database dedicated to the tests (its name must contain "
                        f"'test', and it must differ from DATABASE_URL); got database '{name}'.", returncode=2)
        yield url
        return
    try:
        import pgserver
    except ImportError:
        pytest.skip("set TEST_DATABASE_URL or install pgserver to run the database tests")
    with tempfile.TemporaryDirectory() as directory:
        server = pgserver.get_server(directory)
        yield server.get_uri().replace("postgresql://", "postgresql+psycopg://", 1)
        server.cleanup()


@pytest.fixture(scope="session")
def engine(database_url):
    """The test database, with its schema created by the Alembic migrations (so the migrations are what is tested).

    Nothing is dropped: a test database that already holds tables not managed by Alembic is refused, and the
    schema is left in place after the session (the next session finds it already at the latest revision).
    """
    from backend.app.db.migrate import upgrade
    engine = create_engine(database_url)
    tables = set(inspect(engine).get_table_names())
    if tables and "alembic_version" not in tables:
        pytest.exit("The test database contains tables that Alembic does not manage (created by an older version). "
                    "Recreate the empty test database, for example:  docker compose exec db psql -U energyguard "
                    "-c 'DROP DATABASE energyguard_test' -c 'CREATE DATABASE energyguard_test'", returncode=2)
    upgrade(database_url)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def phase3(tmp_path_factory):
    return build_phase3(tmp_path_factory.mktemp("phase3"))


@pytest.fixture(scope="session")
def loaded(engine, phase3):
    """The synthetic export imported once, as the active run."""
    from backend.app.ingestion.importer import import_run
    paths = phase3["paths"]
    report = import_run(
        engine, label="test-run", events_path=paths["events.parquet"], incidents_path=paths["incidents.parquet"],
        evidence_path=paths["evidence.jsonl"], readings_path=paths["building_timeseries.parquet"],
        buildings_path=paths["buildings.parquet"], rules_path=paths["rules.json"], replace=True)
    return report


@pytest.fixture
def make_client(engine, loaded):
    """Build a test client. `llm` and `rag` replace the real gateways; by default both are disabled,
    so the tests never depend on a key, on Chroma or on the network, whatever the local .env contains."""
    from fastapi.testclient import TestClient
    from backend.app.core.config import Settings
    from backend.app.db.session import get_db
    from backend.app.integrations.llm_gateway import LlmGateway
    from backend.app.integrations.rag_gateway import RagGateway
    from backend.app.main import create_app

    def build(llm=None, rag=None, **client_options):
        offline = Settings(_env_file=None, llm_enabled=False, rag_enabled=False)
        app = create_app(llm=llm or LlmGateway(offline), rag=rag or RagGateway(offline))

        def override():
            with Session(engine, expire_on_commit=False) as session:
                yield session

        app.dependency_overrides[get_db] = override
        return TestClient(app, **client_options)

    return build


@pytest.fixture
def client(make_client):
    return make_client()
