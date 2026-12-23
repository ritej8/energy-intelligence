"""PostgreSQL tables.

Everything derived from one Phase 3 export belongs to a `pipeline_runs` row, so a
new export never changes the meaning of an existing row (Phase 3 numbers its
events 1..n on every run). Timestamps are local site time: `timestamp without
time zone` everywhere, on purpose.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, Float, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text,
    UniqueConstraint, exists, func, select, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from backend.app.db.base import Base
from backend.app.domain.labels import DUREES, FORMES, MOMENTS, PORTEES, PRIORITIES

DOUBLE = Float(53)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class PipelineRun(Base):
    """One export of the Phase 3 pipeline (model, thresholds, rules, import statistics)."""

    __tablename__ = "pipeline_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(100), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    model: Mapped[str | None] = mapped_column(Text)
    threshold: Mapped[float | None] = mapped_column(DOUBLE)
    continue_threshold: Mapped[float | None] = mapped_column(DOUBLE)
    max_gap_hours: Mapped[int | None] = mapped_column(Integer)
    evidence_schema_version: Mapped[str | None] = mapped_column(String(20))
    rules: Mapped[dict | None] = mapped_column(JSONB)          # priority and category rules, as exported
    source_info: Mapped[dict | None] = mapped_column(JSONB)    # counts, coverage, warnings of the import

    __table_args__ = (
        # at most one active run
        Index("uq_pipeline_runs_single_active", "is_active", unique=True, postgresql_where=text("is_active")),
    )


class SimulationRun(Base):
    """One isolated replay of a historical pipeline run."""

    __tablename__ = "simulation_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_run_id: Mapped[int] = mapped_column(
        ForeignKey("pipeline_runs.id", ondelete="RESTRICT"), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    speed: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"), nullable=False)
    state: Mapped[str] = mapped_column(String(20), default="idle", server_default=text("'idle'"), nullable=False)
    last_processed_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))
    total_measurements: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    processed_measurements: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    scored_measurements: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    skipped_measurements: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    anomaly_count: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    incident_count: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    model: Mapped[str | None] = mapped_column(Text)
    model_sha256: Mapped[str | None] = mapped_column(String(64))
    preprocessing_version: Mapped[str | None] = mapped_column(String(40))
    feature_names: Mapped[list[str] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(40))
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("period_start <= period_end", name="period_order"),
        CheckConstraint("speed IN (1, 5, 10, 60)", name="speed_value"),
        CheckConstraint(_in("state", ("idle", "running", "paused", "completed", "failed", "stopped")),
                        name="state_label"),
        CheckConstraint(
            "total_measurements >= 0 AND processed_measurements >= 0 AND "
            "scored_measurements >= 0 AND skipped_measurements >= 0 AND "
            "anomaly_count >= 0 AND incident_count >= 0",
            name="nonnegative_counts"),
        Index("uq_simulation_runs_single_running", "state", unique=True,
              postgresql_where=text("state = 'running'")),
    )


class SimulationRunBuilding(Base):
    __tablename__ = "simulation_run_buildings"

    simulation_run_id: Mapped[int] = mapped_column(
        ForeignKey("simulation_runs.id", ondelete="CASCADE"), primary_key=True)
    building_id: Mapped[int] = mapped_column(
        ForeignKey("buildings.building_id", ondelete="RESTRICT"), primary_key=True)


class SimulationScore(Base):
    """Model outputs only; the source historical measurement is never copied or changed."""

    __tablename__ = "simulation_scores"

    simulation_run_id: Mapped[int] = mapped_column(primary_key=True)
    building_id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=False), primary_key=True)
    score: Mapped[float] = mapped_column(DOUBLE, nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["simulation_run_id", "building_id"],
            ["simulation_run_buildings.simulation_run_id", "simulation_run_buildings.building_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("score >= 0 AND score <= 1", name="probability_range"),
        Index("ix_simulation_scores_run_ts", "simulation_run_id", "ts", "building_id"),
    )


class SimulationSkip(Base):
    """A measured hour omitted because one or more model features were invalid."""

    __tablename__ = "simulation_skips"

    simulation_run_id: Mapped[int] = mapped_column(primary_key=True)
    building_id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=False), primary_key=True)
    invalid_features: Mapped[list[str]] = mapped_column(JSONB, nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["simulation_run_id", "building_id"],
            ["simulation_run_buildings.simulation_run_id", "simulation_run_buildings.building_id"],
            ondelete="CASCADE",
        ),
        Index("ix_simulation_skips_run_ts", "simulation_run_id", "ts", "building_id"),
    )


class SimulationIncident(Base):
    __tablename__ = "simulation_incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    simulation_run_id: Mapped[int] = mapped_column(
        ForeignKey("simulation_runs.id", ondelete="CASCADE"), nullable=False)
    site_id: Mapped[int] = mapped_column(Integer, nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    duration_hours: Mapped[float] = mapped_column(DOUBLE, nullable=False)
    n_events: Mapped[int] = mapped_column(Integer, nullable=False)
    n_buildings: Mapped[int] = mapped_column(Integer, nullable=False)
    total_event_hours: Mapped[float] = mapped_column(DOUBLE, nullable=False)
    max_score: Mapped[float | None] = mapped_column(DOUBLE)
    priority_points: Mapped[int] = mapped_column(Integer, nullable=False)
    priority: Mapped[str] = mapped_column(String(20), nullable=False)
    is_partial: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)

    __table_args__ = (
        CheckConstraint("period_start <= period_end", name="period_order"),
        CheckConstraint(_in("priority", PRIORITIES), name="priority_label"),
        UniqueConstraint("simulation_run_id", "id"),
        Index("ix_simulation_incidents_run_site_period_start", "simulation_run_id", "site_id", "period_start"),
    )


class SimulationEvent(Base):
    __tablename__ = "simulation_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    simulation_run_id: Mapped[int] = mapped_column(
        ForeignKey("simulation_runs.id", ondelete="CASCADE"), nullable=False)
    incident_id: Mapped[int | None] = mapped_column(Integer)
    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.building_id", ondelete="RESTRICT"), nullable=False)
    site_id: Mapped[int] = mapped_column(Integer, nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    peak_time: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    duration_hours: Mapped[float] = mapped_column(DOUBLE, nullable=False)
    scored_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    missing_hours: Mapped[float] = mapped_column(DOUBLE, nullable=False)
    anomalous_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    seed_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    max_score: Mapped[float] = mapped_column(DOUBLE, nullable=False)
    mean_score: Mapped[float] = mapped_column(DOUBLE, nullable=False)
    ratio_min: Mapped[float | None] = mapped_column(DOUBLE)
    ratio_mean: Mapped[float | None] = mapped_column(DOUBLE)
    ratio_max: Mapped[float | None] = mapped_column(DOUBLE)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    priority_points: Mapped[int] = mapped_column(Integer, nullable=False)
    priority: Mapped[str] = mapped_column(String(20), nullable=False)
    is_partial: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["simulation_run_id", "incident_id"],
            ["simulation_incidents.simulation_run_id", "simulation_incidents.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("period_start <= period_end", name="period_order"),
        CheckConstraint(_in("priority", PRIORITIES), name="priority_label"),
        UniqueConstraint("simulation_run_id", "building_id", "period_start"),
        Index("ix_simulation_events_run_building_period_start", "simulation_run_id", "building_id", "period_start"),
        Index("ix_simulation_events_run_site", "simulation_run_id", "site_id"),
    )


class Building(Base):
    """Descriptive data of a building. Optional columns stay NULL when the source has no value."""

    __tablename__ = "buildings"

    building_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    site_id: Mapped[int | None] = mapped_column(Integer, index=True)
    primary_use: Mapped[str | None] = mapped_column(Text)
    square_feet: Mapped[int | None] = mapped_column(Integer)
    year_built: Mapped[int | None] = mapped_column(Integer)
    floor_count: Mapped[int | None] = mapped_column(Integer)


class HourlyReading(Base):
    """One measured hour. Hours without a measurement have no row (a gap is not a zero)."""

    __tablename__ = "hourly_readings"

    run_id: Mapped[int] = mapped_column(ForeignKey("pipeline_runs.id", ondelete="CASCADE"), primary_key=True)
    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.building_id"), primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=False), primary_key=True)
    meter_reading: Mapped[float] = mapped_column(DOUBLE)
    mediane_ref: Mapped[float | None] = mapped_column(DOUBLE)        # usual level: median of the previous 28 days
    expected_reading: Mapped[float | None] = mapped_column(DOUBLE)   # median of the same hour of the week, 4 previous weeks
    score: Mapped[float | None] = mapped_column(DOUBLE)              # anomaly score of the detector


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("pipeline_runs.id", ondelete="CASCADE"))
    export_incident_id: Mapped[int] = mapped_column(Integer)           # `incident_id` of the Phase 3 export
    site_id: Mapped[int] = mapped_column(Integer)
    start: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    end: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    n_events: Mapped[int] = mapped_column(Integer)
    n_buildings: Mapped[int] = mapped_column(Integer)
    total_event_hours: Mapped[float] = mapped_column(DOUBLE)
    duration_hours: Mapped[float] = mapped_column(DOUBLE)
    max_score: Mapped[float | None] = mapped_column(DOUBLE)
    site_share_affected: Mapped[float | None] = mapped_column(DOUBLE)
    main_event_export_id: Mapped[int] = mapped_column(Integer)
    main_category: Mapped[str | None] = mapped_column(Text)
    priority_points: Mapped[int] = mapped_column(Integer)
    priority: Mapped[str] = mapped_column(String(20))

    events: Mapped[list["Event"]] = relationship(
        back_populates="incident",
        order_by=lambda: (Event.priority_points.desc(), Event.max_score.desc(), Event.id),
    )

    __table_args__ = (
        UniqueConstraint("run_id", "export_incident_id"),
        Index("ix_incidents_run_priority", "run_id", "priority_points"),
        Index("ix_incidents_run_site_start", "run_id", "site_id", "start"),
        CheckConstraint(_in("priority", PRIORITIES), name="priority_label"),
    )


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("pipeline_runs.id", ondelete="CASCADE"))
    export_event_id: Mapped[int] = mapped_column(Integer)              # `event_id` of the Phase 3 export
    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.building_id"))
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"))
    site_id: Mapped[int] = mapped_column(Integer)
    primary_use: Mapped[str | None] = mapped_column(Text)

    start: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    end: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    peak_time: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    duration_hours: Mapped[float] = mapped_column(DOUBLE)
    scored_hours: Mapped[int] = mapped_column(Integer)
    missing_hours: Mapped[float] = mapped_column(DOUBLE)
    anomalous_hours: Mapped[int] = mapped_column(Integer)
    seed_hours: Mapped[int] = mapped_column(Integer)

    max_score: Mapped[float] = mapped_column(DOUBLE)
    mean_score: Mapped[float] = mapped_column(DOUBLE)

    # NULL = no reference available; never replaced by 0
    ratio_min: Mapped[float | None] = mapped_column(DOUBLE)
    ratio_mean: Mapped[float | None] = mapped_column(DOUBLE)
    ratio_max: Mapped[float | None] = mapped_column(DOUBLE)
    peak_meter_reading: Mapped[float] = mapped_column(DOUBLE)
    peak_mediane_ref: Mapped[float] = mapped_column(DOUBLE)
    peak_expected_reading: Mapped[float | None] = mapped_column(DOUBLE)
    reading_range: Mapped[float] = mapped_column(DOUBLE)

    cat_duree: Mapped[str] = mapped_column(String(40))
    cat_forme: Mapped[str] = mapped_column(String(40))
    cat_portee: Mapped[str] = mapped_column(String(40))
    cat_moment: Mapped[str] = mapped_column(String(40))
    flat_reading: Mapped[bool] = mapped_column(Boolean)
    category: Mapped[str] = mapped_column(Text)
    site_buildings_affected: Mapped[int] = mapped_column(Integer)
    site_share_affected: Mapped[float] = mapped_column(DOUBLE)

    priority_points: Mapped[int] = mapped_column(Integer)
    priority: Mapped[str] = mapped_column(String(20))
    priority_reasons: Mapped[str] = mapped_column(Text)
    points_shape: Mapped[int] = mapped_column(Integer)
    points_duration: Mapped[int] = mapped_column(Integer)
    points_scope: Mapped[int] = mapped_column(Integer)
    points_score: Mapped[int] = mapped_column(Integer)
    points_constant: Mapped[int] = mapped_column(Integer)

    incident: Mapped[Incident] = relationship(back_populates="events")
    evidence_row: Mapped["EventEvidence | None"] = relationship(
        back_populates="event", uselist=False, cascade="all, delete-orphan", passive_deletes=True)

    @property
    def evidence(self) -> dict | None:
        return self.evidence_row.evidence if self.evidence_row is not None else None

    __table_args__ = (
        UniqueConstraint("run_id", "export_event_id"),
        UniqueConstraint("run_id", "building_id", "start"),
        Index("ix_events_run_priority", "run_id", "priority"),
        Index("ix_events_run_building_start", "run_id", "building_id", "start"),
        Index("ix_events_run_site", "run_id", "site_id"),
        Index("ix_events_incident", "incident_id"),
        CheckConstraint(_in("priority", PRIORITIES), name="priority_label"),
        CheckConstraint(_in("cat_duree", DUREES), name="cat_duree_label"),
        CheckConstraint(_in("cat_forme", FORMES), name="cat_forme_label"),
        CheckConstraint(_in("cat_portee", PORTEES), name="cat_portee_label"),
        CheckConstraint(_in("cat_moment", MOMENTS), name="cat_moment_label"),
        CheckConstraint(
            "points_shape + points_duration + points_scope + points_score + points_constant = priority_points",
            name="points_add_up"),
    )


class EventEvidence(Base):
    """The Phase 3 evidence record, kept whole: it is the exact input given to the LLM."""

    __tablename__ = "event_evidence"

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    schema_version: Mapped[str] = mapped_column(String(20))
    evidence: Mapped[dict] = mapped_column(JSONB)
    sha256: Mapped[str] = mapped_column(String(64))

    event: Mapped[Event] = relationship(back_populates="evidence_row")


class Explanation(Base):
    """LLM explanation of one event (generated on demand, then cached)."""

    __tablename__ = "explanations"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    language: Mapped[str] = mapped_column(String(10))
    prompt_version: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30))
    content: Mapped[dict | None] = mapped_column(JSONB)            # the validated Explanation schema
    model: Mapped[str | None] = mapped_column(Text)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    total_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_seconds: Mapped[float | None] = mapped_column(DOUBLE)
    issues: Mapped[list | None] = mapped_column(JSONB)             # [{"code": ..., "detail": ...}]
    error_message: Mapped[str | None] = mapped_column(Text)
    retrieval_query: Mapped[str | None] = mapped_column(Text)      # what was searched in the corpus
    retrieval_note: Mapped[str | None] = mapped_column(Text)       # why there are no sources, when that is the case
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    sources: Mapped[list["ExplanationSource"]] = relationship(
        back_populates="explanation", order_by="ExplanationSource.rank", cascade="all, delete-orphan",
        passive_deletes=True)

    __table_args__ = (
        UniqueConstraint("event_id", "language", "prompt_version"),
        CheckConstraint(
            "status IN ('ok', 'ok_with_issues', 'provider_error', 'validation_error')", name="status_label"),
    )


class ExplanationSource(Base):
    """Frozen copy of a RAG hit used for an explanation (the vector store may be rebuilt later)."""

    __tablename__ = "explanation_sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    explanation_id: Mapped[int] = mapped_column(ForeignKey("explanations.id", ondelete="CASCADE"), index=True)
    rank: Mapped[int] = mapped_column(Integer)
    chunk_id: Mapped[str] = mapped_column(Text)
    doc_id: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    page: Mapped[int] = mapped_column(Integer)        # page number in the PDF file, from 1 (not the printed number)
    score: Mapped[float] = mapped_column(DOUBLE)      # 1 - cosine distance; not a probability
    excerpt: Mapped[str | None] = mapped_column(Text)
    cited: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))   # cited in the explanation text

    explanation: Mapped[Explanation] = relationship(back_populates="sources")


# The representative event of an incident, as the surrogate id of `events`
# (no foreign key: events already point to incidents).
Incident.__mapper__.add_property(
    "main_event_id",
    column_property(
        select(Event.id)
        .where(Event.run_id == Incident.run_id, Event.export_event_id == Incident.main_event_export_id)
        .correlate(Incident)
        .scalar_subquery()
    ),
)


# True when the event has a successful explanation, in any language. Computed on the fly (EXISTS): no column.
Event.__mapper__.add_property(
    "has_explanation",
    column_property(
        exists().where(Explanation.event_id == Event.id, Explanation.status.in_(("ok", "ok_with_issues")))
        .correlate_except(Explanation)
    ),
)
