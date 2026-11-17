"""Typed contract for the evidence record sent to the LLM.

It mirrors the JSON written by src/evidence.py (schema_version 1.0). Unknown
fields are refused, so a field such as "cause" can never slip in unnoticed, and
values are checked against the ranges and labels the decision engine can produce.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# --- Allowed labels (must stay equal to src/categories.py and src/priority.py) ---
Shape = Literal["arrêt complet", "chute profonde", "baisse partielle", "pic", "écart modéré", "indéterminée"]
Duration = Literal["ponctuelle", "courte", "soutenue"]
Scope = Literal["propre au bâtiment", "plusieurs bâtiments", "majorité du site"]
Moment = Literal["sur plusieurs jours", "week-end", "nuit", "journée de semaine"]
PriorityLevel = Literal["faible", "moyenne", "haute"]

# --- Reusable number types ---
NonNegFloat = Annotated[float, Field(ge=0)]
NonNegInt = Annotated[int, Field(ge=0)]
PositiveInt = Annotated[int, Field(ge=1)]
Share = Annotated[float, Field(ge=0, le=1)]


class Strict(BaseModel):
    """Base class: refuse any field that is not declared."""
    model_config = ConfigDict(extra="forbid")


class Building(Strict):
    building_id: NonNegInt
    site_id: NonNegInt | None = None
    primary_use: str | None = None


class Period(Strict):
    start: datetime
    end: datetime
    duration_hours: NonNegFloat | None = None
    scored_hours: NonNegInt | None = None
    missing_hours: NonNegFloat | None = None
    peak_time: datetime | None = None

    @model_validator(mode="after")
    def check_period(self):
        # end is the last flagged hour, so a one-hour event has start == end
        if self.end < self.start:
            raise ValueError("end must not be before start")
        if self.peak_time is not None and not (self.start <= self.peak_time <= self.end):
            raise ValueError("peak_time must lie within the event")
        if self.duration_hours is not None:
            expected = (self.end - self.start).total_seconds() / 3600 + 1
            if abs(self.duration_hours - expected) > 1e-6:
                raise ValueError("duration_hours does not match start and end")
        if None not in (self.duration_hours, self.scored_hours, self.missing_hours):
            if abs(self.scored_hours + self.missing_hours - self.duration_hours) > 1e-6:
                raise ValueError("scored_hours + missing_hours must equal duration_hours")
        return self


class Detection(BaseModel):
    # Extra detector parameters are allowed here (they depend on the model used)
    model_config = ConfigDict(extra="allow")

    model: str | None = None
    threshold: Share | None = None
    continue_threshold: Share | None = None
    max_gap_hours: NonNegInt | None = None

    max_score: Share | None = None
    mean_score: Share | None = None
    flagged_hours: NonNegInt | None = None
    seed_hours: NonNegInt | None = None

    @model_validator(mode="after")
    def check_detection(self):
        if None not in (self.threshold, self.continue_threshold) and self.continue_threshold > self.threshold:
            raise ValueError("continue_threshold must not exceed threshold")
        if None not in (self.seed_hours, self.flagged_hours) and self.seed_hours > self.flagged_hours:
            raise ValueError("seed_hours must not exceed flagged_hours")
        return self


class Observation(Strict):
    reading_at_peak_hour: NonNegFloat | None = None
    expected_at_peak_hour: NonNegFloat | None = None
    usual_level_28_days: NonNegFloat | None = None
    ratio_min: NonNegFloat | None = None
    ratio_mean: NonNegFloat | None = None
    ratio_max: NonNegFloat | None = None
    reading_range_during_event: NonNegFloat | None = None


class Category(Strict):
    shape: Shape
    duration: Duration
    scope: Scope
    moment: Moment
    constant_reading: bool
    label: Annotated[str, Field(min_length=1)]


class Priority(Strict):
    level: PriorityLevel
    points: NonNegInt
    reasons: str | None = None


class SiteContext(Strict):
    buildings_affected_at_same_time: NonNegInt | None = None
    share_of_site_affected: Share | None = None


class Incident(Strict):
    incident_id: NonNegInt
    n_buildings: PositiveInt
    n_events: PositiveInt
    start: datetime | None = None
    end: datetime | None = None
    duration_hours: NonNegFloat | None = None
    share_of_site_affected: Share | None = None

    @model_validator(mode="after")
    def check_incident(self):
        if self.n_events < self.n_buildings:
            raise ValueError("an incident has at least one event per building")
        if None not in (self.start, self.end) and self.end < self.start:
            raise ValueError("end must not be before start")
        return self


class TrackRecord(Strict):
    group: str | None = None
    events_in_reference: NonNegInt | None = None
    share_matching_labeled_anomaly: Share | None = None
    meaning: Annotated[str, Field(min_length=1)]


class Evidence(Strict):
    schema_version: Literal["1.0"]
    event_id: NonNegInt
    incident_id: NonNegInt | None = None

    building: Building
    period: Period
    detection: Detection
    observation: Observation
    category: Category
    priority: Priority
    site_context: SiteContext

    incident: Incident | None = None
    track_record: TrackRecord | None = None

    limits: list[Annotated[str, Field(min_length=1)]] = Field(min_length=1)

    @model_validator(mode="after")
    def check_links(self):
        if self.incident is not None:
            if self.incident_id is not None and self.incident_id != self.incident.incident_id:
                raise ValueError("incident_id differs from incident.incident_id")
            affected = self.site_context.buildings_affected_at_same_time
            if affected is not None and affected > self.incident.n_buildings:
                raise ValueError("buildings affected at the same time exceed the incident's buildings")
        return self