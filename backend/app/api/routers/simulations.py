from typing import Annotated

from fastapi import APIRouter, Path, Query, status

from backend.app.api.deps import SessionDep
from backend.app.api.errors import ERROR_RESPONSES
from backend.app.api.queries import SimulationEventQuery, SimulationIncidentQuery
from backend.app.api.schemas import (
    Page, SimulationCreate, SimulationEventOut, SimulationIncidentOut, SimulationOut, SimulationResults,
    SimulationSkipOut, SimulationSpeedUpdate,
)
from backend.app.services import simulations

router = APIRouter(tags=["simulations"], responses=ERROR_RESPONSES)


@router.post("/simulations", response_model=SimulationOut, status_code=status.HTTP_201_CREATED)
def create_simulation(body: SimulationCreate, session: SessionDep):
    """Create an isolated replay configuration; period bounds must align to whole hours."""
    return simulations.create_simulation(
        session,
        source_run_id=body.source_run_id,
        period_start=body.period_start,
        period_end=body.period_end,
        building_ids=body.building_ids,
        speed=body.speed,
    )


@router.get("/simulations", response_model=Page[SimulationOut])
def list_simulations(
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
):
    """List replay runs, newest first."""
    return simulations.list_simulations(session, page, page_size)


@router.get("/simulations/{simulation_id}", response_model=SimulationOut)
def get_simulation(simulation_id: Annotated[int, Path(ge=1)], session: SessionDep):
    """Current configuration, state and progress for one replay."""
    return simulations.get_simulation(session, simulation_id)


@router.post("/simulations/{simulation_id}/start", response_model=SimulationOut)
def start_simulation(simulation_id: Annotated[int, Path(ge=1)], session: SessionDep):
    """Start a replay only when the replay worker is running."""
    return simulations.start_simulation(session, simulation_id)


@router.post("/simulations/{simulation_id}/pause", response_model=SimulationOut)
def pause_simulation(simulation_id: Annotated[int, Path(ge=1)], session: SessionDep):
    """Pause a running replay at the next committed batch boundary."""
    return simulations.pause_simulation(session, simulation_id)


@router.post("/simulations/{simulation_id}/resume", response_model=SimulationOut)
def resume_simulation(simulation_id: Annotated[int, Path(ge=1)], session: SessionDep):
    """Resume a paused replay only when the replay worker is running."""
    return simulations.resume_simulation(session, simulation_id)


@router.post("/simulations/{simulation_id}/stop", response_model=SimulationOut)
def stop_simulation(simulation_id: Annotated[int, Path(ge=1)], session: SessionDep):
    """Stop a replay; an active worker discards its uncommitted batch."""
    return simulations.stop_simulation(session, simulation_id)


@router.post("/simulations/{simulation_id}/speed", response_model=SimulationOut)
def update_simulation_speed(
    simulation_id: Annotated[int, Path(ge=1)],
    body: SimulationSpeedUpdate,
    session: SessionDep,
):
    """Set replay speed while the run is idle or paused."""
    return simulations.update_speed(session, simulation_id, body.speed)


@router.get("/simulations/{simulation_id}/results", response_model=SimulationResults)
def get_simulation_results(simulation_id: Annotated[int, Path(ge=1)], session: SessionDep):
    """Read counters and persisted result counts without invoking inference."""
    return simulations.simulation_results(session, simulation_id)


@router.get("/simulations/{simulation_id}/events", response_model=Page[SimulationEventOut])
def list_simulation_events(
    simulation_id: Annotated[int, Path(ge=1)],
    session: SessionDep,
    q: Annotated[SimulationEventQuery, Query()],
):
    """List persisted simulated events with filters, sorting and pagination."""
    return simulations.simulation_events(session, simulation_id, q)


@router.get("/simulations/{simulation_id}/incidents", response_model=Page[SimulationIncidentOut])
def list_simulation_incidents(
    simulation_id: Annotated[int, Path(ge=1)],
    session: SessionDep,
    q: Annotated[SimulationIncidentQuery, Query()],
):
    """List persisted site incidents for one replay with filters, sorting and pagination."""
    return simulations.simulation_incidents(session, simulation_id, q)


@router.get("/simulations/{simulation_id}/skips", response_model=Page[SimulationSkipOut])
def list_simulation_skips(
    simulation_id: Annotated[int, Path(ge=1)],
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
):
    """List measured hours skipped because one or more inference features were invalid."""
    return simulations.simulation_skips(session, simulation_id, page, page_size)
