
import json
from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================
# ENERGYGUARD - SYNTHETIC DEMO DATA GENERATOR
# ============================================================

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "data" / "demo"

RANDOM_SEED = 42
rng = np.random.default_rng(RANDOM_SEED)

SITE_ID = 9000
BUILDING_IDS = [9001, 9002, 9003, 9004, 9005]

START_DATE = pd.Timestamp("2026-11-02 00:00:00")
DAYS = 42
HOURS = DAYS * 24

HISTORY_HOURS = 35 * 24
REPLAY_HOURS = 7 * 24

MODEL_THRESHOLD = 0.906
CONTINUE_THRESHOLD = 0.70

INCIDENT_ID = 900001

BUILDING_USES = [
    "Education",
    "Office",
    "Education",
    "Healthcare",
    "Office",
]

BUILDING_SIZES = [18000, 24000, 15000, 32000, 21000]
BUILDING_YEARS = [2008, 2015, 2011, 2005, 2018]
BUILDING_FLOORS = [3, 4, 2, 5, 3]


# ============================================================
# RULES
# ============================================================

RULES = {
    "shape_points": {
        "arrêt complet": 3,
        "chute profonde": 2,
        "pic": 2,
        "baisse partielle": 1,
        "écart modéré": 0,
        "indéterminée": 0,
    },
    "duration_points": {
        "ponctuelle": 0,
        "courte": 1,
        "soutenue": 2,
    },
    "scope_points": {
        "propre au bâtiment": 0,
        "plusieurs bâtiments": 1,
        "majorité du site": 2,
    },
    "high_score": 0.98,
    "confidence_points": 1,
    "constant_points": 1,
    "high_min_points": 5,
    "medium_min_points": 3,
    "categories": {
        "short_max_hours": 6,
        "stop_ratio": 0.05,
        "deep_drop_ratio": 0.25,
        "partial_drop_ratio": 0.75,
        "spike_ratio": 1.5,
        "site_majority_share": 0.8,
        "site_majority_min_buildings": 3,
        "site_several_share": 0.2,
        "site_several_min_buildings": 2,
        "multi_day_hours": 24,
        "night_start_hour": 22,
        "night_end_hour": 6,
        "flat_min_hours": 6,
        "flat_tolerance": 1e-6,
    },
}


# ============================================================
# BUILDING METADATA
# ============================================================

def generate_buildings():
    rows = []

    for i, building_id in enumerate(BUILDING_IDS):
        rows.append({
            "building_id": building_id,
            "site_id": SITE_ID,
            "primary_use": BUILDING_USES[i],
            "square_feet": BUILDING_SIZES[i],
            "year_built": BUILDING_YEARS[i],
            "floor_count": BUILDING_FLOORS[i],
        })

    return pd.DataFrame(rows)


# ============================================================
# BASELINE CONSUMPTION
# ============================================================

def generate_baseline(building_index, timestamps):
    """
    Generate an independent synthetic consumption profile.

    Includes:
    - daily variation
    - weekly variation
    - building-specific consumption
    - random noise
    """

    base_levels = [115, 145, 105, 175, 130]

    base = base_levels[building_index]

    hour = timestamps.hour.to_numpy()
    day_of_week = timestamps.dayofweek.to_numpy()

    daily_pattern = (
        1.0
        + 0.18 * np.sin(2 * np.pi * (hour - 7) / 24)
    )

    weekly_pattern = np.where(day_of_week >= 5, 0.78, 1.0)

    noise = rng.normal(0, 0.035, len(timestamps))

    values = base * daily_pattern * weekly_pattern
    values = values * (1 + noise)

    return np.maximum(values, 1.0)


# ============================================================
# SYNTHETIC ANOMALIES
# ============================================================

ANOMALIES = [
    {
        "building_id": 9001,
        "start_offset": 900,
        "duration": 8,
        "shape": "arrêt complet",
        "ratio": 0.025,
        "score": 0.995,
        "constant": True,
    },
    {
        "building_id": 9002,
        "start_offset": 900,
        "duration": 10,
        "shape": "chute profonde",
        "ratio": 0.18,
        "score": 0.985,
        "constant": False,
    },
    {
        "building_id": 9003,
        "start_offset": 900,
        "duration": 12,
        "shape": "baisse partielle",
        "ratio": 0.60,
        "score": 0.970,
        "constant": False,
    },
    {
        "building_id": 9004,
        "start_offset": 900,
        "duration": 6,
        "shape": "pic",
        "ratio": 1.85,
        "score": 0.990,
        "constant": False,
    },
    {
        "building_id": 9005,
        "start_offset": 900,
        "duration": 30,
        "shape": "écart modéré",
        "ratio": 0.85,
        "score": 0.960,
        "constant": False,
    },
]


def generate_readings():
    """
    Generate 42 days of hourly readings for five buildings.

    The first 35 days provide historical context.
    The last seven days are reserved for replay.
    """

    timestamps = pd.date_range(
        start=START_DATE,
        periods=HOURS,
        freq="h",
    )

    all_rows = []

    for index, building_id in enumerate(BUILDING_IDS):

        expected = generate_baseline(index, timestamps)

        median_reference = pd.Series(expected).rolling(
            window=28 * 24,
            min_periods=1,
        ).median().to_numpy()

        meter_reading = expected.copy()

        scores = rng.uniform(0.01, 0.20, HOURS)

        building_anomalies = [
            anomaly
            for anomaly in ANOMALIES
            if anomaly["building_id"] == building_id
        ]

        for anomaly in building_anomalies:
            start = anomaly["start_offset"]
            end = start + anomaly["duration"]

            if end > HOURS:
                raise ValueError(
                    f"Anomaly exceeds dataset range: {anomaly}"
                )

            meter_reading[start:end] = (
                expected[start:end] * anomaly["ratio"]
            )

            if anomaly["constant"]:
                meter_reading[start:end] = (
                    expected[start] * anomaly["ratio"]
                )

            scores[start:end] = anomaly["score"]

        for i in range(HOURS):
            all_rows.append({
                "building_id": building_id,
                "timestamp": timestamps[i],
                "meter_reading": float(meter_reading[i]),
                "mediane_ref": float(median_reference[i]),
                "expected_reading": float(expected[i]),
                "score": float(scores[i]),
            })

    return pd.DataFrame(all_rows)


# ============================================================
# EVENT AND INCIDENT GENERATION
# ============================================================

def duration_category(duration):
    if duration > 24:
        return "soutenue"

    if duration <= 6:
        return "ponctuelle"

    return "courte"


def moment_category(timestamp):
    if timestamp.hour >= 22 or timestamp.hour < 6:
        return "nuit"

    if timestamp.dayofweek >= 5:
        return "week-end"

    return "journée de semaine"


def priority_from_points(points):
    if points >= RULES["high_min_points"]:
        return "haute"

    if points >= RULES["medium_min_points"]:
        return "moyenne"

    return "faible"


def generate_events(readings):
    events = []
    evidence_records = []

    event_ids = {
        anomaly["building_id"]: 910000 + i
        for i, anomaly in enumerate(ANOMALIES, start=1)
    }

    for anomaly in ANOMALIES:

        building_id = anomaly["building_id"]
        event_id = event_ids[building_id]

        start_offset = anomaly["start_offset"]
        duration = anomaly["duration"]
        end_offset = start_offset + duration

        building_data = readings[
            readings["building_id"] == building_id
        ].sort_values("timestamp").reset_index(drop=True)

        segment = building_data.iloc[start_offset:end_offset].copy()

        start = segment.iloc[0]["timestamp"]
        end = segment.iloc[-1]["timestamp"] + pd.Timedelta(hours=1)

        peak_index = segment["score"].idxmax()
        peak_row = segment.loc[peak_index]

        ratios = (
            segment["meter_reading"].to_numpy()
            / segment["expected_reading"].to_numpy()
        )

        ratio_min = float(np.min(ratios))
        ratio_mean = float(np.mean(ratios))
        ratio_max = float(np.max(ratios))

        reading_min = float(segment["meter_reading"].min())
        reading_max = float(segment["meter_reading"].max())
        reading_range = reading_max - reading_min

        shape = anomaly["shape"]
        constant = anomaly["constant"]

        duration_label = duration_category(duration)
        scope_label = "majorité du site"

        shape_points = RULES["shape_points"][shape]
        duration_points = RULES["duration_points"][duration_label]
        scope_points = RULES["scope_points"][scope_label]
        confidence_points = RULES["confidence_points"]
        constant_points = (
            RULES["constant_points"] if constant else 0
        )

        priority_points = (
            shape_points
            + duration_points
            + scope_points
            + confidence_points
            + constant_points
        )

        priority = priority_from_points(priority_points)

        priority_reasons = (
            f"forme +{shape_points}, "
            f"durée +{duration_points}, "
            f"portée +{scope_points}, "
            f"score +{confidence_points}, "
            f"constante +{constant_points}"
        )

        event = {
            "event_id": event_id,
            "building_id": building_id,
            "start": start,
            "end": end,
            "duration_hours": float(duration),
            "scored_hours": int(duration),
            "missing_hours": 0,
            "anomalous_hours": int(duration),
            "seed_hours": 1,
            "max_score": float(segment["score"].max()),
            "mean_score": float(segment["score"].mean()),
            "peak_time": peak_row["timestamp"],
            "site_id": SITE_ID,
            "primary_use": BUILDING_USES[
                BUILDING_IDS.index(building_id)
            ],
            "ratio_min": ratio_min,
            "ratio_mean": ratio_mean,
            "ratio_max": ratio_max,
            "peak_meter_reading": float(
                peak_row["meter_reading"]
            ),
            "peak_mediane_ref": float(
                peak_row["mediane_ref"]
            ),
            "peak_expected_reading": float(
                peak_row["expected_reading"]
            ),
            "reading_range": float(reading_range),
            "cat_duree": duration_label,
            "cat_forme": shape,
            "site_buildings_affected": 5,
            "site_share_affected": 1.0,
            "cat_portee": scope_label,
            "cat_moment": moment_category(start),
            "flat_reading": bool(constant),
            "category": shape,
            "priority_points": int(priority_points),
            "priority": priority,
            "priority_reasons": priority_reasons,
            "incident_id": INCIDENT_ID,
        }

        events.append(event)

        # ----------------------------------------------------
        # Evidence JSONL record
        # ----------------------------------------------------

        evidence = {
            "schema_version": "1.0",
            "event_id": event_id,
            "incident_id": INCIDENT_ID,

            "building": {
                "building_id": building_id,
                "site_id": SITE_ID,
                "primary_use": event["primary_use"],
            },

            "period": {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "duration_hours": duration,
                "scored_hours": duration,
                "missing_hours": 0,
                "peak_time": peak_row["timestamp"].isoformat(),
            },

            "detection": {
                "model": "HistGradientBoostingClassifier (sans température)",
                "threshold": MODEL_THRESHOLD,
                "continue_threshold": CONTINUE_THRESHOLD,
                "max_gap_hours": 0,
                "max_score": event["max_score"],
                "mean_score": event["mean_score"],
                "flagged_hours": duration,
                "seed_hours": 1,
            },

            "observation": {
                "reading_at_peak_hour": event["peak_meter_reading"],
                "expected_at_peak_hour": event["peak_expected_reading"],
                "usual_level_28_days": event["peak_mediane_ref"],
                "ratio_min": ratio_min,
                "ratio_mean": ratio_mean,
                "ratio_max": ratio_max,
                "reading_range_during_event": reading_range,
            },

            "category": {
                "shape": shape,
                "duration": duration_label,
                "scope": scope_label,
                "moment": event["cat_moment"],
                "constant_reading": bool(constant),
                "label": shape,
            },

            "priority": {
                "level": priority,
                "points": int(priority_points),
                "reasons": priority_reasons,
            },

            "site_context": {
                "buildings_affected_at_same_time": 5,
                "share_of_site_affected": 1.0,
            },

            "incident": {
                "incident_id": INCIDENT_ID,
                "n_buildings": 5,
                "n_events": 5,
                "start": start.isoformat(),
                "end": end.isoformat(),
                "duration_hours": 30,
                "share_of_site_affected": 1.0,
            },

            "limits": [
                "Données entièrement synthétiques.",
                "Les mesures ne représentent pas une consommation réelle.",
                "Les anomalies ont été introduites artificiellement.",
                "Les scores du fichier historique sont des valeurs synthétiques.",
            ],
        }

        evidence_records.append(evidence)

    return pd.DataFrame(events), evidence_records


def generate_incidents(events):
    main_event = events.sort_values(
        ["priority_points", "max_score"],
        ascending=False,
    ).iloc[0]

    start = events["start"].min()
    end = events["end"].max()

    incident = {
        "incident_id": INCIDENT_ID,
        "site_id": SITE_ID,
        "start": start,
        "end": end,
        "n_events": int(len(events)),
        "n_buildings": int(events["building_id"].nunique()),
        "total_event_hours": float(
            events["duration_hours"].sum()
        ),
        "duration_hours": float(
            (end - start).total_seconds() / 3600
        ),
        "max_score": float(events["max_score"].max()),
        "site_share_affected": 1.0,
        "main_event_id": int(main_event["event_id"]),
        "main_category": main_event["category"],
        "priority_points": int(main_event["priority_points"]),
        "priority": main_event["priority"],
    }

    return pd.DataFrame([incident])


# ============================================================
# OUTPUT VALIDATION
# ============================================================

def validate_generated_data(
    buildings,
    readings,
    events,
    incidents,
    evidence_records,
):
    assert len(buildings) == 5
    assert len(readings) == 5 * 42 * 24
    assert len(events) == 5
    assert len(incidents) == 1
    assert len(evidence_records) == len(events)

    assert not readings.duplicated(
        ["building_id", "timestamp"]
    ).any()

    assert readings["meter_reading"].notna().all()

    assert readings["timestamp"].is_monotonic_increasing or all(
        group["timestamp"].is_monotonic_increasing
        for _, group in readings.groupby("building_id")
    )

    assert events["event_id"].is_unique
    assert incidents["incident_id"].is_unique

    assert set(events["building_id"]).issubset(
        set(buildings["building_id"])
    )

    assert set(events["incident_id"]).issubset(
        set(incidents["incident_id"])
    )

    assert events["priority_reasons"].apply(
        lambda value: sum(
            int(part.split("+")[1])
            for part in value.split(", ")
        ) >= 0
    ).all()

    for event in events.to_dict("records"):
        matching = readings[
            (readings["building_id"] == event["building_id"])
            & (readings["timestamp"] == event["peak_time"])
        ]

        assert len(matching) == 1

        row = matching.iloc[0]

        assert np.isclose(
            row["meter_reading"],
            event["peak_meter_reading"],
        )

        assert np.isclose(
            row["mediane_ref"],
            event["peak_mediane_ref"],
        )

        assert np.isclose(
            row["expected_reading"],
            event["peak_expected_reading"],
        )

    print("Validation locale : OK")


# ============================================================
# SAVE FILES
# ============================================================

def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Generating synthetic buildings...")
    buildings = generate_buildings()

    print("Generating hourly readings...")
    readings = generate_readings()

    print("Generating events and evidence...")
    events, evidence_records = generate_events(readings)

    print("Generating incidents...")
    incidents = generate_incidents(events)

    print("Validating generated data...")
    validate_generated_data(
        buildings,
        readings,
        events,
        incidents,
        evidence_records,
    )

    # Parquet files
    buildings.to_parquet(
        OUTPUT_DIR / "buildings.parquet",
        index=False,
    )

    readings.to_parquet(
        OUTPUT_DIR / "building_timeseries.parquet",
        index=False,
    )

    events.to_parquet(
        OUTPUT_DIR / "events.parquet",
        index=False,
    )

    incidents.to_parquet(
        OUTPUT_DIR / "incidents.parquet",
        index=False,
    )

    # Evidence JSONL
    with (OUTPUT_DIR / "evidence.jsonl").open(
        "w",
        encoding="utf-8",
    ) as file:
        for record in evidence_records:
            file.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                    allow_nan=False,
                )
                + "\n"
            )

    # Rules JSON
    with (OUTPUT_DIR / "rules.json").open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            RULES,
            file,
            indent=2,
            ensure_ascii=False,
        )

    # Demo manifest
    manifest = {
        "dataset_name": "EnergyGuard Synthetic Demo Dataset",
        "dataset_type": "synthetic",
        "random_seed": RANDOM_SEED,
        "site_id": SITE_ID,
        "buildings": len(buildings),
        "measurements": len(readings),
        "events": len(events),
        "incidents": len(incidents),
        "total_days": DAYS,
        "history_days": 35,
        "replay_days": 7,
        "replay_period_start": (
            START_DATE + pd.Timedelta(hours=HISTORY_HOURS)
        ).isoformat(),
        "replay_period_end": (
            START_DATE + pd.Timedelta(hours=HOURS - 1)
        ).isoformat(),
        "warning": (
            "All records are artificially generated. "
            "They do not represent real buildings or consumption."
        ),
    }

    with (OUTPUT_DIR / "building_timeseries_manifest.json").open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            manifest,
            file,
            indent=2,
            ensure_ascii=False,
        )

    print("\n========================================")
    print("SYNTHETIC DEMO DATASET GENERATED")
    print("========================================")
    print(f"Output directory: {OUTPUT_DIR}")
    print(f"Buildings:       {len(buildings)}")
    print(f"Measurements:    {len(readings)}")
    print(f"Events:          {len(events)}")
    print(f"Incidents:       {len(incidents)}")
    print(f"Evidence records:{len(evidence_records)}")
    print("----------------------------------------")
    print("History: 35 days")
    print("Replay:  7 days")
    print("========================================")


if __name__ == "__main__":
    main()
