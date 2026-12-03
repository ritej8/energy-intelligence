"""Consistency checks run before anything is written to PostgreSQL.

Errors (ImportCheckError) stop the import; warnings are returned and kept in the
run's `source_info`. Missing values are never filled in: NaN stays NULL.
"""

import math
import re

import pandas as pd

from backend.app.domain.labels import DUREES, FORMES, MOMENTS, PORTEES, PRIORITIES


class ImportCheckError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("Import checks failed:\n- " + "\n- ".join(errors))


EVENT_COLUMNS = (
    "event_id", "building_id", "start", "end", "duration_hours", "scored_hours", "missing_hours",
    "anomalous_hours", "seed_hours", "max_score", "mean_score", "peak_time", "site_id", "primary_use",
    "ratio_min", "ratio_mean", "ratio_max", "peak_meter_reading", "peak_mediane_ref", "peak_expected_reading",
    "reading_range", "cat_duree", "cat_forme", "site_buildings_affected", "site_share_affected", "cat_portee",
    "cat_moment", "flat_reading", "category", "priority_points", "priority", "priority_reasons", "incident_id",
)
EVENT_NULLABLE = {"ratio_min", "ratio_mean", "ratio_max", "peak_expected_reading", "primary_use"}

INCIDENT_COLUMNS = (
    "incident_id", "site_id", "start", "end", "n_events", "n_buildings", "total_event_hours",
    "duration_hours", "max_score", "site_share_affected", "main_event_id", "main_category",
    "priority_points", "priority",
)
INCIDENT_NULLABLE = {"max_score", "site_share_affected", "main_category"}

_REASONS = re.compile(r"^forme \+(\d+), durée \+(\d+), portée \+(\d+), score \+(\d+), constante \+(\d+)$")
TOLERANCE = 1e-3     # evidence values are rounded to 3 decimals


def parse_priority_reasons(text: str) -> dict[str, int] | None:
    """'forme +3, durée +2, portée +1, score +1, constante +0' -> five integers (None if the format differs)."""
    match = _REASONS.match(text.strip()) if isinstance(text, str) else None
    if not match:
        return None
    shape, duration, scope, score, constant = (int(g) for g in match.groups())
    return {"points_shape": shape, "points_duration": duration, "points_scope": scope,
            "points_score": score, "points_constant": constant}


def _missing_columns(df: pd.DataFrame, expected: tuple[str, ...], name: str) -> list[str]:
    missing = [c for c in expected if c not in df.columns]
    return [f"{name}: missing column(s) {missing}"] if missing else []


def _unknown_labels(series: pd.Series, allowed: tuple[str, ...], name: str) -> list[str]:
    unknown = sorted(set(series.dropna().astype(str)) - set(allowed))
    return [f"events.{name}: unknown label(s) {unknown}"] if unknown else []


def _whole_numbers(series: pd.Series, name: str) -> list[str]:
    values = series.dropna()
    if not (values == values.round()).all():
        return [f"{name}: contains non-integer values"]
    return []


def check_events(events: pd.DataFrame) -> list[str]:
    errors = _missing_columns(events, EVENT_COLUMNS, "events")
    if errors:
        return errors
    if events["event_id"].duplicated().any():
        errors.append("events: duplicated event_id")
    for column in EVENT_COLUMNS:
        if column not in EVENT_NULLABLE:
            n = int(events[column].isna().sum())
            if n:
                errors.append(f"events.{column}: {n} missing value(s) in a column that must be complete")
    errors += _unknown_labels(events["priority"], PRIORITIES, "priority")
    errors += _unknown_labels(events["cat_duree"], DUREES, "cat_duree")
    errors += _unknown_labels(events["cat_forme"], FORMES, "cat_forme")
    errors += _unknown_labels(events["cat_portee"], PORTEES, "cat_portee")
    errors += _unknown_labels(events["cat_moment"], MOMENTS, "cat_moment")
    errors += _whole_numbers(events["site_id"], "events.site_id")
    parsed = events["priority_reasons"].map(parse_priority_reasons)
    n_bad = int(parsed.isna().sum())
    if n_bad:
        errors.append(f"events.priority_reasons: {n_bad} value(s) do not match the expected format")
    else:
        total = parsed.map(lambda d: sum(d.values()))
        n_sum = int((total != events["priority_points"]).sum())
        if n_sum:
            errors.append(f"events: priority_points differs from the sum of its reasons for {n_sum} event(s)")
    return errors


def check_incidents(incidents: pd.DataFrame, events: pd.DataFrame) -> list[str]:
    errors = _missing_columns(incidents, INCIDENT_COLUMNS, "incidents")
    if errors:
        return errors
    if incidents["incident_id"].duplicated().any():
        errors.append("incidents: duplicated incident_id")
    for column in INCIDENT_COLUMNS:
        if column not in INCIDENT_NULLABLE and incidents[column].isna().any():
            errors.append(f"incidents.{column}: missing value(s) in a column that must be complete")
    errors += [e.replace("events.", "incidents.") for e in _unknown_labels(incidents["priority"], PRIORITIES, "priority")]
    errors += _whole_numbers(incidents["site_id"], "incidents.site_id")
    known = set(incidents["incident_id"])
    orphan = sorted(set(events["incident_id"]) - known)
    if orphan:
        errors.append(f"events refer to {len(orphan)} unknown incident(s), for example {orphan[:5]}")
    empty = sorted(known - set(events["incident_id"]))
    if empty:
        errors.append(f"{len(empty)} incident(s) have no event, for example {empty[:5]}")
    missing_main = sorted(set(incidents["main_event_id"]) - set(events["event_id"]))
    if missing_main:
        errors.append(f"{len(missing_main)} incident(s) point to an unknown main event")
    return errors


def _same(a, b) -> bool:
    a_none = a is None or (isinstance(a, float) and math.isnan(a))
    b_none = b is None or (isinstance(b, float) and math.isnan(b))
    if a_none or b_none:
        return a_none and b_none
    return abs(float(a) - float(b)) <= TOLERANCE


def check_evidence(events: pd.DataFrame, evidence: list[dict]) -> list[str]:
    """Every event has exactly one evidence record, and the two agree."""
    errors: list[str] = []
    ids = [r.get("event_id") for r in evidence]
    if len(ids) != len(set(ids)):
        errors.append("evidence: duplicated event_id")
    if set(ids) != set(events["event_id"]):
        missing = len(set(events["event_id"]) - set(ids))
        extra = len(set(ids) - set(events["event_id"]))
        errors.append(f"evidence and events do not match ({missing} event(s) without evidence, {extra} evidence without event)")
        return errors
    by_id = {r["event_id"]: r for r in evidence}
    problems: list[str] = []
    for row in events.itertuples(index=False):
        ev = by_id[row.event_id]
        checks = {
            "building_id": ev["building"]["building_id"] == row.building_id,
            "incident_id": ev["incident_id"] == row.incident_id,
            "start": ev["period"]["start"] == row.start.isoformat(),
            "end": ev["period"]["end"] == row.end.isoformat(),
            "priority": ev["priority"]["level"] == row.priority and ev["priority"]["points"] == row.priority_points,
            "category": ev["category"]["label"] == row.category,
            "max_score": _same(ev["detection"]["max_score"], row.max_score),
            "peak reading": _same(ev["observation"]["reading_at_peak_hour"], row.peak_meter_reading),
            "expected at peak": _same(ev["observation"]["expected_at_peak_hour"], row.peak_expected_reading),
            "ratio_min": _same(ev["observation"]["ratio_min"], row.ratio_min),
            "ratio_max": _same(ev["observation"]["ratio_max"], row.ratio_max),
        }
        bad = [name for name, ok in checks.items() if not ok]
        if bad:
            problems.append(f"event {row.event_id}: {', '.join(bad)}")
    if problems:
        errors.append(f"evidence disagrees with events for {len(problems)} event(s), for example: {problems[:5]}")
    return errors


def detection_warnings(events: pd.DataFrame, evidence: list[dict]) -> list[str]:
    """Invariants that should hold for this export; a violation is a warning, not an error."""
    warnings: list[str] = []
    detections = {tuple(sorted((k, str(v)) for k, v in r["detection"].items()
                               if k in ("model", "threshold", "continue_threshold", "max_gap_hours")))
                  for r in evidence}
    if len(detections) > 1:
        warnings.append("evidence records describe more than one detector configuration; the first one is kept")
    versions = {r.get("schema_version") for r in evidence}
    if len(versions) > 1:
        warnings.append(f"evidence records use several schema versions: {sorted(map(str, versions))}")
    gap = evidence[0]["detection"].get("max_gap_hours") if evidence else None
    if gap == 0:
        broken = events[~((events["anomalous_hours"] == events["scored_hours"])
                          & (events["scored_hours"] == events["duration_hours"]))]
        if len(broken):
            warnings.append(f"max_gap_hours is 0, yet {len(broken)} event(s) have anomalous_hours, "
                            "scored_hours and duration_hours that differ")
    return warnings


def check_readings(events: pd.DataFrame, readings: pd.DataFrame) -> list[str]:
    """Compare the series with what the events say about their peak hour (warnings)."""
    warnings: list[str] = []
    peaks = events[["event_id", "building_id", "peak_time", "peak_meter_reading", "peak_mediane_ref",
                    "peak_expected_reading"]].merge(
        readings, left_on=["building_id", "peak_time"], right_on=["building_id", "timestamp"], how="left")
    n_missing = int(peaks["meter_reading"].isna().sum())
    if n_missing:
        warnings.append(f"{n_missing} event(s) have no reading at their peak hour in the series")
    found = peaks[peaks["meter_reading"].notna()]
    bad = int(((found["meter_reading"] - found["peak_meter_reading"]).abs() > TOLERANCE).sum())
    if bad:
        warnings.append(f"meter_reading at the peak hour differs from the event for {bad} event(s)")
    if found["mediane_ref"].notna().any():
        bad = int(((found["mediane_ref"] - found["peak_mediane_ref"]).abs() > TOLERANCE).sum())
        if bad:
            warnings.append(f"mediane_ref at the peak hour differs from the event for {bad} event(s)")
    if found["expected_reading"].notna().any():
        both = found[found["peak_expected_reading"].notna() & found["expected_reading"].notna()]
        bad = int(((both["expected_reading"] - both["peak_expected_reading"]).abs() > TOLERANCE).sum())
        if bad:
            warnings.append(f"expected_reading at the peak hour differs from the event for {bad} event(s)")
    return warnings
