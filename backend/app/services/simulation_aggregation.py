"""Build simulation events and incidents from persisted hourly inference scores."""

from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from datetime import datetime
from typing import TypeVar

import numpy as np
import pandas as pd
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from backend.app.db.models import (
    Building,
    HourlyReading,
    PipelineRun,
    SimulationEvent,
    SimulationIncident,
    SimulationRun,
    SimulationScore,
)
from backend.app.domain.labels import (
    DUREES,
    FORMES,
    MOMENTS,
    PORTEES,
    PRIORITIES,
)


class SimulationAggregationError(RuntimeError):
    """Simulation scores cannot be converted into valid event and incident records."""


@dataclass(frozen=True)
class CategoryRules:
    short_max_hours: int = 6
    stop_ratio: float = 0.05
    deep_drop_ratio: float = 0.25
    partial_drop_ratio: float = 0.75
    spike_ratio: float = 1.5
    site_majority_share: float = 0.8
    site_majority_min_buildings: int = 3
    site_several_share: float = 0.2
    site_several_min_buildings: int = 2
    multi_day_hours: int = 24
    night_start_hour: int = 22
    night_end_hour: int = 6
    flat_min_hours: int = 6
    flat_tolerance: float = 1e-6


@dataclass(frozen=True)
class PriorityRules:
    shape_points: dict[str, int] = field(default_factory=lambda: {
        FORMES[0]: 3,
        FORMES[1]: 2,
        FORMES[3]: 2,
        FORMES[2]: 1,
        FORMES[4]: 0,
        FORMES[5]: 0,
    })
    duration_points: dict[str, int] = field(default_factory=lambda: {
        DUREES[0]: 0, DUREES[1]: 1, DUREES[2]: 2,
    })
    scope_points: dict[str, int] = field(default_factory=lambda: {
        PORTEES[2]: 0, PORTEES[1]: 1, PORTEES[0]: 2,
    })
    high_score: float = 0.98
    confidence_points: int = 1
    constant_points: int = 1
    high_min_points: int = 5
    medium_min_points: int = 3


RulesT = TypeVar("RulesT", CategoryRules, PriorityRules)


def persist_simulation_aggregates(
    session: Session,
    run: SimulationRun,
    *,
    threshold: float,
) -> tuple[int, int]:
    """Persist all event and incident summaries in the final score transaction."""
    source_run = session.get(PipelineRun, run.source_run_id)
    if source_run is None:
        raise SimulationAggregationError(
            f"Source pipeline run {run.source_run_id} no longer exists."
        )

    score_count = session.scalar(
        select(func.count())
        .select_from(SimulationScore)
        .where(SimulationScore.simulation_run_id == run.id)
    ) or 0
    if score_count == 0:
        run.incident_count = 0
        return 0, 0

    rows = session.execute(
        select(
            SimulationScore.building_id,
            SimulationScore.ts.label("timestamp"),
            SimulationScore.score,
            HourlyReading.meter_reading,
            HourlyReading.mediane_ref,
            HourlyReading.expected_reading,
            Building.site_id,
        )
        .join(
            HourlyReading,
            and_(
                HourlyReading.run_id == run.source_run_id,
                HourlyReading.building_id == SimulationScore.building_id,
                HourlyReading.ts == SimulationScore.ts,
            ),
        )
        .join(Building, Building.building_id == SimulationScore.building_id)
        .where(SimulationScore.simulation_run_id == run.id)
        .order_by(SimulationScore.building_id, SimulationScore.ts)
    ).mappings().all()
    if len(rows) != score_count:
        raise SimulationAggregationError(
            "One or more persisted scores have no matching source reading and building metadata."
        )

    scores = pd.DataFrame(rows)
    events, incidents = build_simulation_aggregates(
        scores,
        threshold=threshold,
        max_event_gap_hours=source_run.max_gap_hours or 0,
        period_start=run.period_start,
        period_end=run.period_end,
        site_sizes=_site_sizes(session, run.source_run_id),
        rules=source_run.rules,
    )
    if events.empty:
        run.incident_count = 0
        return 0, 0

    incident_ids: dict[int, int] = {}
    for row in incidents.to_dict("records"):
        local_id = int(row["incident_id"])
        incident = SimulationIncident(
            simulation_run_id=run.id,
            site_id=int(row["site_id"]),
            period_start=row["start"].to_pydatetime(),
            period_end=row["end"].to_pydatetime(),
            duration_hours=float(row["duration_hours"]),
            n_events=int(row["n_events"]),
            n_buildings=int(row["n_buildings"]),
            total_event_hours=float(row["total_event_hours"]),
            max_score=float(row["max_score"]),
            priority_points=int(row["priority_points"]),
            priority=str(row["priority"]),
            is_partial=bool(row["is_partial"]),
        )
        session.add(incident)
        session.flush()
        incident_ids[local_id] = incident.id

    for row in events.to_dict("records"):
        session.add(SimulationEvent(
            simulation_run_id=run.id,
            incident_id=incident_ids[int(row["incident_id"])],
            building_id=int(row["building_id"]),
            site_id=int(row["site_id"]),
            period_start=row["start"].to_pydatetime(),
            period_end=row["end"].to_pydatetime(),
            peak_time=row["peak_time"].to_pydatetime(),
            duration_hours=float(row["duration_hours"]),
            scored_hours=int(row["scored_hours"]),
            missing_hours=float(row["missing_hours"]),
            anomalous_hours=int(row["anomalous_hours"]),
            seed_hours=int(row["seed_hours"]),
            max_score=float(row["max_score"]),
            mean_score=float(row["mean_score"]),
            ratio_min=_nullable_float(row["ratio_min"]),
            ratio_mean=_nullable_float(row["ratio_mean"]),
            ratio_max=_nullable_float(row["ratio_max"]),
            category=str(row["category"]),
            priority_points=int(row["priority_points"]),
            priority=str(row["priority"]),
            is_partial=bool(row["is_partial"]),
        ))

    session.flush()
    run.incident_count = len(incidents)
    return len(events), len(incidents)


def build_simulation_aggregates(
    scores: pd.DataFrame,
    *,
    threshold: float,
    max_event_gap_hours: int,
    period_start: datetime,
    period_end: datetime,
    site_sizes: Mapping[int, int],
    rules: dict | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply the Phase 3 event, category, priority, and incident rules to replay scores."""
    required = {
        "building_id", "timestamp", "score", "meter_reading",
        "mediane_ref", "expected_reading", "site_id",
    }
    missing = sorted(required - set(scores.columns))
    if missing:
        raise SimulationAggregationError(f"Aggregation input is missing columns: {missing}.")

    scores = scores.copy()
    scores["ratio_expected"] = _ratio_to_expected(scores)
    events = _build_events(
        scores,
        threshold=threshold,
        max_gap_hours=max_event_gap_hours,
        period_start=period_start,
        period_end=period_end,
    )
    if events.empty:
        return events, pd.DataFrame()

    events = _categorize_events(
        events,
        pd.Series(site_sizes, dtype="int64"),
        _rules(rules, "categories", CategoryRules),
    )
    events = _prioritize_events(events, _rules(rules, "priority", PriorityRules))
    events = _add_incident_ids(events)
    incidents = _summarize_incidents(events, period_start, period_end)
    return events, incidents


def _site_sizes(session: Session, source_run_id: int) -> dict[int, int]:
    return {
        int(site_id): int(count)
        for site_id, count in session.execute(
            select(Building.site_id, func.count(func.distinct(HourlyReading.building_id)))
            .join(Building, Building.building_id == HourlyReading.building_id)
            .where(
                HourlyReading.run_id == source_run_id,
                Building.site_id.is_not(None),
            )
            .group_by(Building.site_id)
        )
    }


def _ratio_to_expected(scores: pd.DataFrame) -> pd.Series:
    expected = scores["expected_reading"].astype("float64")
    floor = 0.10 * scores["mediane_ref"].fillna(0).astype("float64")
    reading = scores["meter_reading"].astype("float64")
    if np.isinf(expected.to_numpy()).any() or np.isinf(floor.to_numpy()).any():
        raise SimulationAggregationError("Source readings contain infinite reference values.")

    tiny_reference = expected < floor
    normal = reading / expected.where(expected > 0)
    safe_floor = floor.where(floor > 0)
    floored = np.maximum(reading, floor) / safe_floor
    return pd.Series(np.where(tiny_reference, floored, normal), index=scores.index)


def _build_events(
    scores: pd.DataFrame,
    *,
    threshold: float,
    max_gap_hours: int,
    period_start: datetime,
    period_end: datetime,
) -> pd.DataFrame:
    if max_gap_hours < 0:
        raise SimulationAggregationError("The source event gap must be non-negative.")
    if scores.duplicated(["building_id", "timestamp"]).any():
        raise SimulationAggregationError("Duplicate simulation scores exist for a building and timestamp.")

    ordered = scores.sort_values(["building_id", "timestamp"]).reset_index(drop=True).copy()
    ordered["position"] = np.arange(len(ordered))
    flagged = ordered.loc[ordered["score"] >= threshold].copy()
    if flagged.empty:
        return pd.DataFrame()

    gap = (
        flagged.groupby("building_id")["timestamp"]
        .diff()
        .dt.total_seconds()
        .div(3600)
        .sub(1)
    )
    flagged["event_id"] = (gap.isna() | (gap > max_gap_hours)).cumsum()

    grouped = flagged.groupby("event_id", sort=True)
    events = grouped.agg(
        building_id=("building_id", "first"),
        site_id=("site_id", "first"),
        start=("timestamp", "min"),
        end=("timestamp", "max"),
        first_position=("position", "min"),
        last_position=("position", "max"),
        anomalous_hours=("timestamp", "size"),
        seed_hours=("timestamp", "size"),
        max_score=("score", "max"),
        mean_score=("score", "mean"),
        ratio_min=("ratio_expected", "min"),
        ratio_mean=("ratio_expected", "mean"),
        ratio_max=("ratio_expected", "max"),
        reading_min=("meter_reading", "min"),
        reading_max=("meter_reading", "max"),
    )
    peaks = flagged.loc[grouped["score"].idxmax()].set_index("event_id")
    events["peak_time"] = peaks["timestamp"]
    events["duration_hours"] = (
        (events["end"] - events["start"]).dt.total_seconds() / 3600 + 1
    )
    events["scored_hours"] = events["last_position"] - events["first_position"] + 1
    events["missing_hours"] = events["duration_hours"] - events["scored_hours"]
    events["reading_range"] = events["reading_max"] - events["reading_min"]
    events["is_partial"] = (
        (events["start"] == period_start) | (events["end"] == period_end)
    )
    events = events.drop(
        columns=["first_position", "last_position", "reading_min", "reading_max"]
    ).reset_index(names="event_id")
    events["event_id"] = np.arange(1, len(events) + 1)

    if events["site_id"].isna().any():
        raise SimulationAggregationError("A simulated event has no source site_id.")
    return events


def _categorize_events(
    events: pd.DataFrame,
    site_sizes: pd.Series,
    rules: CategoryRules,
) -> pd.DataFrame:
    events = events.copy()
    if events.empty:
        return events.assign(
            cat_duree=pd.Series(dtype=object),
            cat_forme=pd.Series(dtype=object),
            cat_portee=pd.Series(dtype=object),
            cat_moment=pd.Series(dtype=object),
            flat_reading=pd.Series(dtype=bool),
            category=pd.Series(dtype=object),
        )

    duration = events["duration_hours"]
    events["cat_duree"] = np.select(
        [duration <= 1, duration <= rules.short_max_hours],
        [DUREES[0], DUREES[1]],
        default=DUREES[2],
    )
    low, high = events["ratio_min"], events["ratio_max"]
    events["cat_forme"] = np.select(
        [
            low.isna() | high.isna(),
            low < rules.stop_ratio,
            low < rules.deep_drop_ratio,
            low < rules.partial_drop_ratio,
            high >= rules.spike_ratio,
        ],
        [FORMES[5], FORMES[0], FORMES[1], FORMES[2], FORMES[3]],
        default=FORMES[4],
    )

    affected = _buildings_affected(events)
    sizes = events["site_id"].map(site_sizes)
    if sizes.isna().any() or (sizes <= 0).any():
        raise SimulationAggregationError("A simulated event's source site has no known buildings.")
    events["site_buildings_affected"] = affected.to_numpy()
    events["site_share_affected"] = (affected / sizes).to_numpy()
    count, share = events["site_buildings_affected"], events["site_share_affected"]
    events["cat_portee"] = np.select(
        [
            (count >= rules.site_majority_min_buildings) & (share >= rules.site_majority_share),
            (count >= rules.site_several_min_buildings) & (share >= rules.site_several_share),
        ],
        [PORTEES[0], PORTEES[1]],
        default=PORTEES[2],
    )

    peak = pd.to_datetime(events["peak_time"])
    hour, weekday = peak.dt.hour, peak.dt.dayofweek
    is_night = (hour >= rules.night_start_hour) | (hour < rules.night_end_hour)
    events["cat_moment"] = np.select(
        [duration > rules.multi_day_hours, weekday >= 5, is_night],
        [MOMENTS[0], MOMENTS[1], MOMENTS[2]],
        default=MOMENTS[3],
    )
    events["flat_reading"] = (
        (events["reading_range"] <= rules.flat_tolerance)
        & (duration >= rules.flat_min_hours)
    )
    events["category"] = (
        events["cat_forme"] + " · " + events["cat_duree"] + " · "
        + events["cat_portee"] + " · " + events["cat_moment"]
        + np.where(events["flat_reading"], " · valeur constante", "")
    )
    return events


def _buildings_affected(events: pd.DataFrame) -> pd.Series:
    columns = ["event_id", "site_id", "building_id", "start", "end"]
    pairs = events[columns].merge(events[columns], on="site_id", suffixes=("_a", "_b"))
    pairs = pairs[
        (pairs["start_a"] <= pairs["end_b"])
        & (pairs["start_b"] <= pairs["end_a"])
    ]
    counts = pairs.groupby("event_id_a")["building_id_b"].nunique()
    return events["event_id"].map(counts).astype(int)


def _prioritize_events(events: pd.DataFrame, rules: PriorityRules) -> pd.DataFrame:
    events = events.copy()
    if events.empty:
        events["priority_points"] = pd.Series(dtype=int)
        events["priority"] = pd.Series(dtype=object)
        return events

    points = (
        _points(events["cat_forme"], rules.shape_points, "cat_forme")
        + _points(events["cat_duree"], rules.duration_points, "cat_duree")
        + _points(events["cat_portee"], rules.scope_points, "cat_portee")
        + (events["max_score"] >= rules.high_score).astype(int) * rules.confidence_points
        + events["flat_reading"].fillna(False).astype(bool).astype(int) * rules.constant_points
    )
    events["priority_points"] = points
    events["priority"] = np.select(
        [points >= rules.high_min_points, points >= rules.medium_min_points],
        [PRIORITIES[2], PRIORITIES[1]],
        default=PRIORITIES[0],
    )
    return events


def _points(labels: pd.Series, table: Mapping[str, int], name: str) -> pd.Series:
    points = labels.map(table)
    if points.isna().any():
        unknown = sorted(set(labels[points.isna()].astype(str)))
        raise SimulationAggregationError(f"Unknown label(s) in {name}: {unknown}.")
    return points.astype(int)


def _add_incident_ids(events: pd.DataFrame) -> pd.DataFrame:
    order = events.sort_values(["site_id", "start", "end"])
    running_end = order.groupby("site_id")["end"].cummax()
    previous_end = running_end.groupby(order["site_id"]).shift()
    starts_new = previous_end.isna() | (
        order["start"] > previous_end
    )
    events = events.copy()
    events["incident_id"] = starts_new.cumsum().reindex(events.index).astype(int)
    return events


def _summarize_incidents(
    events: pd.DataFrame,
    period_start: datetime,
    period_end: datetime,
) -> pd.DataFrame:
    grouped = events.groupby("incident_id")
    incidents = pd.DataFrame({
        "site_id": grouped["site_id"].first(),
        "start": grouped["start"].min(),
        "end": grouped["end"].max(),
        "n_events": grouped["event_id"].size(),
        "n_buildings": grouped["building_id"].nunique(),
        "total_event_hours": grouped["duration_hours"].sum(),
        "max_score": grouped["max_score"].max(),
        "is_partial": grouped["is_partial"].any(),
    })
    incidents["duration_hours"] = (
        (incidents["end"] - incidents["start"]).dt.total_seconds() / 3600 + 1
    )
    top = (
        events.sort_values(["priority_points", "max_score"], ascending=False)
        .groupby("incident_id")
        .head(1)
        .set_index("incident_id")
    )
    incidents["priority_points"] = top["priority_points"]
    incidents["priority"] = top["priority"]
    incidents["is_partial"] = (
        incidents["is_partial"]
        | (incidents["start"] == period_start)
        | (incidents["end"] == period_end)
    )
    return (
        incidents.reset_index()
        .sort_values(["priority_points", "n_buildings"], ascending=False)
        .reset_index(drop=True)
    )


def _rules(
    config: dict | None,
    name: str,
    rule_type: type[RulesT],
) -> RulesT:
    if config is None:
        return rule_type()
    values = config.get(name, {})
    if not isinstance(values, dict):
        raise SimulationAggregationError(f"Source pipeline {name} rules must be an object.")
    allowed = {item.name for item in fields(rule_type)}
    unknown = sorted(set(values) - allowed)
    if unknown:
        raise SimulationAggregationError(
            f"Source pipeline {name} rules contain unsupported fields: {unknown}."
        )
    try:
        return rule_type(**values)
    except TypeError as exc:
        raise SimulationAggregationError(f"Invalid source pipeline {name} rules: {exc}") from exc


def _nullable_float(value: object) -> float | None:
    return None if pd.isna(value) else float(value)
