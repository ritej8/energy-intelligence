from datetime import datetime

import pytest

from backend.app.db.models import SimulationRun
from backend.app.services import simulations
from backend.app.services.errors import ConflictError, ReplayEngineUnavailableError
from backend.app.services.replay_lock import require_replay_worker


class ControlSession:
    def __init__(self, active_run_id=None):
        self.active_run_id = active_run_id
        self.commits = 0
        self.rollbacks = 0

    def scalar(self, _statement):
        assert _statement is not None
        return self.active_run_id

    def commit(self):
        self.commits += 1

    def refresh(self, _instance):
        assert _instance is not None
        return None

    def rollback(self):
        self.rollbacks += 1


class LockResult:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class LockSession:
    def __init__(self, worker_available):
        self.worker_available = worker_available
        self.statement = None
        self.parameters = None

    def execute(self, statement, parameters):
        self.statement = str(statement)
        self.parameters = parameters
        return LockResult(self.worker_available)


def simulation_run(state="idle"):
    return SimulationRun(
        id=1,
        source_run_id=1,
        period_start=datetime(2016, 1, 1),
        period_end=datetime(2016, 1, 2),
        state=state,
        speed=1,
    )


def configure_service(monkeypatch, run):
    def get_run(session, simulation_id, **kwargs):
        assert session is not None and simulation_id == run.id and kwargs["for_update"]
        return run

    def output(session, selected):
        assert session is not None
        return {"id": selected.id, "state": selected.state}

    def worker_is_ready(session):
        assert session is not None

    monkeypatch.setattr(simulations, "_get_run", get_run)
    monkeypatch.setattr(simulations, "_output", output)
    monkeypatch.setattr(simulations, "require_replay_worker", worker_is_ready)


def test_control_transitions_persist_and_resume_preserves_original_start(monkeypatch):
    run = simulation_run()
    session = ControlSession()
    configure_service(monkeypatch, run)

    started = simulations.start_simulation(session, run.id)
    original_started_at = run.started_at
    assert started["state"] == "running"
    assert original_started_at is not None

    assert simulations.pause_simulation(session, run.id)["state"] == "paused"
    run.speed = 5
    assert simulations.resume_simulation(session, run.id)["state"] == "running"
    assert run.started_at == original_started_at
    assert run.speed == 5

    assert simulations.stop_simulation(session, run.id)["state"] == "stopped"
    assert simulations.stop_simulation(session, run.id)["state"] == "stopped"
    assert session.commits == 4


def test_start_refuses_another_running_simulation_without_mutating_the_run(monkeypatch):
    run = simulation_run()
    session = ControlSession(active_run_id=2)
    configure_service(monkeypatch, run)

    with pytest.raises(ConflictError, match="already running"):
        simulations.start_simulation(session, run.id)

    assert run.state == "idle"
    assert session.commits == 0


def test_start_does_not_change_state_when_worker_is_unavailable(monkeypatch):
    run = simulation_run()
    session = ControlSession()
    configure_service(monkeypatch, run)

    def unavailable(_session):
        assert _session is not None
        raise ReplayEngineUnavailableError()

    monkeypatch.setattr(simulations, "require_replay_worker", unavailable)

    with pytest.raises(ReplayEngineUnavailableError):
        simulations.start_simulation(session, run.id)

    assert run.state == "idle"
    assert session.commits == 0


def test_worker_availability_uses_the_named_worker_advisory_lock():
    session = LockSession(worker_available=True)

    require_replay_worker(session)

    assert "pg_stat_activity" in session.statement
    assert "pg_locks" in session.statement
    assert session.parameters["application_name"] == "energyguard-replay-worker"


def test_worker_unavailability_is_reported():
    with pytest.raises(ReplayEngineUnavailableError):
        require_replay_worker(LockSession(worker_available=False))
