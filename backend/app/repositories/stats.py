from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db.models import Building, Event, Incident


def counts(session: Session, run_id: int) -> dict[str, int]:
    run_buildings = (
        select(HourlyReading.building_id.label("building_id"))
        .where(HourlyReading.run_id == run_id)
        .union(
            select(Event.building_id.label("building_id"))
            .where(Event.run_id == run_id)
        )
        .subquery()
    )

    run_building_details = (
        select(Building.building_id, Building.site_id)
        .join(run_buildings, Building.building_id == run_buildings.c.building_id)
        .subquery()
    )

    return {
        "events": session.scalar(
            select(func.count()).select_from(Event).where(Event.run_id == run_id)
        ) or 0,
        "incidents": session.scalar(
            select(func.count()).select_from(Incident).where(Incident.run_id == run_id)
        ) or 0,
        "buildings_with_events": session.scalar(
            select(func.count(func.distinct(Event.building_id))).where(Event.run_id == run_id)
        ) or 0,
        "buildings": session.scalar(
            select(func.count()).select_from(run_building_details)
        ) or 0,
        "sites": session.scalar(
            select(func.count(func.distinct(run_building_details.c.site_id)))
        ) or 0,
    }

def group_counts(session: Session, run_id: int, model, column) -> dict[str, int]:
    rows = session.execute(
        select(column, func.count()).where(model.run_id == run_id).group_by(column)).all()
    return {key: n for key, n in rows}


def event_period(session: Session, run_id: int):
    return session.execute(select(func.min(Event.start), func.max(Event.end)).where(Event.run_id == run_id)).one()


# ---- metrics, timeline and by-use ----------------------------------------------------------------------

from datetime import datetime  # noqa: E402

from sqlalchemy import case  # noqa: E402

from backend.app.db.models import HourlyReading  # noqa: E402

MULTI_BUILDING_SCOPES = ("majorité du site", "plusieurs bâtiments")


def events_in_multi_building_scope(session: Session, run_id: int) -> int:
    return session.scalar(select(func.count()).select_from(Event).where(
        Event.run_id == run_id, Event.cat_portee.in_(MULTI_BUILDING_SCOPES))) or 0


def explained_events(session: Session, run_id: int) -> int:
    return session.scalar(select(func.count()).select_from(Event).where(
        Event.run_id == run_id, Event.has_explanation.is_(True))) or 0


def _building_filters(columns_building, building_id, site_id, primary_use) -> list:
    conditions = []
    if building_id is not None:
        conditions.append(columns_building.building_id == building_id)
    if site_id is not None:
        conditions.append(Building.site_id == site_id)
    if primary_use is not None:
        conditions.append(Building.primary_use == primary_use)
    return conditions


def events_per_bucket(session: Session, run_id: int, bucket: str, start: datetime, end: datetime, *,
                      building_id: int | None, site_id: int | None, primary_use: str | None) -> dict:
    """{bucket_start: {priority: n}} for events whose START is in [start, end] (naive local time)."""
    bucket_start = func.date_trunc(bucket, Event.start).label("bucket_start")
    stmt = (select(bucket_start, Event.priority, func.count())
            .join(Building, Building.building_id == Event.building_id)
            .where(Event.run_id == run_id, Event.start >= start, Event.start <= end,
                   *_building_filters(Event, building_id, site_id, primary_use))
            .group_by(bucket_start, Event.priority))
    result: dict = {}
    for ts, priority, n in session.execute(stmt):
        result.setdefault(ts, {})[priority] = n
    return result


def measured_hours_per_bucket(session: Session, run_id: int, bucket: str, start: datetime, end: datetime, *,
                              building_id: int | None, site_id: int | None, primary_use: str | None) -> dict:
    """{bucket_start: measured building-hours} for readings in [start, end]."""
    bucket_start = func.date_trunc(bucket, HourlyReading.ts).label("bucket_start")
    stmt = (select(bucket_start, func.count())
            .join(Building, Building.building_id == HourlyReading.building_id)
            .where(HourlyReading.run_id == run_id, HourlyReading.ts >= start, HourlyReading.ts <= end,
                   *_building_filters(HourlyReading, building_id, site_id, primary_use))
            .group_by(bucket_start))
    return {ts: n for ts, n in session.execute(stmt)}


def buildings_per_use(session: Session, site_id: int | None) -> list:
    """[(primary_use, buildings)] over the buildings table (denominator of events_per_building)."""
    stmt = select(Building.primary_use, func.count()).group_by(Building.primary_use)
    if site_id is not None:
        stmt = stmt.where(Building.site_id == site_id)
    return list(session.execute(stmt))


def events_per_use(session: Session, run_id: int, site_id: int | None) -> list:
    """[(primary_use, priority, events, distinct buildings)], usage taken from the buildings table."""
    stmt = (select(Building.primary_use, Event.priority, func.count(), func.count(func.distinct(Event.building_id)))
            .join(Building, Building.building_id == Event.building_id)
            .where(Event.run_id == run_id).group_by(Building.primary_use, Event.priority))
    if site_id is not None:
        stmt = stmt.where(Building.site_id == site_id)
    return list(session.execute(stmt))


def buildings_with_events_per_use(session: Session, run_id: int, site_id: int | None) -> dict:
    stmt = (select(Building.primary_use, func.count(func.distinct(Event.building_id)))
            .join(Building, Building.building_id == Event.building_id)
            .where(Event.run_id == run_id).group_by(Building.primary_use))
    if site_id is not None:
        stmt = stmt.where(Building.site_id == site_id)
    return {use: n for use, n in session.execute(stmt)}


def readings_per_use(session: Session, run_id: int, site_id: int | None) -> dict:
    """{primary_use: (measured hours, sum of meter_reading)}. Hours and sums per building first (one scan of the
    primary key), then added up per usage; a missing hour has no row, so it adds neither an hour nor a zero."""
    per_building = (select(HourlyReading.building_id.label("building_id"), func.count().label("hours"),
                           func.sum(HourlyReading.meter_reading).label("total"))
                    .where(HourlyReading.run_id == run_id).group_by(HourlyReading.building_id).subquery())
    stmt = (select(Building.primary_use, func.sum(per_building.c.hours), func.sum(per_building.c.total))
            .join(Building, Building.building_id == per_building.c.building_id).group_by(Building.primary_use))
    if site_id is not None:
        stmt = stmt.where(Building.site_id == site_id)
    return {use: (int(hours), float(total)) for use, hours, total in session.execute(stmt)}
