from typing import Annotated

from fastapi import APIRouter, Query

from backend.app.api.deps import RunDep, SessionDep
from backend.app.api.errors import ERROR_RESPONSES
from backend.app.api.queries import BuildingEventsQuery, BuildingQuery, ReadingsQuery
from backend.app.api.schemas import BuildingDetail, BuildingSummary, EventSummary, Page, ReadingsResponse
from backend.app.services import queries

router = APIRouter(tags=["buildings"], responses=ERROR_RESPONSES)


@router.get("/buildings", response_model=Page[BuildingSummary])
def list_buildings(q: Annotated[BuildingQuery, Query()], session: SessionDep, run: RunDep):
    return queries.list_buildings(session, run, q)


@router.get("/buildings/{building_id}", response_model=BuildingDetail)
def get_building(building_id: int, session: SessionDep, run: RunDep):
    """Building, its events by priority and the coverage of its series (measured / expected hours)."""
    return queries.get_building(session, run, building_id)


@router.get("/buildings/{building_id}/readings", response_model=ReadingsResponse)
def get_building_readings(building_id: int, q: Annotated[ReadingsQuery, Query()], session: SessionDep, run: RunDep):
    """Time series of the building: measured hours only (a missing hour has no point), plus `gaps` and `coverage`.
    Times are local site time, without a time zone."""
    return queries.building_readings(session, run, building_id, q)


@router.get("/buildings/{building_id}/events", response_model=Page[EventSummary])
def list_building_events(building_id: int, q: Annotated[BuildingEventsQuery, Query()], session: SessionDep,
                         run: RunDep):
    return queries.list_building_events(session, run, building_id, q)
