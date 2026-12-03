from typing import Annotated

from fastapi import APIRouter, Query

from backend.app.api.deps import RunDep, SessionDep
from backend.app.api.errors import ERROR_RESPONSES
from backend.app.api.queries import ByUseQuery, TimelineQuery
from backend.app.api.schemas import ByUse, Overview, RulesResponse, Timeline
from backend.app.services import overview, queries

router = APIRouter(tags=["overview"], responses=ERROR_RESPONSES)


@router.get("/overview", response_model=Overview)
def get_overview(session: SessionDep, run: RunDep):
    """Counts and ratios of the active export; each ratio gives its numerator, denominator and definition."""
    return overview.overview(session, run)


@router.get("/overview/timeline", response_model=Timeline)
def get_overview_timeline(q: Annotated[TimelineQuery, Query()], session: SessionDep, run: RunDep):
    """Events per day, week (Monday to Monday) or month, with the hours measured in each bucket so that partial
    buckets can be compared fairly. See `definition` in the response."""
    return overview.timeline(session, run, q)


@router.get("/overview/by-use", response_model=ByUse)
def get_overview_by_use(q: Annotated[ByUseQuery, Query()], session: SessionDep, run: RunDep):
    """Events, buildings and measured hours per building usage. See `definition` in the response."""
    return overview.by_use(session, run, q)


@router.get("/rules", response_model=RulesResponse)
def get_rules(run: RunDep):
    """Detector settings and the priority / category rules of the active export."""
    return queries.rules(run)
