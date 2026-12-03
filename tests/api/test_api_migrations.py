"""Tests of the Alembic migrations. Each one works on its own freshly created empty database."""

import os
import uuid

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from backend.app.db import models  # noqa: F401
from backend.app.db.base import Base
from backend.app.db.migrate import alembic_config, downgrade, upgrade
from backend.app.db.schema import head_revision, schema_problem

EXPECTED_TABLES = {"pipeline_runs", "buildings", "hourly_readings", "incidents", "events", "event_evidence",
                   "explanations", "explanation_sources"}


@pytest.fixture
def empty_url(database_url):
    """A new, empty database (created here, dropped here: no existing database is touched)."""
    name = f"migration_test_{uuid.uuid4().hex[:10]}"
    admin = create_engine(database_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    url = make_url(database_url).set(database=name).render_as_string(hide_password=False)
    yield url
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    admin.dispose()


def tables(url):
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def run(url, sql, **params):
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            result = connection.execute(text(sql), params)
            return result.scalar() if result.returns_rows else None
    finally:
        engine.dispose()


def test_upgrade_on_an_empty_database_creates_the_expected_tables_and_records_the_revision(empty_url):
    assert tables(empty_url) == set()
    upgrade(empty_url)
    assert tables(empty_url) == EXPECTED_TABLES | {"alembic_version"}
    assert run(empty_url, "SELECT version_num FROM alembic_version") == head_revision() == "0001"


def test_upgrading_twice_changes_nothing(empty_url):
    upgrade(empty_url)
    upgrade(empty_url)
    assert tables(empty_url) == EXPECTED_TABLES | {"alembic_version"}


def test_the_migration_matches_the_models_exactly(empty_url):
    """If someone edits models.py without writing a migration, this fails (same check as `alembic check`)."""
    upgrade(empty_url)
    engine = create_engine(empty_url)
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(connection, opts={"compare_type": True})
            assert compare_metadata(context, Base.metadata) == []
    finally:
        engine.dispose()


def test_downgrade_then_upgrade_round_trip_on_an_empty_schema(empty_url):
    upgrade(empty_url)
    downgrade(empty_url)
    assert tables(empty_url) == {"alembic_version"}
    upgrade(empty_url)
    assert tables(empty_url) == EXPECTED_TABLES | {"alembic_version"}


def test_downgrade_is_refused_while_tables_hold_data_and_changes_nothing(empty_url, monkeypatch):
    monkeypatch.delenv("ALLOW_DESTRUCTIVE_DOWNGRADE", raising=False)
    upgrade(empty_url)
    run(empty_url, "INSERT INTO pipeline_runs (label) VALUES ('keep me')")
    with pytest.raises(RuntimeError, match="Refusing to downgrade.*pipeline_runs"):
        downgrade(empty_url)
    assert tables(empty_url) == EXPECTED_TABLES | {"alembic_version"}
    assert run(empty_url, "SELECT count(*) FROM pipeline_runs") == 1
    assert run(empty_url, "SELECT version_num FROM alembic_version") == "0001"


def test_downgrade_with_the_explicit_flag_is_allowed(empty_url, monkeypatch):
    upgrade(empty_url)
    run(empty_url, "INSERT INTO pipeline_runs (label) VALUES ('x')")
    monkeypatch.setenv("ALLOW_DESTRUCTIVE_DOWNGRADE", "1")
    downgrade(empty_url)
    assert tables(empty_url) == {"alembic_version"}


def test_offline_mode_prints_the_sql_without_connecting(capsys):
    command.upgrade(alembic_config("postgresql+psycopg://nobody:none@nowhere.invalid/none"), "head", sql=True)
    sql = capsys.readouterr().out
    assert "CREATE TABLE events" in sql and "CREATE TABLE hourly_readings" in sql
    assert "ix_explanation_sources_explanation_id" in sql and "INSERT INTO pipeline_runs" not in sql


def test_constraints_exist_in_the_migrated_database(empty_url):
    """The constraints come from the migration itself, not from the models."""
    upgrade(empty_url)
    run(empty_url, "INSERT INTO pipeline_runs (label, is_active) VALUES ('a', true)")
    with pytest.raises(IntegrityError, match="uq_pipeline_runs_single_active"):
        run(empty_url, "INSERT INTO pipeline_runs (label, is_active) VALUES ('b', true)")
    run(empty_url, "INSERT INTO pipeline_runs (label, is_active) VALUES ('c', false)")     # inactive runs are unlimited
    with pytest.raises(IntegrityError, match="uq_pipeline_runs_label"):
        run(empty_url, "INSERT INTO pipeline_runs (label) VALUES ('c')")
    insert_incident = """INSERT INTO incidents (run_id, export_incident_id, site_id, start, "end", n_events, n_buildings,
        total_event_hours, duration_hours, main_event_export_id, priority_points, priority)
        VALUES ((SELECT id FROM pipeline_runs WHERE label = 'a'), 1, 1, '2016-01-01', '2016-01-02', 1, 1, 1, 1, 1, 1, :p)"""
    with pytest.raises(IntegrityError, match="ck_incidents_priority_label"):
        run(empty_url, insert_incident, p="critique")
    run(empty_url, insert_incident, p="haute")
    with pytest.raises(IntegrityError, match="uq_incidents_run_id_export_incident_id"):
        run(empty_url, insert_incident, p="faible")


def test_deleting_a_run_cascades_but_never_touches_buildings(empty_url):
    upgrade(empty_url)
    run(empty_url, "INSERT INTO buildings (building_id, site_id) VALUES (7, 1)")
    run(empty_url, "INSERT INTO pipeline_runs (label) VALUES ('r')")
    run(empty_url, "INSERT INTO hourly_readings (run_id, building_id, ts, meter_reading) "
                   "SELECT id, 7, '2016-01-01 00:00', 1.5 FROM pipeline_runs WHERE label = 'r'")
    run(empty_url, "DELETE FROM pipeline_runs WHERE label = 'r'")
    assert run(empty_url, "SELECT count(*) FROM hourly_readings") == 0
    assert run(empty_url, "SELECT count(*) FROM buildings") == 1


def test_schema_problem_says_what_to_do(empty_url):
    engine = create_engine(empty_url)
    try:
        with engine.connect() as connection:
            assert "has not been created" in schema_problem(connection) and "alembic upgrade head" in schema_problem(connection)
        upgrade(empty_url)
        with engine.connect() as connection:
            assert schema_problem(connection) is None
        run(empty_url, "UPDATE alembic_version SET version_num = 'unknown_revision'")
        with engine.connect() as connection:
            assert "unknown_revision" in schema_problem(connection)
    finally:
        engine.dispose()


def test_the_health_endpoint_reports_an_out_of_date_schema(empty_url):
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session
    from backend.app.core.config import Settings
    from backend.app.db.session import get_db
    from backend.app.integrations.llm_gateway import LlmGateway
    from backend.app.integrations.rag_gateway import RagGateway
    from backend.app.main import create_app

    offline = Settings(_env_file=None, llm_enabled=False, rag_enabled=False)
    app = create_app(llm=LlmGateway(offline), rag=RagGateway(offline))
    engine = create_engine(empty_url)

    def override():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_db] = override
    client = TestClient(app)
    try:
        body = client.get("/api/v1/health").json()
        assert body["status"] == "degraded" and "alembic upgrade head" in body["components"]["database"]["detail"]
        upgrade(empty_url)
        assert client.get("/api/v1/health").json()["status"] == "ok"
    finally:
        engine.dispose()


def test_the_importer_refuses_an_empty_database(empty_url, phase3, capsys):
    from backend.app.ingestion import cli
    paths = phase3["paths"]
    argv = ["cli", "--label", "x", "--events", str(paths["events.parquet"]), "--incidents", str(paths["incidents.parquet"]),
            "--evidence", str(paths["evidence.jsonl"]), "--database-url", empty_url]
    import sys
    old = sys.argv
    sys.argv = argv
    try:
        assert cli.main() == 1
    finally:
        sys.argv = old
    assert "alembic upgrade head" in capsys.readouterr().out
    assert tables(empty_url) == set()            # the importer does not create tables
