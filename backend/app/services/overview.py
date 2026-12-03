"""Global summary, timeline and breakdown by building usage.

Every ratio spells out its numerator and denominator. Timestamps are local site time without a time zone.
"""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from backend.app.api import schemas
from backend.app.api.queries import ByUseQuery, TimelineQuery
from backend.app.db.models import Event, Incident, PipelineRun
from backend.app.repositories import buildings as buildings_repo
from backend.app.repositories import stats as stats_repo
from backend.app.services.errors import NotFoundError, UnprocessableError
from backend.app.services.queries import all_priorities
from backend.app.services.series import HOUR, clock_hours

MAX_BUCKETS = 1000


def metric(numerator: float, denominator: float, definition: str) -> schemas.Metric:
    value = round(numerator / denominator, 4) if denominator else None
    return schemas.Metric(value=value, numerator=numerator, denominator=denominator, definition=definition)


def overview(session: Session, run: PipelineRun) -> schemas.Overview:
    start, end = stats_repo.event_period(session, run.id)
    counts = stats_repo.counts(session, run.id)
    events_by_priority = all_priorities(stats_repo.group_counts(session, run.id, Event, Event.priority))
    readings = (run.source_info or {}).get("readings")
    metrics = {
        "high_priority_event_share": metric(
            events_by_priority["haute"], counts["events"], "events of priority 'haute' / all events of the export"),
        "multi_building_event_share": metric(
            stats_repo.events_in_multi_building_scope(session, run.id), counts["events"],
            "events whose scope is 'majorité du site' or 'plusieurs bâtiments' / all events"),
        "buildings_with_events_share": metric(
            counts["buildings_with_events"], counts["buildings"],
            "buildings with at least one event / buildings known in the database (training buildings)"),
        "explained_event_share": metric(
            stats_repo.explained_events(session, run.id), counts["events"],
            "events with a successful explanation (any language) / all events"),
        "data_coverage": metric(
            readings["rows"] if readings else 0, readings["expected_hours"] if readings else 0,
            "measured building-hours / clock hours between each building's first and last measured hour"),
    }
    return schemas.Overview(
        run=schemas.RunInfo.model_validate(run), counts=counts, metrics=metrics, events_by_priority=events_by_priority,
        incidents_by_priority=all_priorities(stats_repo.group_counts(session, run.id, Incident, Incident.priority)),
        events_by_shape=stats_repo.group_counts(session, run.id, Event, Event.cat_forme),
        period_start=start, period_end=end, readings=readings)


# ---- timeline -----------------------------------------------------------------------------------

def _floor(ts: datetime, bucket: str) -> datetime:
    day = ts.replace(hour=0, minute=0, second=0, microsecond=0)
    if bucket == "day":
        return day
    if bucket == "week":
        return day - timedelta(days=day.weekday())            # Monday 00:00
    return day.replace(day=1)


def _next(start: datetime, bucket: str) -> datetime:
    if bucket == "day":
        return start + timedelta(days=1)
    if bucket == "week":
        return start + timedelta(days=7)
    return start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)


def _data_window(session: Session, run: PipelineRun) -> tuple[datetime | None, datetime | None]:
    info = (run.source_info or {}).get("readings")
    if info and info.get("first") and info.get("last"):
        return datetime.fromisoformat(info["first"]), datetime.fromisoformat(info["last"])
    start, end = stats_repo.event_period(session, run.id)      # no series imported: the period of the events
    return start, end


TIMELINE_DEFINITION = (
    "Events are counted in the bucket that contains their START time. Buckets: day = 00:00 to 00:00; week = Monday "
    "00:00 to the next Monday 00:00; month = calendar month; all in local site time. The data window is the period "
    "between the first and the last measured hour of the export (or of the events when no series was imported), "
    "limited by start_from / start_to. A bucket cut by that window is flagged `partial`; compare buckets with "
    "events_per_1000_measured_hours (events / building-hours measured in the bucket * 1000), not with the raw count. "
    "A missing reading is a missing hour, never a zero: it adds nothing to measured_hours, and a bucket with no "
    "measured hour has events_per_1000_measured_hours = null (not 0). Empty buckets are listed, with 0 events.")


def timeline(session: Session, run: PipelineRun, q: TimelineQuery) -> schemas.Timeline:
    if q.building_id is not None and buildings_repo.get_building(session, q.building_id) is None:
        raise NotFoundError(f"Building {q.building_id} not found")
    data_start, data_end = _data_window(session, run)
    empty = schemas.Timeline(bucket=q.bucket, definition=TIMELINE_DEFINITION, window_start=None, window_end=None,
                             total_events=0, buckets=[])
    if data_start is None or data_end is None:
        return empty
    start = max(data_start, q.start_from) if q.start_from else data_start
    end = min(data_end, q.start_to) if q.start_to else data_end
    if end < start:
        return empty.model_copy(update={"window_start": start, "window_end": end})

    starts = []
    cursor = _floor(start, q.bucket)
    while cursor <= end:
        starts.append(cursor)
        cursor = _next(cursor, q.bucket)
        if len(starts) > MAX_BUCKETS:
            raise UnprocessableError(f"The period holds more than {MAX_BUCKETS} {q.bucket} buckets: "
                                     "use a coarser bucket or narrow start_from / start_to.", field="bucket")
    filters = dict(building_id=q.building_id, site_id=q.site_id, primary_use=q.primary_use)
    events = stats_repo.events_per_bucket(session, run.id, q.bucket, start, end, **filters)
    measured = stats_repo.measured_hours_per_bucket(session, run.id, q.bucket, start, end, **filters)

    buckets = []
    for bucket_start in starts:
        bucket_end = _next(bucket_start, q.bucket)
        in_bucket = int((bucket_end - bucket_start) / HOUR)
        in_window = clock_hours(max(bucket_start, start), min(bucket_end - HOUR, end))
        counts = schemas.PriorityCounts(**events.get(bucket_start, {}))
        total = counts.faible + counts.moyenne + counts.haute
        hours = measured.get(bucket_start, 0)
        buckets.append(schemas.TimelineBucket(
            bucket_start=bucket_start, bucket_end=bucket_end, hours_in_bucket=in_bucket, hours_in_window=in_window,
            partial=in_window < in_bucket, measured_hours=hours, events_total=total, events_by_priority=counts,
            events_per_1000_measured_hours=round(total / hours * 1000, 3) if hours else None))
    return schemas.Timeline(bucket=q.bucket, definition=TIMELINE_DEFINITION, window_start=start, window_end=end,
                            total_events=sum(b.events_total for b in buckets), buckets=buckets)


# ---- by usage -----------------------------------------------------------------------------------

BY_USE_DEFINITION = (
    "One row per building usage (primary_use, taken from the buildings table). `buildings` = buildings of that usage "
    "known in the database (denominator of events_per_building, buildings without event included); `events` = events "
    "of the export on those buildings; share_of_events = events / total_events; events_per_1000_measured_hours = "
    "events / measured building-hours of those buildings * 1000; mean_hourly_reading = sum of meter_reading / "
    "measured_hours over those buildings, in the meters' original unit (not converted, pooled over buildings of "
    "different sizes, so compare it with care). A usage with no measured hour has null rates and a null mean, "
    "never 0. Optional filter: site_id.")


def by_use(session: Session, run: PipelineRun, q: ByUseQuery) -> schemas.ByUse:
    buildings = dict(stats_repo.buildings_per_use(session, q.site_id))
    with_events = stats_repo.buildings_with_events_per_use(session, run.id, q.site_id)
    readings = stats_repo.readings_per_use(session, run.id, q.site_id)
    priorities: dict = {}
    for use, priority, n, _ in stats_repo.events_per_use(session, run.id, q.site_id):
        priorities.setdefault(use, {})[priority] = n
    total_events = sum(sum(c.values()) for c in priorities.values())
    items = []
    for use in set(buildings) | set(priorities):
        counts = schemas.PriorityCounts(**priorities.get(use, {}))
        events = counts.faible + counts.moyenne + counts.haute
        n_buildings = buildings.get(use, 0)
        measured, total_reading = readings.get(use, (0, 0.0))
        items.append(schemas.UseBreakdown(
            primary_use=use, label=use or "(unknown)", buildings=n_buildings,
            buildings_with_events=with_events.get(use, 0), events=events, events_by_priority=counts,
            share_of_events=round(events / total_events, 4) if total_events else None,
            events_per_building=round(events / n_buildings, 3) if n_buildings else None,
            measured_hours=measured,
            events_per_1000_measured_hours=round(events / measured * 1000, 3) if measured else None,
            mean_hourly_reading=round(total_reading / measured, 3) if measured else None))
    items.sort(key=lambda i: (-i.events, i.label))
    return schemas.ByUse(definition=BY_USE_DEFINITION, total_events=total_events,
                         total_buildings=sum(buildings.values()), items=items)
