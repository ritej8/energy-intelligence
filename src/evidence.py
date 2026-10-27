"""Build the structured evidence the LLM receives for one event (Phase 3, task 3.4).

The record contains only facts measured or computed by the system: where and
when, what was observed against what was expected, which labels and priority
the decision engine gave, and how sure the detector was. It never contains a
cause. The `limits` field repeats what is NOT known, so the explanation step can
stay honest. Missing values are `null`, never invented.
"""

import json
import math

import numpy as np
import pandas as pd

SCHEMA_VERSION = "1.0"

LIMITS = (
    "The cause of this deviation is unknown. Any cause mentioned must be presented as a possibility to check, never as a diagnosis.",
    "The expected reading is the median of the same hour of the week over the previous 4 weeks. It is a reference, not a measurement.",
    "A ratio compares the reading to the expected reading for the same hour: 1.0 means as expected, 0 means no consumption.",
    "Readings are in the meter's original unit; no unit conversion was applied.",
    "Timestamps are local site time.",
)

REQUIRED = ("event_id", "building_id", "start", "end")


def build_evidence(event, detection=None, incident=None):
    """Return a JSON-safe dict describing one event.

    Parameters
    ----------
    event : a row (Series or dict) of the prioritized events table.
    detection : optional dict describing the detector, for example
        {"model": "...", "threshold": 0.906, "continue_threshold": 0.7}.
        It is copied as given; the system never invents these values.
    incident : optional row of summarize_incidents for the event's incident.
    """
    row = event.to_dict() if hasattr(event, "to_dict") else dict(event)
    missing = [k for k in REQUIRED if _clean(row.get(k)) is None]
    if missing:
        raise ValueError(f"Missing required fields: {missing}")

    evidence = {
        "schema_version": SCHEMA_VERSION,
        "event_id": _clean_id(row.get("event_id")),
        "incident_id": _clean_id(row.get("incident_id")),
        "building": {
            "building_id": _clean_id(row.get("building_id")),
            "site_id": _clean_id(row.get("site_id")),
            "primary_use": _clean(row.get("primary_use")),
        },
        "period": {
            "start": _clean(row.get("start")),
            "end": _clean(row.get("end")),
            "duration_hours": _clean(row.get("duration_hours")),
            "scored_hours": _clean(row.get("scored_hours")),
            "missing_hours": _clean(row.get("missing_hours")),
            "peak_time": _clean(row.get("peak_time")),
        },
        "detection": {
            **{k: _clean(v) for k, v in (detection or {}).items()},
            "max_score": _clean(row.get("max_score")),
            "mean_score": _clean(row.get("mean_score")),
            "flagged_hours": _clean(row.get("anomalous_hours")),
            "seed_hours": _clean(row.get("seed_hours")),
        },
        "observation": {
            "reading_at_peak_hour": _clean(row.get("peak_meter_reading")),
            "expected_at_peak_hour": _clean(row.get("peak_expected_reading")),
            "usual_level_28_days": _clean(row.get("peak_mediane_ref")),
            "ratio_min": _clean(row.get("ratio_min")),
            "ratio_mean": _clean(row.get("ratio_mean")),
            "ratio_max": _clean(row.get("ratio_max")),
            "reading_range_during_event": _clean(row.get("reading_range")),
        },
        "category": {
            "shape": _clean(row.get("cat_forme")),
            "duration": _clean(row.get("cat_duree")),
            "scope": _clean(row.get("cat_portee")),
            "moment": _clean(row.get("cat_moment")),
            "constant_reading": _clean(row.get("flat_reading")),
            "label": _clean(row.get("category")),
        },
        "priority": {
            "level": _clean(row.get("priority")),
            "points": _clean(row.get("priority_points")),
            "reasons": _clean(row.get("priority_reasons")),
        },
        "site_context": {
            "buildings_affected_at_same_time": _clean(row.get("site_buildings_affected")),
            "share_of_site_affected": _clean(row.get("site_share_affected")),
        },
        "incident": _incident_block(incident),
        "limits": list(LIMITS),
    }
    validate_evidence(evidence)
    return evidence


def evidence_for_events(events, detection=None, incidents=None):
    """List of evidence dicts, one per event. `incidents` is the summarize_incidents table."""
    by_incident = {}
    if incidents is not None and not incidents.empty:
        by_incident = {r["incident_id"]: r for _, r in incidents.iterrows()}
    out = []
    for _, event in events.iterrows():
        incident = by_incident.get(event["incident_id"]) if "incident_id" in events.columns else None
        out.append(build_evidence(event, detection=detection, incident=incident))
    return out


def validate_evidence(evidence):
    """Raise ValueError if the record is not strict JSON or lacks a mandatory block."""
    for key in ("schema_version", "event_id", "building", "period", "detection",
                "observation", "category", "priority", "site_context", "limits"):
        if key not in evidence:
            raise ValueError(f"Evidence is missing '{key}'")
    try:
        json.dumps(evidence, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Evidence is not valid JSON: {exc}") from exc


def write_jsonl(evidence_list, path):
    """One JSON record per line (easy to load into PostgreSQL or the RAG service)."""
    with open(path, "w", encoding="utf-8") as f:
        for ev in evidence_list:
            f.write(json.dumps(ev, ensure_ascii=False, allow_nan=False) + "\n")


def _incident_block(incident):
    if incident is None:
        return None
    row = incident.to_dict() if hasattr(incident, "to_dict") else dict(incident)
    return {
        "incident_id": _clean_id(row.get("incident_id")),
        "n_buildings": _clean(row.get("n_buildings")),
        "n_events": _clean(row.get("n_events")),
        "start": _clean(row.get("start")),
        "end": _clean(row.get("end")),
        "duration_hours": _clean(row.get("duration_hours")),
        "share_of_site_affected": _clean(row.get("site_share_affected")),
    }


def _clean_id(value):
    """Identifiers: a float like 9.0 (a column with gaps) becomes the integer 9."""
    value = _clean(value)
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _clean(value):
    """Turn numpy / pandas values into plain JSON types; NaN, NaT and None become None."""
    if value is None or value is pd.NaT:
        return None
    if isinstance(value, (pd.Timestamp, np.datetime64)):
        return pd.Timestamp(value).isoformat()
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        value = float(value)
        return None if math.isnan(value) or math.isinf(value) else round(value, 3)
    if isinstance(value, str):
        return value
    try:
        return None if pd.isna(value) else str(value)
    except (TypeError, ValueError):
        return str(value)
