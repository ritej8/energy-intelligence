"""Response models: the contract between FastAPI and Angular (mirror them as TypeScript interfaces)."""

from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator, model_validator

T = TypeVar("T")
Priority = Literal["faible", "moyenne", "haute"]
SimulationState = Literal["idle", "running", "paused", "completed", "failed", "stopped"]
SimulationSpeed = Literal[1, 5, 10, 60]
NO_TZ = "must be a local time without a time zone (no 'Z' or UTC offset)"


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class SimulationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_run_id: PositiveInt
    period_start: datetime
    period_end: datetime
    building_ids: list[PositiveInt] = Field(min_length=1)
    speed: SimulationSpeed = 1

    @field_validator("period_start", "period_end")
    @classmethod
    def require_local_time(cls, value: datetime) -> datetime:
        if value.tzinfo is not None:
            raise ValueError(NO_TZ)
        if value.minute or value.second or value.microsecond:
            raise ValueError("period bounds must be aligned to whole hours")
        return value

    @field_validator("building_ids")
    @classmethod
    def require_unique_buildings(cls, value: list[int]) -> list[int]:
        if len(value) != len(set(value)):
            raise ValueError("building_ids must not contain duplicates")
        return value

    @model_validator(mode="after")
    def require_ordered_period(self):
        if self.period_start > self.period_end:
            raise ValueError("period_start must not be after period_end")
        return self


class SimulationSpeedUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    speed: SimulationSpeed


class SimulationOut(BaseModel):
    id: int
    source_run_id: int
    period_start: datetime
    period_end: datetime
    building_ids: list[int]
    speed: SimulationSpeed
    state: SimulationState
    last_processed_ts: datetime | None
    total_measurements: int
    processed_measurements: int
    scored_measurements: int
    skipped_measurements: int
    anomaly_count: int
    incident_count: int
    progress_percent: float
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_code: str | None
    error_message: str | None


class SimulationResults(BaseModel):
    simulation_run_id: int
    state: SimulationState
    total_measurements: int
    processed_measurements: int
    scored_measurements: int
    skipped_measurements: int
    anomaly_count: int
    incident_count: int
    scores_count: int
    events_count: int
    incidents_count: int
    progress_percent: float


class SimulationSkipOut(BaseModel):
    simulation_run_id: int
    building_id: int
    ts: datetime
    invalid_features: list[str]


class SimulationEventOut(ORMModel):
    id: int
    incident_id: int | None
    building_id: int
    site_id: int
    period_start: datetime
    period_end: datetime
    peak_time: datetime
    duration_hours: float
    scored_hours: int
    missing_hours: float
    anomalous_hours: int
    seed_hours: int
    max_score: float
    mean_score: float
    ratio_min: float | None
    ratio_mean: float | None
    ratio_max: float | None
    category: str
    priority_points: int
    priority: Priority
    is_partial: bool


class SimulationIncidentOut(ORMModel):
    id: int
    site_id: int
    period_start: datetime
    period_end: datetime
    duration_hours: float
    n_events: int
    n_buildings: int
    total_event_hours: float
    max_score: float | None
    priority_points: int
    priority: Priority
    is_partial: bool


class IncidentSummary(ORMModel):
    id: int
    export_incident_id: int
    site_id: int
    start: datetime
    end: datetime
    duration_hours: float
    n_events: int
    n_buildings: int
    total_event_hours: float
    max_score: float | None
    site_share_affected: float | None
    main_event_id: int | None
    main_category: str | None
    priority: Priority
    priority_points: int


class EventSummary(ORMModel):
    id: int
    export_event_id: int
    incident_id: int
    building_id: int
    site_id: int
    primary_use: str | None
    start: datetime
    end: datetime
    duration_hours: float
    max_score: float
    priority: Priority
    priority_points: int
    category: str
    cat_forme: str
    cat_duree: str
    cat_portee: str
    cat_moment: str
    has_explanation: bool      # a successful explanation exists (any language)


class EventDetail(EventSummary):
    peak_time: datetime
    scored_hours: int
    missing_hours: float
    anomalous_hours: int
    seed_hours: int
    mean_score: float
    ratio_min: float | None
    ratio_mean: float | None
    ratio_max: float | None
    peak_meter_reading: float
    peak_mediane_ref: float
    peak_expected_reading: float | None
    reading_range: float
    flat_reading: bool
    site_buildings_affected: int
    site_share_affected: float
    priority_reasons: str
    points_shape: int
    points_duration: int
    points_scope: int
    points_score: int
    points_constant: int
    incident: IncidentSummary
    evidence: dict[str, Any] | None


class IncidentDetail(IncidentSummary):
    events: list[EventSummary]


class BuildingSummary(BaseModel):
    building_id: int
    site_id: int | None
    primary_use: str | None
    square_feet: int | None
    year_built: int | None
    floor_count: int | None
    n_events: int
    n_high: int
    max_priority: Priority | None


class BuildingDetail(BuildingSummary):
    events_by_priority: dict[str, int]
    readings_first: datetime | None
    readings_last: datetime | None
    readings_count: int                   # measured hours
    expected_hours: int                   # clock hours from the first to the last measured hour, inclusive
    coverage_ratio: float | None          # readings_count / expected_hours (None when there is no reading)


class ReadingPoint(BaseModel):
    ts: datetime                       # hourly: the hour; daily: the day at 00:00 (local time)
    meter_reading: float | None        # daily: mean of the measured hours
    mediane_ref: float | None          # usual level: median of the previous 28 days
    expected_reading: float | None     # median of the same hour of the week over the 4 previous weeks
    score: float | None                # daily: maximum of the day
    n_hours: int                       # hourly: 1; daily: hours actually measured that day
    expected_hours: int                # hourly: 1; daily: clock hours of that day inside the coverage window
    partial: bool                      # daily: True when the day is cut by the window or by the series boundaries


class Gap(BaseModel):
    """A run of consecutive unmeasured hours between two measured hours. Draw it as a break, never as zero."""
    start: datetime                    # first missing hour
    end: datetime                      # last missing hour (inclusive)
    hours: int


class Coverage(BaseModel):
    window_start: datetime | None      # effective window: requested range limited to the measured series
    window_end: datetime | None
    measured_hours: int
    expected_hours: int                # clock hours in the window, inclusive
    ratio: float | None                # measured_hours / expected_hours (None when the window is empty)


class ReadingsResponse(BaseModel):
    building_id: int
    resolution: Literal["hourly", "daily"]
    points: list[ReadingPoint]         # measured hours only: a missing hour has no point
    gaps: list[Gap]                    # gaps between measured hours, whatever the resolution
    coverage: Coverage


class EventWindow(BaseModel):
    event: EventSummary
    peak_time: datetime
    window_start: datetime             # requested window (event start - before_hours ... event end + after_hours)
    window_end: datetime
    points: list[ReadingPoint]
    gaps: list[Gap]
    coverage: Coverage


class RunInfo(ORMModel):
    id: int
    label: str
    created_at: datetime
    model: str | None
    threshold: float | None
    continue_threshold: float | None
    max_gap_hours: int | None
    evidence_schema_version: str | None


class Metric(BaseModel):
    """A ratio with its numerator and denominator spelled out."""
    value: float | None                # numerator / denominator, None when the denominator is 0
    numerator: float
    denominator: float
    definition: str


class Overview(BaseModel):
    run: RunInfo
    counts: dict[str, int]
    metrics: dict[str, Metric]
    events_by_priority: dict[str, int]
    incidents_by_priority: dict[str, int]
    events_by_shape: dict[str, int]
    period_start: datetime | None
    period_end: datetime | None
    readings: dict[str, Any] | None    # rows, buildings, coverage_ratio... computed at import time


class RulesResponse(BaseModel):
    run: RunInfo
    rules: dict[str, Any] | None


class ComponentStatus(BaseModel):
    status: Literal["ok", "error", "not_configured"]
    detail: str | None = None


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    components: dict[str, ComponentStatus]


# ---- explanations ---------------------------------------------------------------------------------

Language = Literal["fr", "en"]
ExplanationStatus = Literal["not_generated", "ok", "ok_with_issues", "provider_error", "validation_error"]


class ExplanationCheck(BaseModel):
    action: str
    reason: str


class ExplanationContent(BaseModel):
    summary: str
    observations: list[str]
    cannot_conclude: str
    checks: list[ExplanationCheck]
    reliability_note: str | None = None


class ExplanationIssue(BaseModel):
    code: str                  # number_not_in_evidence, causal_claim, unknown_source_reference...
    detail: str


class ExplanationSourceOut(BaseModel):
    label: str                 # "A", "B"...: the letter the explanation uses to cite this passage
    rank: int
    doc_id: str
    title: str
    url: str | None
    page: int                  # page number in the PDF file (from 1), not the number printed on the page
    score: float               # similarity, not a probability
    excerpt: str | None
    cited: bool                # True when the explanation text cites this passage


class ExplanationFacts(BaseModel):
    """Always read from Phase 3 (table events), never from the LLM."""
    priority: Priority
    priority_points: int
    max_score: float


class ExplanationOut(BaseModel):
    id: int | None = None                  # None while nothing is stored (status not_generated)
    event_id: int
    language: Language
    status: ExplanationStatus
    prompt_version: str | None = None
    model: str | None = None
    content: ExplanationContent | None = None
    issues: list[ExplanationIssue] = []
    sources: list[ExplanationSourceOut] = []
    retrieval_query: str | None = None
    retrieval_note: str | None = None      # why there are no sources, when that is the case
    error_message: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    latency_seconds: float | None = None
    created_at: datetime | None = None
    facts: ExplanationFacts


class ExplanationSummary(BaseModel):
    """One line of an explanation list: enough to build a table, without the full text and the sources."""
    explanation_id: int | None             # None: the event has no stored explanation (status not_generated)
    event_id: int
    incident_id: int
    building_id: int
    priority: Priority                     # Phase 3 values, read from the event
    priority_points: int
    language: Language
    status: ExplanationStatus
    prompt_version: str | None = None
    model: str | None = None
    summary: str | None = None             # `summary` of the explanation, when there is one
    n_sources: int = 0                     # passages retrieved for it
    n_cited: int = 0                       # passages the explanation text actually cites
    n_issues: int = 0                      # problems found by the validator
    created_at: datetime | None = None


class IncidentExplanations(BaseModel):
    """Explanations of every event of an incident, missing ones included (status not_generated)."""
    incident_id: int
    language: Language
    total_events: int
    explained_events: int                  # events with a successful explanation (ok or ok_with_issues)
    items: list[ExplanationSummary]


# ---- overview/timeline and overview/by-use -------------------------------------------------------

class PriorityCounts(BaseModel):
    faible: int = 0
    moyenne: int = 0
    haute: int = 0


class TimelineBucket(BaseModel):
    bucket_start: datetime             # inclusive, local time
    bucket_end: datetime               # exclusive: the start of the next bucket
    hours_in_bucket: int               # clock hours between bucket_start and bucket_end
    hours_in_window: int               # of these, hours inside the data window (first to last measured hour)
    partial: bool                      # hours_in_window < hours_in_bucket: the bucket is cut by the data window
    measured_hours: int                # building-hours actually measured in the bucket (denominator of the rate)
    events_total: int
    events_by_priority: PriorityCounts
    events_per_1000_measured_hours: float | None    # events_total / measured_hours * 1000, None when measured_hours = 0


class Timeline(BaseModel):
    bucket: Literal["day", "week", "month"]
    definition: str
    window_start: datetime | None      # data window used: measured series (or events) limited by start_from / start_to
    window_end: datetime | None
    total_events: int
    buckets: list[TimelineBucket]      # consecutive, empty buckets included (zero events is information)


class UseBreakdown(BaseModel):
    primary_use: str | None            # None: the building has no usage in the data
    label: str                         # primary_use, or "(unknown)"
    buildings: int                     # buildings of this usage (denominator of events_per_building)
    buildings_with_events: int
    events: int
    events_by_priority: PriorityCounts
    share_of_events: float | None      # events / total_events
    events_per_building: float | None  # events / buildings
    measured_hours: int
    events_per_1000_measured_hours: float | None
    mean_hourly_reading: float | None  # sum of meter_reading / measured_hours, in the meters' original unit


class ByUse(BaseModel):
    definition: str
    total_events: int
    total_buildings: int
    items: list[UseBreakdown]
