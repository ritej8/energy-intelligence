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
                   "explanations", "explanation_sources", "simulation_runs", "simulation_run_buildings",
                   "simulation_scores", "simulation_events", "simulation_incidents", "simulation_skips"}
SIMULATION_TABLES = {
    "simulation_runs", "simulation_run_buildings", "simulation_scores", "simulation_events",
    "simulation_incidents", "simulation_skips",
}
PRE_SKIP_TABLES = EXPECTED_TABLES - {"simulation_skips"}
BASE_TABLES = EXPECTED_TABLES - SIMULATION_TABLES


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


def column_names(url, table):
    engine = create_engine(url)
    try:
        return {column["name"] for column in inspect(engine).get_columns(table)}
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


def historical_snapshot(url):
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            snapshot = {}
            for table, order in (
                ("hourly_readings", "run_id, building_id, ts"),
                ("events", "id"),
                ("incidents", "id"),
            ):
                rows = connection.execute(text(f"SELECT * FROM {table} ORDER BY {order}")).all()
                snapshot[table] = (len(rows), rows)
            return snapshot
    finally:
        engine.dispose()


def test_upgrade_on_an_empty_database_creates_the_expected_tables_and_records_the_revision(empty_url):
    assert tables(empty_url) == set()
    upgrade(empty_url, "0001")
    assert tables(empty_url) == BASE_TABLES | {"alembic_version"}
    assert run(empty_url, "SELECT version_num FROM alembic_version") == "0001"
    upgrade(empty_url, "0002")
    assert tables(empty_url) == PRE_SKIP_TABLES | {"alembic_version"}
    assert run(empty_url, "SELECT version_num FROM alembic_version") == "0002"
    upgrade(empty_url, "0003")
    assert tables(empty_url) == EXPECTED_TABLES | {"alembic_version"}
    assert run(empty_url, "SELECT version_num FROM alembic_version") == "0003"
    assert head_revision() == "0003"


def test_upgrading_twice_changes_nothing(empty_url):
    upgrade(empty_url)
    upgrade(empty_url)
    assert tables(empty_url) == EXPECTED_TABLES | {"alembic_version"}


def test_simulation_skips_migration_downgrades_on_an_empty_database(empty_url):
    upgrade(empty_url, "0002")
    upgrade(empty_url, "0003")
    assert "simulation_skips" in tables(empty_url)
    downgrade(empty_url, "0002")
    assert "simulation_skips" not in tables(empty_url)
    assert run(empty_url, "SELECT version_num FROM alembic_version") == "0002"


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
    assert run(empty_url, "SELECT version_num FROM alembic_version") == "0003"


def test_downgrade_with_the_explicit_flag_is_allowed(empty_url, monkeypatch):
    upgrade(empty_url)
    run(empty_url, "INSERT INTO pipeline_runs (label) VALUES ('x')")
    monkeypatch.setenv("ALLOW_DESTRUCTIVE_DOWNGRADE", "1")
    downgrade(empty_url)
    assert tables(empty_url) == {"alembic_version"}


def test_offline_mode_prints_the_sql_without_connecting(capsys):
    config = alembic_config("postgresql+psycopg://nobody:none@nowhere.invalid/none")
    command.upgrade(config, "head", sql=True)
    sql = capsys.readouterr().out
    assert "CREATE TABLE events" in sql and "CREATE TABLE hourly_readings" in sql
    assert "ix_explanation_sources_explanation_id" in sql and "CREATE TABLE simulation_runs" in sql
    assert "CREATE TABLE simulation_skips" in sql
    assert "uq_simulation_runs_single_running" in sql and "INSERT INTO pipeline_runs" not in sql
    command.downgrade(config, "0003:0002", sql=True)
    assert "DROP TABLE simulation_skips" in capsys.readouterr().out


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


def test_simulation_constraints_and_source_run_protection(empty_url):
    upgrade(empty_url)
    run(empty_url, "INSERT INTO pipeline_runs (label) VALUES ('source')")
    insert_running = (
        "INSERT INTO simulation_runs (source_run_id, period_start, period_end, state) "
        "SELECT id, '2016-01-01', '2016-01-02', 'running' FROM pipeline_runs WHERE label = 'source'"
    )
    run(empty_url, insert_running)
    with pytest.raises(IntegrityError, match="uq_simulation_runs_single_running"):
        run(empty_url, insert_running)
    with pytest.raises(IntegrityError):
        run(empty_url, "DELETE FROM pipeline_runs WHERE label = 'source'")
    with pytest.raises(IntegrityError, match="ck_simulation_runs_speed_value"):
        run(empty_url, "INSERT INTO simulation_runs (source_run_id, period_start, period_end, speed) "
                       "SELECT id, '2016-01-01', '2016-01-02', 3 FROM pipeline_runs WHERE label = 'source'")


def test_simulation_revision_enforces_relations_and_allowed_values(empty_url):
    upgrade(empty_url)
    for table in ("simulation_incidents", "simulation_events"):
        assert {"period_start", "period_end"} <= column_names(empty_url, table)
        assert not {"start", "end"} & column_names(empty_url, table)
    assert {"start", "end"} <= column_names(empty_url, "incidents")
    assert {"start", "end"} <= column_names(empty_url, "events")
    run(empty_url, "INSERT INTO pipeline_runs (label) VALUES ('source')")
    run(empty_url, "INSERT INTO buildings (building_id, site_id) VALUES (7, 1)")

    def insert_simulation(speed, state):
        return run(
            empty_url,
            "INSERT INTO simulation_runs (source_run_id, period_start, period_end, speed, state) "
            "SELECT id, '2016-01-01', '2016-01-02', :speed, :state FROM pipeline_runs WHERE label = 'source' "
            "RETURNING id",
            speed=speed, state=state,
        )

    simulation_id = insert_simulation(1, "running")
    simulation_ids = [simulation_id]
    for speed, state in ((5, "idle"), (10, "paused"), (60, "completed"), (1, "failed"), (1, "stopped")):
        simulation_ids.append(insert_simulation(speed, state))
    assert run(empty_url, "SELECT count(DISTINCT speed) FROM simulation_runs") == 4
    assert run(empty_url, "SELECT count(DISTINCT state) FROM simulation_runs") == 6

    with pytest.raises(IntegrityError, match="uq_simulation_runs_single_running"):
        insert_simulation(5, "running")
    with pytest.raises(IntegrityError, match="ck_simulation_runs_speed_value"):
        insert_simulation(3, "idle")
    with pytest.raises(IntegrityError, match="ck_simulation_runs_state_label"):
        insert_simulation(1, "unknown")

    run(empty_url, "INSERT INTO simulation_run_buildings (simulation_run_id, building_id) VALUES (:run, 7)",
        run=simulation_id)
    with pytest.raises(IntegrityError):
        run(empty_url, "INSERT INTO simulation_run_buildings (simulation_run_id, building_id) VALUES (:run, 999)",
            run=simulation_id)
    insert_skip = (
        "INSERT INTO simulation_skips (simulation_run_id, building_id, ts, invalid_features) "
        "VALUES (:run, :building, '2016-01-01 01:00', CAST(:features AS jsonb))"
    )
    run(empty_url, insert_skip, run=simulation_id, building=7, features='["ratio"]')
    with pytest.raises(IntegrityError, match="pk_simulation_skips"):
        run(empty_url, insert_skip, run=simulation_id, building=7, features='["lag_1"]')
    with pytest.raises(IntegrityError):
        run(empty_url, insert_skip, run=simulation_id, building=999, features='["ratio"]')
    assert run(empty_url, "SELECT invalid_features FROM simulation_skips WHERE simulation_run_id = :run",
               run=simulation_id) == ["ratio"]
    run(empty_url, "INSERT INTO simulation_scores (simulation_run_id, building_id, ts, score) "
                   "VALUES (:run, 7, '2016-01-01 01:00', 0.9)", run=simulation_id)
    with pytest.raises(IntegrityError):
        run(empty_url, "INSERT INTO simulation_scores (simulation_run_id, building_id, ts, score) "
                       "VALUES (:run, 999, '2016-01-01 01:00', 0.9)", run=simulation_id)
    with pytest.raises(IntegrityError, match="ck_simulation_scores_probability_range"):
        run(empty_url, "INSERT INTO simulation_scores (simulation_run_id, building_id, ts, score) "
                       "VALUES (:run, 7, '2016-01-01 02:00', 1.1)", run=simulation_id)

    incident_id = run(
        empty_url,
        "INSERT INTO simulation_incidents "
        "(simulation_run_id, site_id, period_start, period_end, duration_hours, n_events, n_buildings, "
        "total_event_hours, max_score, priority_points, priority) "
        "VALUES (:run, 1, '2016-01-01', '2016-01-02', 24, 1, 1, 24, 0.9, 5, 'haute') RETURNING id",
        run=simulation_id,
    )
    with pytest.raises(IntegrityError, match="ck_simulation_incidents_period_order"):
        run(
            empty_url,
            "INSERT INTO simulation_incidents "
            "(simulation_run_id, site_id, period_start, period_end, duration_hours, n_events, n_buildings, "
            "total_event_hours, priority_points, priority) "
            "VALUES (:run, 1, '2016-01-02', '2016-01-01', 24, 1, 1, 24, 5, 'haute')",
            run=simulation_id,
        )
    event_sql = (
        "INSERT INTO simulation_events "
        "(simulation_run_id, incident_id, building_id, site_id, period_start, period_end, peak_time, duration_hours, "
        "scored_hours, missing_hours, anomalous_hours, seed_hours, max_score, mean_score, category, "
        "priority_points, priority) "
        "VALUES (:run, :incident, 7, 1, '2016-01-01', '2016-01-02', '2016-01-01 12:00', 24, "
        "24, 0, 24, 1, 0.9, 0.8, 'shutdown', 5, 'haute')"
    )
    run(empty_url, event_sql, run=simulation_id, incident=incident_id)
    with pytest.raises(IntegrityError, match="ck_simulation_events_period_order"):
        run(
            empty_url,
            "INSERT INTO simulation_events "
            "(simulation_run_id, building_id, site_id, period_start, period_end, peak_time, duration_hours, "
            "scored_hours, missing_hours, anomalous_hours, seed_hours, max_score, mean_score, category, "
            "priority_points, priority) "
            "VALUES (:run, 7, 1, '2016-01-02', '2016-01-01', '2016-01-01 12:00', 24, "
            "24, 0, 24, 1, 0.9, 0.8, 'shutdown', 5, 'haute')",
            run=simulation_id,
        )
    with pytest.raises(IntegrityError):
        run(empty_url, event_sql, run=simulation_ids[1], incident=incident_id)
    with pytest.raises(IntegrityError):
        run(empty_url, "DELETE FROM pipeline_runs WHERE label = 'source'")


def test_simulation_inserts_leave_imported_historical_rows_unchanged(empty_url, phase3):
    from backend.app.ingestion.importer import import_run

    upgrade(empty_url, "0001")
    upgrade(empty_url, "0002")
    paths = phase3["paths"]
    engine = create_engine(empty_url)
    try:
        imported = import_run(
            engine, label="historical", events_path=paths["events.parquet"],
            incidents_path=paths["incidents.parquet"], evidence_path=paths["evidence.jsonl"],
            readings_path=paths["building_timeseries.parquet"], buildings_path=paths["buildings.parquet"],
            rules_path=paths["rules.json"],
        )
    finally:
        engine.dispose()

    before = historical_snapshot(empty_url)
    assert before["hourly_readings"][0] == len(phase3["series"])
    assert before["events"][0] == len(phase3["events"])
    assert before["incidents"][0] == len(phase3["incidents"])

    simulation_id = run(
        empty_url,
        "INSERT INTO simulation_runs (source_run_id, period_start, period_end, state) "
        "VALUES (:source, '2016-02-01', '2016-02-20', 'running') RETURNING id",
        source=imported.run_id,
    )
    run(empty_url, "INSERT INTO simulation_run_buildings (simulation_run_id, building_id) "
                   "VALUES (:run, 101)", run=simulation_id)
    run(empty_url, "INSERT INTO simulation_scores (simulation_run_id, building_id, ts, score) "
                   "VALUES (:run, 101, '2016-02-01 00:00', 0.95)", run=simulation_id)
    incident_id = run(
        empty_url,
        "INSERT INTO simulation_incidents "
        "(simulation_run_id, site_id, period_start, period_end, duration_hours, n_events, n_buildings, "
        "total_event_hours, max_score, priority_points, priority) "
        "VALUES (:run, 1, '2016-02-01', '2016-02-02', 24, 1, 1, 24, 0.95, 5, 'haute') RETURNING id",
        run=simulation_id,
    )
    run(
        empty_url,
        "INSERT INTO simulation_events "
        "(simulation_run_id, incident_id, building_id, site_id, period_start, period_end, peak_time, duration_hours, "
        "scored_hours, missing_hours, anomalous_hours, seed_hours, max_score, mean_score, category, "
        "priority_points, priority) "
        "VALUES (:run, :incident, 101, 1, '2016-02-01', '2016-02-02', '2016-02-01 12:00', 24, "
        "24, 0, 24, 1, 0.95, 0.9, 'shutdown', 5, 'haute')",
        run=simulation_id, incident=incident_id,
    )

    assert historical_snapshot(empty_url) == before


def test_downgrade_simulation_revision_on_a_fresh_empty_database(empty_url):
    assert tables(empty_url) == set()
    upgrade(empty_url, "0001")
    assert run(empty_url, "SELECT version_num FROM alembic_version") == "0001"
    upgrade(empty_url, "0002")
    assert run(empty_url, "SELECT version_num FROM alembic_version") == "0002"

    downgrade(empty_url, "0001")
    assert tables(empty_url) == BASE_TABLES | {"alembic_version"}
    assert run(empty_url, "SELECT version_num FROM alembic_version") == "0001"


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
