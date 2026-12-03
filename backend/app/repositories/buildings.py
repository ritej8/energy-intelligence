from sqlalchemy import Text, case, cast, func, select
from sqlalchemy.orm import Session

from backend.app.db.models import Building, Event, HourlyReading

_RANK = case((Event.priority == "haute", 3), (Event.priority == "moyenne", 2), else_=1)


def _event_stats(run_id: int):
    return (
        select(
            Event.building_id.label("building_id"),
            func.count().label("n_events"),
            func.count().filter(Event.priority == "haute").label("n_high"),
            func.max(_RANK).label("max_rank"),
        )
        .where(Event.run_id == run_id)
        .group_by(Event.building_id)
        .subquery()
    )


SORTS = {
    "building_id": lambda s: Building.building_id,
    "n_events": lambda s: func.coalesce(s.c.n_events, 0),
    "n_high": lambda s: func.coalesce(s.c.n_high, 0),
}


def list_buildings(session: Session, run_id: int, *, site_id: int | None, primary_use: str | None,
                   q: str | None, has_events: bool | None = None, sort_by: str, descending: bool, page: int,
                   page_size: int):
    stats = _event_stats(run_id)
    conditions = []
    if site_id is not None:
        conditions.append(Building.site_id == site_id)
    if primary_use is not None:
        conditions.append(Building.primary_use == primary_use)
    if q:
        conditions.append(cast(Building.building_id, Text).like(f"{q}%"))
    if has_events is True:
        conditions.append(stats.c.building_id.is_not(None))
    elif has_events is False:
        conditions.append(stats.c.building_id.is_(None))
    joined = select(Building.building_id).outerjoin(stats, stats.c.building_id == Building.building_id).where(*conditions)
    total = session.scalar(select(func.count()).select_from(joined.subquery())) or 0
    key = SORTS[sort_by](stats)
    stmt = (
        select(Building, func.coalesce(stats.c.n_events, 0), func.coalesce(stats.c.n_high, 0), stats.c.max_rank)
        .outerjoin(stats, stats.c.building_id == Building.building_id)
        .where(*conditions)
        .order_by(key.desc() if descending else key.asc(), Building.building_id)
        .limit(page_size).offset((page - 1) * page_size)
    )
    return list(session.execute(stmt).all()), total


def get_building(session: Session, building_id: int) -> Building | None:
    return session.get(Building, building_id)


def building_event_counts(session: Session, run_id: int, building_id: int) -> dict[str, int]:
    rows = session.execute(
        select(Event.priority, func.count()).where(Event.run_id == run_id, Event.building_id == building_id)
        .group_by(Event.priority)).all()
    return {priority: n for priority, n in rows}


def building_series_span(session: Session, run_id: int, building_id: int):
    return session.execute(
        select(func.min(HourlyReading.ts), func.max(HourlyReading.ts), func.count())
        .where(HourlyReading.run_id == run_id, HourlyReading.building_id == building_id)).one()
