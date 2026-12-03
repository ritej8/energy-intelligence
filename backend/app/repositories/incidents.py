from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.app.db.models import Incident

SORTS = {
    "priority": (Incident.priority_points, Incident.n_buildings),
    "start": (Incident.start,),
    "n_buildings": (Incident.n_buildings,),
    "duration_hours": (Incident.duration_hours,),
}


def list_incidents(session: Session, run_id: int, *, priority: list[str] | None, site_id: int | None, min_buildings: int | None = None,
                   start_from: datetime | None, start_to: datetime | None, sort_by: str, descending: bool,
                   page: int, page_size: int) -> tuple[list[Incident], int]:
    conditions = [Incident.run_id == run_id]
    if priority:
        conditions.append(Incident.priority.in_(priority))
    if site_id is not None:
        conditions.append(Incident.site_id == site_id)
    if min_buildings is not None:
        conditions.append(Incident.n_buildings >= min_buildings)
    if start_from is not None:
        conditions.append(Incident.start >= start_from)
    if start_to is not None:
        conditions.append(Incident.start <= start_to)
    total = session.scalar(select(func.count()).select_from(Incident).where(*conditions)) or 0
    order = [c.desc() if descending else c.asc() for c in SORTS[sort_by]] + [Incident.id]
    stmt = (select(Incident).where(*conditions).order_by(*order)
            .limit(page_size).offset((page - 1) * page_size))
    return list(session.scalars(stmt)), total


def get_incident(session: Session, run_id: int, incident_id: int) -> Incident | None:
    stmt = (select(Incident).where(Incident.id == incident_id, Incident.run_id == run_id)
            .options(selectinload(Incident.events)))
    return session.scalar(stmt)


def incident_exists(session: Session, run_id: int, incident_id: int) -> bool:
    return session.scalar(select(Incident.id).where(Incident.id == incident_id, Incident.run_id == run_id)) is not None
