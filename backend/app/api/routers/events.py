from typing import Annotated

from fastapi import APIRouter, Query

from backend.app.api.deps import RunDep, SessionDep
from backend.app.api.errors import ERROR_RESPONSES
from backend.app.api.queries import EventQuery, WindowQuery
from backend.app.api.schemas import EventDetail, EventSummary, EventWindow, Page
from backend.app.services import queries

router = APIRouter(tags=["events"], responses=ERROR_RESPONSES)


@router.get("/events", response_model=Page[EventSummary])
def list_events(q: Annotated[EventQuery, Query()], session: SessionDep, run: RunDep):
    """Events of the active export: filters, sorting and pagination. `total` counts every match, not only the page."""
    return queries.list_events(session, run, q)


@router.get("/events/{event_id}", response_model=EventDetail)
def get_event(event_id: int, session: SessionDep, run: RunDep):
    """Event, its Phase 3 evidence record (whole) and its incident. Score and priority come from Phase 3 only."""
    return queries.get_event(session, run, event_id)


@router.get("/events/{event_id}/window", response_model=EventWindow)
def get_event_window(event_id: int, q: Annotated[WindowQuery, Query()], session: SessionDep, run: RunDep):
    """Measured hours before, during and after the event, with the gaps and the coverage of the window."""
    return queries.event_window(session, run, event_id, q)
