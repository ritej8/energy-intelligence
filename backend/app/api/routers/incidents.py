from typing import Annotated

from fastapi import APIRouter, Query

from backend.app.api.deps import RunDep, SessionDep
from backend.app.api.errors import ERROR_RESPONSES
from backend.app.api.queries import IncidentQuery
from backend.app.api.schemas import IncidentDetail, IncidentSummary, Page
from backend.app.services import queries

router = APIRouter(tags=["incidents"], responses=ERROR_RESPONSES)


@router.get("/incidents", response_model=Page[IncidentSummary])
def list_incidents(q: Annotated[IncidentQuery, Query()], session: SessionDep, run: RunDep):
    """Incidents (events of one site that overlap in time): one alert for a power cut touching several buildings."""
    return queries.list_incidents(session, run, q)


@router.get("/incidents/{incident_id}", response_model=IncidentDetail)
def get_incident(incident_id: int, session: SessionDep, run: RunDep):
    return queries.get_incident(session, run, incident_id)
