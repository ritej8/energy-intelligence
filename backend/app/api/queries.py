"""Query-string parameters as Pydantic models.

Compared with loose parameters: a label that does not exist is a 422 (instead of an empty list), a misspelt
parameter is a 422 (instead of being ignored), dates must be local times without a time zone and in order.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.app.domain.labels import DUREES, FORMES, MOMENTS, PORTEES

Priority = Literal["faible", "moyenne", "haute"]
Forme = Literal[*FORMES]
Duree = Literal[*DUREES]
Portee = Literal[*PORTEES]
Moment = Literal[*MOMENTS]
Order = Literal["asc", "desc"]
Resolution = Literal["hourly", "daily"]
Bucket = Literal["day", "week", "month"]

NO_TZ = "must be a local time without a time zone, for example 2016-02-24T02:00:00 (no 'Z', no '+01:00')"


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")          # an unknown parameter is an error, not silently ignored


def _naive(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is not None:
        raise ValueError(NO_TZ)
    return value


class Paging(Params):
    page: int = Field(1, ge=1, description="1-based page number")
    page_size: int = Field(50, ge=1, le=200)


class DateRange(Params):
    start_from: datetime | None = Field(None, description="events starting at or after this local time")
    start_to: datetime | None = Field(None, description="events starting at or before this local time")

    _no_tz = field_validator("start_from", "start_to")(_naive)

    @model_validator(mode="after")
    def _ordered(self):
        if self.start_from and self.start_to and self.start_from > self.start_to:
            raise ValueError("start_from must not be after start_to")
        return self


class EventQuery(Paging, DateRange):
    priority: list[Priority] | None = Field(None, description="repeat the parameter to select several")
    building_id: int | None = Field(None, ge=1)
    site_id: int | None = Field(None, ge=1)
    incident_id: int | None = Field(None, ge=1)
    primary_use: str | None = Field(None, min_length=1, max_length=100)
    cat_forme: Forme | None = None
    cat_duree: Duree | None = None
    cat_portee: Portee | None = None
    cat_moment: Moment | None = None
    flat_reading: bool | None = Field(None, description="true: only events whose reading did not move")
    has_explanation: bool | None = Field(None, description="true: only events with a successful explanation")
    min_score: float | None = Field(None, ge=0, le=1)
    sort_by: Literal["priority", "start", "max_score", "duration_hours"] = "priority"
    order: Order = "desc"


class IncidentQuery(Paging, DateRange):
    priority: list[Priority] | None = None
    site_id: int | None = Field(None, ge=1)
    min_buildings: int | None = Field(None, ge=1, description="only incidents touching at least this many buildings")
    sort_by: Literal["priority", "start", "n_buildings", "duration_hours"] = "priority"
    order: Order = "desc"


class SimulationEventQuery(Paging, DateRange):
    priority: list[Priority] | None = Field(None, description="repeat the parameter to select several")
    building_id: int | None = Field(None, ge=1)
    site_id: int | None = Field(None, ge=1)
    incident_id: int | None = Field(None, ge=1)
    category: str | None = Field(None, min_length=1, max_length=300)
    min_score: float | None = Field(None, ge=0, le=1)
    is_partial: bool | None = None
    sort_by: Literal["priority", "start", "max_score", "duration_hours"] = "start"
    order: Order = "asc"


class SimulationIncidentQuery(Paging, DateRange):
    priority: list[Priority] | None = Field(None, description="repeat the parameter to select several")
    site_id: int | None = Field(None, ge=1)
    min_buildings: int | None = Field(None, ge=1)
    min_score: float | None = Field(None, ge=0, le=1)
    is_partial: bool | None = None
    sort_by: Literal["priority", "start", "n_buildings", "duration_hours"] = "priority"
    order: Order = "desc"


class BuildingQuery(Paging):
    site_id: int | None = Field(None, ge=1)
    primary_use: str | None = Field(None, min_length=1, max_length=100)
    q: str | None = Field(None, pattern=r"^[0-9]{1,9}$", description="building_id starts with these digits")
    has_events: bool | None = None
    sort_by: Literal["building_id", "n_events", "n_high"] = "n_events"
    order: Order = "desc"


class BuildingEventsQuery(Paging):
    priority: list[Priority] | None = None
    sort_by: Literal["priority", "start", "max_score", "duration_hours"] = "start"
    order: Order = "desc"


class ReadingsQuery(Params):
    start: datetime | None = Field(None, description="local time, inclusive")
    end: datetime | None = Field(None, description="local time, inclusive")
    resolution: Resolution = "hourly"

    _no_tz = field_validator("start", "end")(_naive)

    @model_validator(mode="after")
    def _ordered(self):
        if self.start and self.end and self.start > self.end:
            raise ValueError("start must not be after end")
        return self


class WindowQuery(Params):
    before_hours: int = Field(72, ge=0, le=720)
    after_hours: int = Field(72, ge=0, le=720)
    resolution: Resolution = "hourly"


class TimelineQuery(DateRange):
    bucket: Bucket = Field("week", description="day, week (Monday 00:00 to Monday 00:00) or month (calendar)")
    building_id: int | None = Field(None, ge=1)
    site_id: int | None = Field(None, ge=1)
    primary_use: str | None = Field(None, min_length=1, max_length=100)


class ByUseQuery(Params):
    site_id: int | None = Field(None, ge=1)


Language = Literal["fr", "en"]
StoredStatus = Literal["ok", "ok_with_issues", "provider_error", "validation_error"]


class ExplanationQuery(Paging):
    event_id: int | None = Field(None, ge=1)
    incident_id: int | None = Field(None, ge=1, description="explanations of the events of this incident")
    building_id: int | None = Field(None, ge=1)
    priority: list[Priority] | None = Field(None, description="priority of the EVENT (Phase 3)")
    status: list[StoredStatus] | None = Field(None, description="only stored explanations have a status here")
    language: Language | None = Field(None, description="omit to list every language")
    sort_by: Literal["created_at", "priority"] = "created_at"
    order: Order = "desc"


class LanguageQuery(Params):
    language: Language = "fr"
