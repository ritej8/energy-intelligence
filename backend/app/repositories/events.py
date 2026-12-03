from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session, joinedload

from backend.app.db.models import Event, Explanation

SORTS = {
    "priority": (Event.priority_points, Event.max_score),
    "start": (Event.start,),
    "max_score": (Event.max_score,),
    "duration_hours": (Event.duration_hours,),
}


@dataclass
class EventFilters:
    priority: list[str] | None = None
    building_id: int | None = None
    site_id: int | None = None
    incident_id: int | None = None
    cat_forme: str | None = None
    cat_duree: str | None = None
    cat_portee: str | None = None
    cat_moment: str | None = None
    start_from: datetime | None = None
    start_to: datetime | None = None
    min_score: float | None = None
    primary_use: str | None = None
    flat_reading: bool | None = None
    has_explanation: bool | None = None


def _has_explanation():
    return exists().where(Explanation.event_id == Event.id,
                          Explanation.status.in_(("ok", "ok_with_issues"))).correlate(Event)


def _conditions(run_id: int, f: EventFilters) -> list:
    conditions = [Event.run_id == run_id]
    if f.priority:
        conditions.append(Event.priority.in_(f.priority))
    for column, value in (
        (Event.building_id, f.building_id), (Event.site_id, f.site_id), (Event.incident_id, f.incident_id),
        (Event.cat_forme, f.cat_forme), (Event.cat_duree, f.cat_duree),
        (Event.cat_portee, f.cat_portee), (Event.cat_moment, f.cat_moment),
    ):
        if value is not None:
            conditions.append(column == value)
    if f.start_from is not None:
        conditions.append(Event.start >= f.start_from)
    if f.start_to is not None:
        conditions.append(Event.start <= f.start_to)
    if f.min_score is not None:
        conditions.append(Event.max_score >= f.min_score)
    if f.primary_use is not None:
        conditions.append(Event.primary_use == f.primary_use)
    if f.flat_reading is not None:
        conditions.append(Event.flat_reading.is_(f.flat_reading))
    if f.has_explanation is not None:
        conditions.append(_has_explanation() if f.has_explanation else ~_has_explanation())
    return conditions


def list_events(session: Session, run_id: int, f: EventFilters, sort_by: str, descending: bool,
                page: int, page_size: int) -> tuple[list[Event], int]:
    conditions = _conditions(run_id, f)
    total = session.scalar(select(func.count()).select_from(Event).where(*conditions)) or 0
    order = [c.desc() if descending else c.asc() for c in SORTS[sort_by]] + [Event.id]
    stmt = (select(Event).where(*conditions).order_by(*order)
            .limit(page_size).offset((page - 1) * page_size))
    return list(session.scalars(stmt)), total


def get_event(session: Session, run_id: int, event_id: int) -> Event | None:
    stmt = (select(Event).where(Event.id == event_id, Event.run_id == run_id)
            .options(joinedload(Event.evidence_row), joinedload(Event.incident)))
    return session.scalar(stmt)
