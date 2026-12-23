"""Persistence, control and read operations for isolated historical replay runs."""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.api.queries import SimulationEventQuery, SimulationIncidentQuery
from backend.app.db.models import (
    Building, HourlyReading, PipelineRun, SimulationEvent, SimulationIncident, SimulationRun,
    SimulationRunBuilding, SimulationScore, SimulationSkip,
)
from backend.app.services.errors import (
    ConflictError, NotFoundError, UnprocessableError,
)
from backend.app.services.replay_lock import require_replay_worker

TERMINAL_STATES = {"completed", "failed", "stopped"}


def _get_run(session: Session, simulation_id: int, *, for_update: bool = False) -> SimulationRun:
    statement = select(SimulationRun).where(SimulationRun.id == simulation_id)
    if for_update:
        statement = statement.with_for_update()
    run = session.scalar(statement)
    if run is None:
        raise NotFoundError(f"Simulation {simulation_id} not found.")
    return run


def _progress_percent(run: SimulationRun) -> float:
    if not run.total_measurements:
        return 0.0
    return round(100 * run.processed_measurements / run.total_measurements, 2)


def _simulation_out(run: SimulationRun, building_ids: list[int]) -> dict:
    return {
        "id": run.id,
        "source_run_id": run.source_run_id,
        "period_start": run.period_start,
        "period_end": run.period_end,
        "building_ids": building_ids,
        "speed": run.speed,
        "state": run.state,
        "last_processed_ts": run.last_processed_ts,
        "total_measurements": run.total_measurements,
        "processed_measurements": run.processed_measurements,
        "scored_measurements": run.scored_measurements,
        "skipped_measurements": run.skipped_measurements,
        "anomaly_count": run.anomaly_count,
        "incident_count": run.incident_count,
        "progress_percent": _progress_percent(run),
        "created_at": run.created_at,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "error_code": run.error_code,
        "error_message": run.error_message,
    }


def _building_ids(session: Session, simulation_id: int) -> list[int]:
    return list(session.scalars(
        select(SimulationRunBuilding.building_id)
        .where(SimulationRunBuilding.simulation_run_id == simulation_id)
        .order_by(SimulationRunBuilding.building_id)
    ))


def _output(session: Session, run: SimulationRun) -> dict:
    return _simulation_out(run, _building_ids(session, run.id))


def create_simulation(
    session: Session,
    source_run_id: int,
    period_start: datetime,
    period_end: datetime,
    building_ids: list[int],
    speed: int,
) -> dict:
    source_run = session.get(PipelineRun, source_run_id)
    if source_run is None:
        raise NotFoundError(f"Pipeline run {source_run_id} not found.")

    requested_ids = set(building_ids)
    existing_ids = set(session.scalars(
        select(Building.building_id).where(Building.building_id.in_(requested_ids))
    ))
    unknown_ids = sorted(requested_ids - existing_ids)
    if unknown_ids:
        raise UnprocessableError(f"Unknown building IDs: {unknown_ids}.", field="building_ids")

    reading_counts = dict(session.execute(
        select(HourlyReading.building_id, func.count())
        .where(
            HourlyReading.run_id == source_run_id,
            HourlyReading.building_id.in_(requested_ids),
            HourlyReading.ts >= period_start,
            HourlyReading.ts <= period_end,
        )
        .group_by(HourlyReading.building_id)
    ).all())
    missing_ids = sorted(requested_ids - reading_counts.keys())
    if missing_ids:
        raise UnprocessableError(
            f"No source readings in the selected period for building IDs: {missing_ids}.",
            field="building_ids",
        )

    run = SimulationRun(
        source_run_id=source_run_id,
        period_start=period_start,
        period_end=period_end,
        speed=speed,
        total_measurements=sum(reading_counts.values()),
    )
    session.add(run)
    session.flush()
    session.add_all(
        SimulationRunBuilding(simulation_run_id=run.id, building_id=building_id)
        for building_id in sorted(requested_ids)
    )
    session.commit()
    session.refresh(run)
    return _output(session, run)


def list_simulations(session: Session, page: int, page_size: int) -> dict:
    total = session.scalar(select(func.count()).select_from(SimulationRun)) or 0
    runs = list(session.scalars(
        select(SimulationRun)
        .order_by(SimulationRun.created_at.desc(), SimulationRun.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ))
    if not runs:
        return {"items": [], "total": total, "page": page, "page_size": page_size}

    building_ids_by_run: dict[int, list[int]] = {run.id: [] for run in runs}
    for run_id, building_id in session.execute(
        select(SimulationRunBuilding.simulation_run_id, SimulationRunBuilding.building_id)
        .where(SimulationRunBuilding.simulation_run_id.in_(building_ids_by_run))
        .order_by(SimulationRunBuilding.building_id)
    ):
        building_ids_by_run[run_id].append(building_id)

    return {
        "items": [_simulation_out(run, building_ids_by_run[run.id]) for run in runs],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def get_simulation(session: Session, simulation_id: int) -> dict:
    return _output(session, _get_run(session, simulation_id))


def _expect_state(run: SimulationRun, expected: str, action: str) -> None:
    if run.state != expected:
        raise ConflictError(f"Cannot {action} a simulation in state '{run.state}'.")


def _assert_no_other_running_run(session: Session, simulation_id: int) -> None:
    active_run_id = session.scalar(
        select(SimulationRun.id)
        .where(SimulationRun.state == "running", SimulationRun.id != simulation_id)
        .limit(1)
    )
    if active_run_id is not None:
        raise ConflictError(f"Simulation {active_run_id} is already running.")


def _activate_run(session: Session, run: SimulationRun, *, first_start: bool) -> dict:
    _assert_no_other_running_run(session, run.id)
    require_replay_worker(session)
    run.state = "running"
    if first_start:
        run.started_at = datetime.now(timezone.utc)
    run.finished_at = None
    run.error_code = None
    run.error_message = None
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        constraint_name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint_name == "uq_simulation_runs_single_running":
            raise ConflictError("Another simulation is already running.") from exc
        raise
    session.refresh(run)
    return _output(session, run)


def start_simulation(session: Session, simulation_id: int) -> dict:
    run = _get_run(session, simulation_id, for_update=True)
    _expect_state(run, "idle", "start")
    return _activate_run(session, run, first_start=True)


def pause_simulation(session: Session, simulation_id: int) -> dict:
    run = _get_run(session, simulation_id, for_update=True)
    _expect_state(run, "running", "pause")
    run.state = "paused"
    session.commit()
    session.refresh(run)
    return _output(session, run)


def resume_simulation(session: Session, simulation_id: int) -> dict:
    run = _get_run(session, simulation_id, for_update=True)
    _expect_state(run, "paused", "resume")
    return _activate_run(session, run, first_start=False)


def stop_simulation(session: Session, simulation_id: int) -> dict:
    run = _get_run(session, simulation_id, for_update=True)
    if run.state == "stopped":
        return _output(session, run)
    if run.state in TERMINAL_STATES:
        raise ConflictError(f"Cannot stop a simulation in state '{run.state}'.")
    if run.state not in {"idle", "paused", "running"}:
        raise ConflictError(f"Cannot stop a simulation in state '{run.state}'.")

    run.state = "stopped"
    run.finished_at = datetime.now(timezone.utc)
    session.commit()
    session.refresh(run)
    return _output(session, run)


def update_speed(session: Session, simulation_id: int, speed: int) -> dict:
    run = _get_run(session, simulation_id, for_update=True)
    if run.state not in {"idle", "paused"}:
        raise ConflictError(f"Cannot change speed for a simulation in state '{run.state}'.")
    run.speed = speed
    session.commit()
    session.refresh(run)
    return _output(session, run)


def simulation_results(session: Session, simulation_id: int) -> dict:
    run = _get_run(session, simulation_id)

    def count_rows(model) -> int:
        return session.scalar(
            select(func.count()).select_from(model).where(model.simulation_run_id == simulation_id)
        ) or 0

    return {
        "simulation_run_id": run.id,
        "state": run.state,
        "total_measurements": run.total_measurements,
        "processed_measurements": run.processed_measurements,
        "scored_measurements": run.scored_measurements,
        "skipped_measurements": run.skipped_measurements,
        "anomaly_count": run.anomaly_count,
        "incident_count": run.incident_count,
        "scores_count": count_rows(SimulationScore),
        "events_count": count_rows(SimulationEvent),
        "incidents_count": count_rows(SimulationIncident),
        "progress_percent": _progress_percent(run),
    }


def simulation_events(session: Session, simulation_id: int, q: SimulationEventQuery) -> dict:
    _get_run(session, simulation_id)
    filters = [SimulationEvent.simulation_run_id == simulation_id]
    if q.priority:
        filters.append(SimulationEvent.priority.in_(q.priority))
    if q.building_id is not None:
        filters.append(SimulationEvent.building_id == q.building_id)
    if q.site_id is not None:
        filters.append(SimulationEvent.site_id == q.site_id)
    if q.incident_id is not None:
        filters.append(SimulationEvent.incident_id == q.incident_id)
    if q.category is not None:
        filters.append(SimulationEvent.category == q.category)
    if q.min_score is not None:
        filters.append(SimulationEvent.max_score >= q.min_score)
    if q.is_partial is not None:
        filters.append(SimulationEvent.is_partial.is_(q.is_partial))
    if q.start_from is not None:
        filters.append(SimulationEvent.period_start >= q.start_from)
    if q.start_to is not None:
        filters.append(SimulationEvent.period_start <= q.start_to)

    sort_columns = {
        "priority": (SimulationEvent.priority_points, SimulationEvent.max_score),
        "start": (SimulationEvent.period_start, SimulationEvent.building_id),
        "max_score": (SimulationEvent.max_score, SimulationEvent.period_start),
        "duration_hours": (SimulationEvent.duration_hours, SimulationEvent.period_start),
    }[q.sort_by]
    ordering = [
        column.desc() if q.order == "desc" else column.asc()
        for column in sort_columns
    ]
    ordering.append(SimulationEvent.id.asc())
    total = session.scalar(
        select(func.count()).select_from(SimulationEvent).where(*filters)
    ) or 0
    items = list(session.scalars(
        select(SimulationEvent)
        .where(*filters)
        .order_by(*ordering)
        .offset((q.page - 1) * q.page_size)
        .limit(q.page_size)
    ))
    return {"items": items, "total": total, "page": q.page, "page_size": q.page_size}


def simulation_incidents(session: Session, simulation_id: int, q: SimulationIncidentQuery) -> dict:
    _get_run(session, simulation_id)
    filters = [SimulationIncident.simulation_run_id == simulation_id]
    if q.priority:
        filters.append(SimulationIncident.priority.in_(q.priority))
    if q.site_id is not None:
        filters.append(SimulationIncident.site_id == q.site_id)
    if q.min_buildings is not None:
        filters.append(SimulationIncident.n_buildings >= q.min_buildings)
    if q.min_score is not None:
        filters.append(SimulationIncident.max_score >= q.min_score)
    if q.is_partial is not None:
        filters.append(SimulationIncident.is_partial.is_(q.is_partial))
    if q.start_from is not None:
        filters.append(SimulationIncident.period_start >= q.start_from)
    if q.start_to is not None:
        filters.append(SimulationIncident.period_start <= q.start_to)

    sort_columns = {
        "priority": (SimulationIncident.priority_points, SimulationIncident.n_buildings),
        "start": (SimulationIncident.period_start, SimulationIncident.site_id),
        "n_buildings": (SimulationIncident.n_buildings, SimulationIncident.period_start),
        "duration_hours": (SimulationIncident.duration_hours, SimulationIncident.period_start),
    }[q.sort_by]
    ordering = [
        column.desc() if q.order == "desc" else column.asc()
        for column in sort_columns
    ]
    ordering.append(SimulationIncident.id.asc())
    total = session.scalar(
        select(func.count()).select_from(SimulationIncident).where(*filters)
    ) or 0
    items = list(session.scalars(
        select(SimulationIncident)
        .where(*filters)
        .order_by(*ordering)
        .offset((q.page - 1) * q.page_size)
        .limit(q.page_size)
    ))
    return {"items": items, "total": total, "page": q.page, "page_size": q.page_size}


def simulation_skips(session: Session, simulation_id: int, page: int, page_size: int) -> dict:
    _get_run(session, simulation_id)
    filters = SimulationSkip.simulation_run_id == simulation_id
    total = session.scalar(
        select(func.count()).select_from(SimulationSkip).where(filters)
    ) or 0
    items = list(session.scalars(
        select(SimulationSkip)
        .where(filters)
        .order_by(SimulationSkip.ts, SimulationSkip.building_id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ))
    return {
        "items": [
            {
                "simulation_run_id": item.simulation_run_id,
                "building_id": item.building_id,
                "ts": item.ts,
                "invalid_features": item.invalid_features,
            }
            for item in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
