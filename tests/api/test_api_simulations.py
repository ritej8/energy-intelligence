from datetime import datetime
from threading import Event, Thread
from time import monotonic, sleep

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.app.db.models import (
    HourlyReading, PipelineRun, SimulationEvent, SimulationIncident, SimulationRun, SimulationScore, SimulationSkip,
)
from backend.app.services import simulations
from backend.app.services.replay_worker import IDLE_POLL_SECONDS, ReplayWorker
from backend.app.services.simulation_aggregation import persist_simulation_aggregates
from backend.app.services.simulation_model import MODEL_PATH, load_simulation_model

API = "/api/v1"


def worker_is_ready(session):
    assert session is not None


def create_request(engine, **overrides):
    with Session(engine) as session:
        source_run_id = session.scalar(select(PipelineRun.id).where(PipelineRun.is_active))
    payload = {
        "source_run_id": source_run_id,
        "period_start": "2016-02-01T00:00:00",
        "period_end": "2016-02-01T23:00:00",
        "building_ids": [101, 102],
        "speed": 1,
    }
    payload.update(overrides)
    return payload


def test_create_and_read_simulation_without_changing_historical_readings(client, engine):
    with Session(engine) as session:
        before = session.scalar(select(func.count()).select_from(HourlyReading))

    response = client.post(f"{API}/simulations", json=create_request(engine))
    assert response.status_code == 201
    simulation = response.json()
    assert simulation["state"] == "idle"
    assert simulation["building_ids"] == [101, 102]
    assert simulation["total_measurements"] == 48
    assert simulation["processed_measurements"] == 0
    assert simulation["progress_percent"] == 0

    listed = client.get(f"{API}/simulations").json()
    assert listed["total"] >= 1
    assert simulation["id"] in {item["id"] for item in listed["items"]}
    assert client.get(f"{API}/simulations/{simulation['id']}").json() == simulation

    with Session(engine) as session:
        after = session.scalar(select(func.count()).select_from(HourlyReading))
    assert after == before


def test_simulation_creation_validates_period_buildings_and_source(client, engine):
    payload = create_request(engine)
    assert client.post(f"{API}/simulations", json={**payload, "period_start": "2016-02-01T00:00:00Z"}).status_code == 422
    assert client.post(f"{API}/simulations", json={**payload, "period_start": "2016-02-02T00:00:00"}).status_code == 422
    assert client.post(f"{API}/simulations", json={**payload, "building_ids": [101, 101]}).status_code == 422
    assert client.post(f"{API}/simulations", json={**payload, "building_ids": [999]}).status_code == 422
    assert client.post(f"{API}/simulations", json={**payload, "source_run_id": 999999}).status_code == 404
    assert client.get(f"{API}/simulations/999999").status_code == 404


def test_start_and_resume_report_engine_unavailable_without_changing_state(client, engine):
    created = client.post(f"{API}/simulations", json=create_request(engine)).json()
    start = client.post(f"{API}/simulations/{created['id']}/start")
    assert start.status_code == 503
    assert start.json()["code"] == "replay_engine_unavailable"
    assert client.get(f"{API}/simulations/{created['id']}").json()["state"] == "idle"

    with Session(engine) as session:
        session.execute(
            text("UPDATE simulation_runs SET state = 'paused' WHERE id = :id"),
            {"id": created["id"]},
        )
        session.commit()
    resume = client.post(f"{API}/simulations/{created['id']}/resume")
    assert resume.status_code == 503
    assert resume.json()["code"] == "replay_engine_unavailable"
    assert client.get(f"{API}/simulations/{created['id']}").json()["state"] == "paused"


def test_speed_pause_stop_and_results_endpoints(client, engine):
    created = client.post(f"{API}/simulations", json=create_request(engine)).json()
    simulation_id = created["id"]
    assert client.post(f"{API}/simulations/{simulation_id}/speed", json={"speed": 3}).status_code == 422
    changed = client.post(f"{API}/simulations/{simulation_id}/speed", json={"speed": 10})
    assert changed.status_code == 200 and changed.json()["speed"] == 10
    assert client.post(f"{API}/simulations/{simulation_id}/pause").status_code == 409

    stopped = client.post(f"{API}/simulations/{simulation_id}/stop")
    assert stopped.status_code == 200 and stopped.json()["state"] == "stopped"
    assert client.post(f"{API}/simulations/{simulation_id}/speed", json={"speed": 5}).status_code == 409

    results = client.get(f"{API}/simulations/{simulation_id}/results").json()
    assert results["total_measurements"] == 48
    assert results["progress_percent"] == 0
    assert results["scores_count"] == results["events_count"] == results["incidents_count"] == 0
    assert client.get(f"{API}/simulations/{simulation_id}/events").json()["total"] == 0


def test_simulation_controls_follow_persisted_worker_transitions(client, engine, monkeypatch):
    monkeypatch.setattr(simulations, "require_replay_worker", worker_is_ready)
    created = client.post(f"{API}/simulations", json=create_request(engine)).json()
    simulation_id = created["id"]

    started = client.post(f"{API}/simulations/{simulation_id}/start")
    assert started.status_code == 200
    assert started.json()["state"] == "running"
    started_at = started.json()["started_at"]
    assert started_at is not None

    paused = client.post(f"{API}/simulations/{simulation_id}/pause")
    assert paused.status_code == 200 and paused.json()["state"] == "paused"
    assert client.post(f"{API}/simulations/{simulation_id}/speed", json={"speed": 5}).json()["speed"] == 5

    resumed = client.post(f"{API}/simulations/{simulation_id}/resume")
    assert resumed.status_code == 200 and resumed.json()["state"] == "running"
    assert resumed.json()["started_at"] == started_at
    assert client.post(f"{API}/simulations/{simulation_id}/speed", json={"speed": 10}).status_code == 409

    stopped = client.post(f"{API}/simulations/{simulation_id}/stop")
    assert stopped.status_code == 200 and stopped.json()["state"] == "stopped"
    assert client.post(f"{API}/simulations/{simulation_id}/stop").json()["state"] == "stopped"


def test_only_one_simulation_can_be_running(client, engine, monkeypatch):
    monkeypatch.setattr(simulations, "require_replay_worker", worker_is_ready)
    first = client.post(f"{API}/simulations", json=create_request(engine)).json()
    second = client.post(f"{API}/simulations", json=create_request(engine)).json()

    assert client.post(f"{API}/simulations/{first['id']}/start").status_code == 200
    conflict = client.post(f"{API}/simulations/{second['id']}/start")
    assert conflict.status_code == 409
    assert client.get(f"{API}/simulations/{second['id']}").json()["state"] == "idle"
    assert client.post(f"{API}/simulations/{first['id']}/stop").json()["state"] == "stopped"


def test_real_worker_observes_start_pause_resume_and_stop(client, engine):
    if not MODEL_PATH.is_file():
        pytest.skip(f"Trained model artifact is not present at {MODEL_PATH}.")

    model = load_simulation_model()
    shutdown = Event()
    idle_after_pause = Event()
    worker_errors = []

    class StopWorker(Exception):
        pass

    def worker_sleep(seconds):
        if seconds == IDLE_POLL_SECONDS:
            with Session(engine) as session:
                state = session.scalar(
                    select(SimulationRun.state).where(SimulationRun.id == simulation_id)
                )
            if state == "paused":
                idle_after_pause.set()
        if shutdown.wait(seconds):
            raise StopWorker()

    def run_worker():
        try:
            ReplayWorker(engine, model, sleep=worker_sleep).run_forever()
        except StopWorker:
            pass
        except Exception as exc:
            worker_errors.append(exc)

    with Session(engine) as session:
        historical_count_before = session.scalar(select(func.count()).select_from(HourlyReading))

    created = client.post(f"{API}/simulations", json=create_request(engine)).json()
    simulation_id = created["id"]
    worker_thread = Thread(target=run_worker, daemon=True)
    worker_thread.start()

    try:
        start_deadline = monotonic() + 15
        started = None
        while monotonic() < start_deadline:
            response = client.post(f"{API}/simulations/{simulation_id}/start")
            if response.status_code == 200:
                started = response.json()
                break
            assert response.status_code == 503
            assert response.json()["code"] == "replay_engine_unavailable"
            sleep(0.05)
        assert started is not None
        assert started["state"] == "running"

        progress_deadline = monotonic() + 15
        detail = client.get(f"{API}/simulations/{simulation_id}").json()
        while detail["processed_measurements"] == 0 and monotonic() < progress_deadline:
            assert detail["state"] == "running", detail
            sleep(0.05)
            detail = client.get(f"{API}/simulations/{simulation_id}").json()
        assert detail["processed_measurements"] > 0

        idle_after_pause.clear()
        paused = client.post(f"{API}/simulations/{simulation_id}/pause")
        assert paused.status_code == 200 and paused.json()["state"] == "paused"
        paused_run = paused.json()
        paused_cursor = paused_run["last_processed_ts"]
        assert idle_after_pause.wait(timeout=5), "Worker did not observe the paused state."
        assert client.get(f"{API}/simulations/{simulation_id}").json()["last_processed_ts"] == paused_cursor

        speed = client.post(f"{API}/simulations/{simulation_id}/speed", json={"speed": 5})
        assert speed.status_code == 200 and speed.json()["speed"] == 5
        resumed = client.post(f"{API}/simulations/{simulation_id}/resume")
        assert resumed.status_code == 200 and resumed.json()["state"] == "running"

        progress_deadline = monotonic() + 15
        detail = client.get(f"{API}/simulations/{simulation_id}").json()
        while detail["processed_measurements"] <= paused_run["processed_measurements"] and monotonic() < progress_deadline:
            assert detail["state"] == "running", detail
            sleep(0.05)
            detail = client.get(f"{API}/simulations/{simulation_id}").json()
        assert detail["processed_measurements"] > paused_run["processed_measurements"]

        stopped = client.post(f"{API}/simulations/{simulation_id}/stop")
        assert stopped.status_code == 200 and stopped.json()["state"] == "stopped"
        results = client.get(f"{API}/simulations/{simulation_id}/results").json()
        skips = client.get(f"{API}/simulations/{simulation_id}/skips?page_size=200").json()
        assert results["processed_measurements"] == results["scores_count"] + results["skipped_measurements"]
        assert skips["total"] == results["skipped_measurements"]
    finally:
        shutdown.set()
        worker_thread.join(timeout=15)

    assert not worker_thread.is_alive(), "Replay worker did not stop after the test."
    assert not worker_errors, worker_errors
    with Session(engine) as session:
        historical_count_after = session.scalar(select(func.count()).select_from(HourlyReading))
    assert historical_count_after == historical_count_before


def test_simulation_skips_are_paginated_and_isolated(client, engine):
    created = client.post(f"{API}/simulations", json=create_request(engine)).json()
    other = client.post(f"{API}/simulations", json=create_request(engine)).json()
    with Session(engine) as session:
        session.add(SimulationSkip(
            simulation_run_id=created["id"],
            building_id=101,
            ts=datetime(2016, 2, 1, 3),
            invalid_features=["ratio", "lag_24"],
        ))
        session.add(SimulationSkip(
            simulation_run_id=other["id"],
            building_id=101,
            ts=datetime(2016, 2, 1, 2),
            invalid_features=["lag_1"],
        ))
        session.commit()

    response = client.get(f"{API}/simulations/{created['id']}/skips?page=1&page_size=1")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["building_id"] == 101
    assert body["items"][0]["invalid_features"] == ["ratio", "lag_24"]


def test_simulation_event_results_are_read_from_isolated_tables(client, engine):
    created = client.post(f"{API}/simulations", json=create_request(engine)).json()
    with Session(engine, expire_on_commit=False) as session:
        session.add(SimulationEvent(
            simulation_run_id=created["id"],
            building_id=101,
            site_id=1,
            period_start=datetime(2016, 2, 1, 4),
            period_end=datetime(2016, 2, 1, 5),
            peak_time=datetime(2016, 2, 1, 4),
            duration_hours=2,
            scored_hours=2,
            missing_hours=0,
            anomalous_hours=2,
            seed_hours=1,
            max_score=0.99,
            mean_score=0.95,
            category="shutdown",
            priority_points=5,
            priority="haute",
        ))
        session.commit()

    response = client.get(f"{API}/simulations/{created['id']}/events")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["period_start"] == "2016-02-01T04:00:00"
    assert body["items"][0]["period_end"] == "2016-02-01T05:00:00"
    assert client.get(f"{API}/simulations/{created['id']}/results").json()["events_count"] == 1


def test_simulation_event_filters_pagination_and_isolation(client, engine):
    created = client.post(f"{API}/simulations", json=create_request(engine)).json()
    other = client.post(f"{API}/simulations", json=create_request(engine)).json()
    with Session(engine) as session:
        for simulation_id, building_id, hour, category, priority, score, partial in (
            (created["id"], 101, 4, "shutdown", "haute", 0.99, True),
            (created["id"], 102, 8, "drift", "moyenne", 0.75, False),
            (other["id"], 101, 4, "shutdown", "haute", 0.99, True),
        ):
            session.add(SimulationEvent(
                simulation_run_id=simulation_id,
                building_id=building_id,
                site_id=1,
                period_start=datetime(2016, 2, 1, hour),
                period_end=datetime(2016, 2, 1, hour + 1),
                peak_time=datetime(2016, 2, 1, hour),
                duration_hours=1,
                scored_hours=1,
                missing_hours=0,
                anomalous_hours=1,
                seed_hours=1,
                max_score=score,
                mean_score=score,
                category=category,
                priority_points=5 if priority == "haute" else 2,
                priority=priority,
                is_partial=partial,
            ))
        session.commit()

    simulation_id = created["id"]
    response = client.get(
        f"{API}/simulations/{simulation_id}/events",
        params={
            "priority": "haute",
            "category": "shutdown",
            "min_score": 0.9,
            "is_partial": "true",
            "start_from": "2016-02-01T04:00:00",
            "start_to": "2016-02-01T04:00:00",
            "page_size": 1,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["category"] == "shutdown"
    assert body["items"][0]["is_partial"] is True
    assert body["items"][0]["priority"] == "haute"

    page_two = client.get(
        f"{API}/simulations/{simulation_id}/events",
        params={"page": 2, "page_size": 1, "sort_by": "start", "order": "asc"},
    ).json()
    assert page_two["total"] == 2
    assert page_two["page"] == 2
    assert page_two["items"][0]["category"] == "drift"
    priority_first = client.get(
        f"{API}/simulations/{simulation_id}/events",
        params={"page_size": 1, "sort_by": "priority", "order": "desc"},
    ).json()
    assert priority_first["items"][0]["category"] == "shutdown"
    assert client.get(f"{API}/simulations/{other['id']}/events").json()["total"] == 1

    assert client.get(f"{API}/simulations/{simulation_id}/events?prioroty=haute").status_code == 422
    assert client.get(f"{API}/simulations/{simulation_id}/events?priority=urgent").status_code == 422
    assert client.get(
        f"{API}/simulations/{simulation_id}/events?start_from=2016-02-02T00:00:00&start_to=2016-02-01T00:00:00"
    ).status_code == 422
    assert client.get(f"{API}/simulations/999999/events").status_code == 404


def test_simulation_incident_filters_pagination_and_isolation(client, engine):
    created = client.post(f"{API}/simulations", json=create_request(engine)).json()
    other = client.post(f"{API}/simulations", json=create_request(engine)).json()
    with Session(engine) as session:
        for simulation_id, site_id, hour, n_buildings, priority, score, partial in (
            (created["id"], 1, 4, 3, "haute", 0.99, True),
            (created["id"], 2, 8, 1, "moyenne", 0.75, False),
            (other["id"], 1, 4, 4, "haute", 0.99, True),
        ):
            session.add(SimulationIncident(
                simulation_run_id=simulation_id,
                site_id=site_id,
                period_start=datetime(2016, 2, 1, hour),
                period_end=datetime(2016, 2, 1, hour + 1),
                duration_hours=1,
                n_events=2,
                n_buildings=n_buildings,
                total_event_hours=2,
                max_score=score,
                priority_points=5 if priority == "haute" else 2,
                priority=priority,
                is_partial=partial,
            ))
        session.commit()

    simulation_id = created["id"]
    response = client.get(
        f"{API}/simulations/{simulation_id}/incidents",
        params={
            "priority": "haute",
            "site_id": 1,
            "min_buildings": 2,
            "min_score": 0.9,
            "is_partial": "true",
            "start_from": "2016-02-01T04:00:00",
            "start_to": "2016-02-01T04:00:00",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["site_id"] == 1
    assert body["items"][0]["n_buildings"] == 3
    assert body["items"][0]["is_partial"] is True
    assert body["items"][0]["priority"] == "haute"

    page_two = client.get(
        f"{API}/simulations/{simulation_id}/incidents",
        params={"page": 2, "page_size": 1, "sort_by": "start", "order": "asc"},
    ).json()
    assert page_two["total"] == 2
    assert page_two["page"] == 2
    assert page_two["items"][0]["site_id"] == 2
    priority_first = client.get(
        f"{API}/simulations/{simulation_id}/incidents",
        params={"page_size": 1, "sort_by": "priority", "order": "desc"},
    ).json()
    assert priority_first["items"][0]["site_id"] == 1
    assert client.get(f"{API}/simulations/{other['id']}/incidents").json()["total"] == 1

    assert client.get(f"{API}/simulations/{simulation_id}/incidents?prority=haute").status_code == 422
    assert client.get(f"{API}/simulations/999999/incidents").status_code == 404


def test_completed_simulation_scores_are_aggregated_and_isolated(client, engine):
    created = client.post(f"{API}/simulations", json=create_request(engine)).json()
    other = client.post(f"{API}/simulations", json=create_request(engine)).json()
    simulation_id = created["id"]

    with Session(engine) as session:
        before = session.scalar(select(func.count()).select_from(HourlyReading))
        run = session.get(SimulationRun, simulation_id)
        assert run is not None
        session.add_all(
            SimulationScore(
                simulation_run_id=simulation_id,
                building_id=building_id,
                ts=datetime(2016, 2, 1, hour),
                score=0.99,
            )
            for building_id, hour in ((101, 4), (101, 5), (101, 6), (102, 5), (102, 6))
        )
        session.flush()
        event_count, incident_count = persist_simulation_aggregates(
            session,
            run,
            threshold=0.9,
        )
        session.commit()

    assert event_count == 2
    assert incident_count == 1
    events = client.get(f"{API}/simulations/{simulation_id}/events").json()
    assert events["total"] == 2
    assert {item["building_id"] for item in events["items"]} == {101, 102}
    assert all(item["incident_id"] is not None for item in events["items"])

    results = client.get(f"{API}/simulations/{simulation_id}/results").json()
    assert results["events_count"] == 2
    assert results["incidents_count"] == 1
    assert results["incident_count"] == 1
    assert client.get(f"{API}/simulations/{other['id']}/events").json()["total"] == 0
    assert client.get(f"{API}/simulations/{other['id']}/results").json()["incidents_count"] == 0

    with Session(engine) as session:
        after = session.scalar(select(func.count()).select_from(HourlyReading))
    assert after == before


def test_real_worker_finalizes_aggregates_on_completion(client, engine):
    if not MODEL_PATH.is_file():
        pytest.skip(f"Trained model artifact is not present at {MODEL_PATH}.")

    model = load_simulation_model()
    shutdown = Event()
    worker_errors = []

    class StopWorker(Exception):
        pass

    def worker_sleep(seconds):
        if shutdown.wait(seconds):
            raise StopWorker()

    def run_worker():
        try:
            ReplayWorker(engine, model, sleep=worker_sleep).run_forever()
        except StopWorker:
            pass
        except Exception as exc:
            worker_errors.append(exc)

    with Session(engine) as session:
        historical_count_before = session.scalar(select(func.count()).select_from(HourlyReading))

    created = client.post(
        f"{API}/simulations",
        json=create_request(
            engine,
            period_start="2016-02-15T00:00:00",
            period_end="2016-02-15T01:00:00",
            speed=60,
        ),
    ).json()
    simulation_id = created["id"]
    worker_thread = Thread(target=run_worker, daemon=True)
    worker_thread.start()

    try:
        start_deadline = monotonic() + 15
        started = None
        while monotonic() < start_deadline:
            response = client.post(f"{API}/simulations/{simulation_id}/start")
            if response.status_code == 200:
                started = response.json()
                break
            assert response.status_code == 503
            assert response.json()["code"] == "replay_engine_unavailable"
            sleep(0.05)
        assert started is not None

        completion_deadline = monotonic() + 15
        detail = client.get(f"{API}/simulations/{simulation_id}").json()
        while detail["state"] == "running" and monotonic() < completion_deadline:
            sleep(0.05)
            detail = client.get(f"{API}/simulations/{simulation_id}").json()
        assert detail["state"] == "completed", detail
        assert detail["processed_measurements"] == 4
        results = client.get(f"{API}/simulations/{simulation_id}/results").json()
        assert results["scores_count"] + results["skipped_measurements"] == 4
        events = client.get(f"{API}/simulations/{simulation_id}/events").json()
        assert events["total"] == results["events_count"]
        assert results["incidents_count"] == detail["incident_count"]
    finally:
        shutdown.set()
        worker_thread.join(timeout=15)

    assert not worker_thread.is_alive(), "Replay worker did not stop after the test."
    assert not worker_errors, worker_errors
    with Session(engine) as session:
        historical_count_after = session.scalar(select(func.count()).select_from(HourlyReading))
    assert historical_count_after == historical_count_before
