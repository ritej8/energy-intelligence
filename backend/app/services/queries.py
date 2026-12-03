"""Business logic between the routers and the repositories."""

from datetime import timedelta

from sqlalchemy.orm import Session

from backend.app.api import schemas
from backend.app.api.queries import (
    BuildingEventsQuery, BuildingQuery, EventQuery, IncidentQuery, ReadingsQuery, WindowQuery,
)
from backend.app.db.models import PipelineRun
from backend.app.domain.labels import PRIORITIES, RANK_PRIORITY
from backend.app.repositories import buildings as buildings_repo
from backend.app.repositories import events as events_repo
from backend.app.repositories import incidents as incidents_repo
from backend.app.repositories import readings as readings_repo
from backend.app.services import series
from backend.app.services.errors import NotFoundError


def _page(items: list, total: int, page: int, page_size: int, model) -> dict:
    return {"items": [model.model_validate(i) for i in items], "total": total, "page": page, "page_size": page_size}


def all_priorities(counts: dict[str, int]) -> dict[str, int]:
    return {p: counts.get(p, 0) for p in PRIORITIES}     # always the three keys, in severity order


def rules(run: PipelineRun) -> schemas.RulesResponse:
    return schemas.RulesResponse(run=schemas.RunInfo.model_validate(run), rules=run.rules)


# ---- events -------------------------------------------------------------------------------------

def _event_filters(q: EventQuery) -> events_repo.EventFilters:
    return events_repo.EventFilters(
        priority=q.priority, building_id=q.building_id, site_id=q.site_id, incident_id=q.incident_id,
        cat_forme=q.cat_forme, cat_duree=q.cat_duree, cat_portee=q.cat_portee, cat_moment=q.cat_moment,
        start_from=q.start_from, start_to=q.start_to, min_score=q.min_score, primary_use=q.primary_use,
        flat_reading=q.flat_reading, has_explanation=q.has_explanation)


def list_events(session: Session, run: PipelineRun, q: EventQuery) -> schemas.Page[schemas.EventSummary]:
    items, total = events_repo.list_events(session, run.id, _event_filters(q), q.sort_by, q.order == "desc",
                                           q.page, q.page_size)
    return schemas.Page[schemas.EventSummary](**_page(items, total, q.page, q.page_size, schemas.EventSummary))


def get_event(session: Session, run: PipelineRun, event_id: int) -> schemas.EventDetail:
    event = events_repo.get_event(session, run.id, event_id)
    if event is None:
        raise NotFoundError(f"Event {event_id} not found")
    return schemas.EventDetail.model_validate(event)


def event_window(session: Session, run: PipelineRun, event_id: int, q: WindowQuery) -> schemas.EventWindow:
    event = events_repo.get_event(session, run.id, event_id)
    if event is None:
        raise NotFoundError(f"Event {event_id} not found")
    start = event.start - timedelta(hours=q.before_hours)
    end = event.end + timedelta(hours=q.after_hours)
    readings = _readings(session, run, event.building_id, start, end, q.resolution)
    return schemas.EventWindow(event=schemas.EventSummary.model_validate(event), peak_time=event.peak_time,
                               window_start=start, window_end=end, **readings)


# ---- incidents ----------------------------------------------------------------------------------

def list_incidents(session: Session, run: PipelineRun, q: IncidentQuery) -> schemas.Page[schemas.IncidentSummary]:
    items, total = incidents_repo.list_incidents(
        session, run.id, priority=q.priority, site_id=q.site_id, min_buildings=q.min_buildings,
        start_from=q.start_from, start_to=q.start_to, sort_by=q.sort_by, descending=q.order == "desc",
        page=q.page, page_size=q.page_size)
    return schemas.Page[schemas.IncidentSummary](**_page(items, total, q.page, q.page_size, schemas.IncidentSummary))


def get_incident(session: Session, run: PipelineRun, incident_id: int) -> schemas.IncidentDetail:
    incident = incidents_repo.get_incident(session, run.id, incident_id)
    if incident is None:
        raise NotFoundError(f"Incident {incident_id} not found")
    return schemas.IncidentDetail.model_validate(incident)


# ---- buildings ----------------------------------------------------------------------------------

def _building_summary(building, n_events, n_high, max_rank) -> dict:
    return {
        "building_id": building.building_id, "site_id": building.site_id, "primary_use": building.primary_use,
        "square_feet": building.square_feet, "year_built": building.year_built, "floor_count": building.floor_count,
        "n_events": n_events, "n_high": n_high, "max_priority": RANK_PRIORITY.get(max_rank),
    }


def list_buildings(session: Session, run: PipelineRun, q: BuildingQuery) -> schemas.Page[schemas.BuildingSummary]:
    rows, total = buildings_repo.list_buildings(
        session, run.id, site_id=q.site_id, primary_use=q.primary_use, q=q.q, has_events=q.has_events,
        sort_by=q.sort_by, descending=q.order == "desc", page=q.page, page_size=q.page_size)
    items = [schemas.BuildingSummary(**_building_summary(*row)) for row in rows]
    return schemas.Page[schemas.BuildingSummary](items=items, total=total, page=q.page, page_size=q.page_size)


def _building_or_404(session: Session, building_id: int):
    building = buildings_repo.get_building(session, building_id)
    if building is None:
        raise NotFoundError(f"Building {building_id} not found")
    return building


def get_building(session: Session, run: PipelineRun, building_id: int) -> schemas.BuildingDetail:
    building = _building_or_404(session, building_id)
    by_priority = all_priorities(buildings_repo.building_event_counts(session, run.id, building_id))
    first, last, count = buildings_repo.building_series_span(session, run.id, building_id)
    n_events = sum(by_priority.values())
    max_rank = max((r for r, p in RANK_PRIORITY.items() if by_priority.get(p)), default=None)
    window = series.coverage_window(None, None, first, last)
    coverage = series.make_coverage(window, count)
    return schemas.BuildingDetail(
        **_building_summary(building, n_events, by_priority["haute"], max_rank),
        events_by_priority=by_priority, readings_first=first, readings_last=last, readings_count=count,
        expected_hours=coverage.expected_hours, coverage_ratio=coverage.ratio)


def _readings(session: Session, run: PipelineRun, building_id: int, start, end, resolution: str) -> dict:
    """points + gaps + coverage for one building, shared by the readings and the event-window endpoints."""
    first, last, _ = buildings_repo.building_series_span(session, run.id, building_id)
    window = series.coverage_window(start, end, first, last)
    rows = readings_repo.fetch_readings(session, run.id, building_id, start, end, resolution)
    points = series.finish_points(rows, resolution, window)
    if resolution == "hourly":
        hours = [p.ts for p in points]
    else:
        hours = readings_repo.fetch_hours(session, run.id, building_id, start, end)
    measured = sum(p.n_hours for p in points)
    return {"points": points, "gaps": series.find_gaps(hours), "coverage": series.make_coverage(window, measured)}


def building_readings(session: Session, run: PipelineRun, building_id: int, q: ReadingsQuery) -> schemas.ReadingsResponse:
    _building_or_404(session, building_id)
    return schemas.ReadingsResponse(building_id=building_id, resolution=q.resolution,
                                    **_readings(session, run, building_id, q.start, q.end, q.resolution))


def list_building_events(session: Session, run: PipelineRun, building_id: int,
                         q: BuildingEventsQuery) -> schemas.Page[schemas.EventSummary]:
    _building_or_404(session, building_id)
    items, total = events_repo.list_events(
        session, run.id, events_repo.EventFilters(priority=q.priority, building_id=building_id), q.sort_by,
        q.order == "desc", q.page, q.page_size)
    return schemas.Page[schemas.EventSummary](**_page(items, total, q.page, q.page_size, schemas.EventSummary))
