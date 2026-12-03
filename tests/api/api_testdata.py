"""Synthetic Phase 3 export, built with the project's own modules (src/), so the files have the real columns.

Two sites, six buildings, 20 days of hourly data, three injected anomalies:
 - site 1: a 24 h shutdown of its 3 buildings          -> one incident, 3 events (arrêt complet, majorité du site)
 - building 201: 3 hours at 3x the usual level         -> pic
 - building 202: 1 hour at 40 % of the usual level     -> baisse partielle
"""

from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from categories import CategoryRules, categorize_events
from events import group_into_events
from evidence import evidence_for_events, write_jsonl
from incidents import add_incident_ids, summarize_incidents
from priority import PriorityRules, prioritize_events

BUILDINGS = {101: (1, "Education"), 102: (1, "Education"), 103: (1, "Office"),
             201: (2, "Office"), 202: (2, "Lodging"), 203: (2, "Education")}
DETECTION = {"model": "HistGradientBoostingClassifier (test data)", "threshold": 0.906,
             "continue_threshold": 0.7, "max_gap_hours": 0}


def build_series(inject_shutdown: bool = True) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    hours = pd.date_range("2016-02-01", periods=24 * 20, freq="h")
    frames = []
    for building_id, (site_id, use) in BUILDINGS.items():
        base = np.asarray(100 + 30 * np.sin(2 * np.pi * hours.hour.to_numpy() / 24) + building_id % 7)
        reading = base * (1 + rng.normal(0, 0.02, len(hours)))
        score = rng.uniform(0, 0.2, len(hours))
        if site_id == 1 and inject_shutdown:
            window = slice(100, 124)
            reading[window] = base[window] * 0.002
            score[window] = 0.99
        if building_id == 201:
            window = slice(200, 203)
            reading[window] = base[window] * 3
            score[window] = 0.95
        if building_id == 202:
            reading[300] = base[300] * 0.4
            score[300] = 0.97
        frames.append(pd.DataFrame({
            "building_id": building_id, "timestamp": hours, "score": score, "meter_reading": reading,
            "mediane_ref": base, "expected_reading": base * 1.01, "site_id": float(site_id), "primary_use": use}))
    df = pd.concat(frames, ignore_index=True)
    df["ratio"] = df["meter_reading"] / df["mediane_ref"]
    df["ratio_expected"] = df["meter_reading"] / df["expected_reading"]
    # a few unmeasured hours, far from the events: the rows simply do not exist
    df = df[~((df["building_id"] == 103) & (df["timestamp"].dt.day == 3) & (df["timestamp"].dt.hour.between(5, 7)))]
    return df.reset_index(drop=True)


def build_phase3(out_dir: Path, inject_shutdown: bool = True) -> dict:
    """Write events.parquet, incidents.parquet, evidence.jsonl, building_timeseries.parquet, buildings.parquet, rules.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    series = build_series(inject_shutdown)
    events = group_into_events(series, threshold=0.906, max_gap=0, continue_threshold=0.7,
                               ratio_column="ratio_expected")
    site_sizes = series.groupby("site_id")["building_id"].nunique()
    events = categorize_events(events, site_sizes)
    events = prioritize_events(events)
    events = add_incident_ids(events)
    incidents = summarize_incidents(events, site_sizes)
    evidence = evidence_for_events(events, detection=DETECTION, incidents=incidents)

    paths = {name: out_dir / name for name in (
        "events.parquet", "incidents.parquet", "evidence.jsonl", "building_timeseries.parquet",
        "buildings.parquet", "rules.json")}
    events.to_parquet(paths["events.parquet"])
    incidents.to_parquet(paths["incidents.parquet"])
    write_jsonl(evidence, paths["evidence.jsonl"])
    series[["building_id", "timestamp", "meter_reading", "mediane_ref", "expected_reading", "score"]].to_parquet(
        paths["building_timeseries.parquet"])
    pd.DataFrame([{"building_id": b, "site_id": s, "primary_use": u, "square_feet": 1000 * (i + 1),
                   "year_built": 1950 + i if i != 2 else None, "floor_count": None}
                  for i, (b, (s, u)) in enumerate(BUILDINGS.items())]
                 ).astype({"year_built": "Int64", "floor_count": "Int64"}).to_parquet(paths["buildings.parquet"])
    paths["rules.json"].write_text(
        __import__("json").dumps({"priority": asdict(PriorityRules()), "categories": asdict(CategoryRules())}),
        encoding="utf-8")
    return {"paths": paths, "series": series, "events": events, "incidents": incidents, "evidence": evidence}
