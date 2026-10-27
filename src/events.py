"""Group hourly anomaly scores into events (Phase 3, task 3.1)."""

import pandas as pd

REQUIRED = ("building_id", "timestamp", "score")
# Optional columns: aggregated only when present in the input
SITE_COLUMN = "site_id"
USE_COLUMN = "primary_use"
RATIO_COLUMN = "ratio"
PEAK_COLUMNS = ("meter_reading", "mediane_ref", "expected_reading")

BASE_COLUMNS = [
    "event_id", "building_id", "start", "end",
    "duration_hours", "scored_hours", "missing_hours", "anomalous_hours",
    "seed_hours", "max_score", "mean_score", "peak_time",
]


def group_into_events(df, threshold=0.906, max_gap=0, continue_threshold=None,
                      ratio_column=RATIO_COLUMN):
    """Turn hourly scores into one row per predicted anomaly event.

    An event STARTS from a "seed" hour (score >= threshold). With
    `continue_threshold` (hysteresis, lower than threshold) it also includes the
    neighbouring hours whose score stays >= continue_threshold, so a long
    anomaly that the model only partly flags is covered more fully. Hours of the
    same building belong to the same event when at most `max_gap` hours
    separate them. The gap is measured on the clock: hours with no row in `df`
    (never measured, or without enough history) count as gap hours, exactly
    like scored normal hours. Candidate events without any seed hour are dropped.
    With continue_threshold=None every flagged hour is a seed (no hysteresis).

    Parameters
    ----------
    df : DataFrame with building_id, timestamp (hourly), score.
        Optional columns, aggregated when present: site_id, ratio,
        meter_reading, mediane_ref.
    threshold : float, score at or above which an hour is a seed.
    max_gap : int >= 0, hours allowed between two flagged hours of one event.
    continue_threshold : float or None, lower score that keeps an event open.
        Must be <= threshold. None disables hysteresis.
    ratio_column : name of the column summarised as ratio_min / ratio_mean /
        ratio_max. "ratio" compares to the 28-day median; "ratio_expected"
        compares to the same hour of the previous weeks. It never changes how
        events are grouped.

    Returns
    -------
    DataFrame, one row per event:
        duration_hours   clock span from first to last flagged hour, inclusive
        scored_hours     rows of df inside that span (flagged or normal)
        missing_hours    duration_hours - scored_hours (hours with no row)
        anomalous_hours  flagged hours in the event (score >= continue_threshold)
        seed_hours       hours in the event with score >= threshold
        max_score, mean_score, peak_time (hour of the maximum score)
        site_id, primary_use, reading_range (max - min of meter_reading), ratio_min, ratio_mean, ratio_max, peak_meter_reading,
        peak_mediane_ref, peak_expected_reading  (only if the input has these columns)
    """
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    if max_gap < 0:
        raise ValueError("max_gap must be >= 0")
    if ratio_column != RATIO_COLUMN and ratio_column not in df.columns:
        raise ValueError(f"ratio_column '{ratio_column}' not found in df")
    low = threshold if continue_threshold is None else continue_threshold
    if low > threshold:
        raise ValueError("continue_threshold must be <= threshold")

    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    if df.duplicated(["building_id", "timestamp"]).any():
        raise ValueError("Duplicate (building_id, timestamp) rows")

    # After this sort, the rows of one building are contiguous and chronological,
    # so the position of a row is enough to count the rows between two hours.
    df = df.sort_values(["building_id", "timestamp"]).reset_index(drop=True)
    df["pos"] = df.index

    flagged = df[df["score"] >= low].copy()
    flagged["is_seed"] = flagged["score"] >= threshold
    if not flagged["is_seed"].any():
        return _empty_result(df, ratio_column)

    # Hours between consecutive flagged hours of the same building, minus 1.
    # The first flagged hour of a building has no predecessor (NaN) -> new event.
    gap = (flagged.groupby("building_id")["timestamp"].diff()
           .dt.total_seconds().div(3600).sub(1))
    new_event = gap.isna() | (gap > max_gap)
    flagged["event_id"] = new_event.cumsum()      # global: rows are sorted by building

    agg = {
        "building_id": ("building_id", "first"),
        "start": ("timestamp", "min"),
        "end": ("timestamp", "max"),
        "first_pos": ("pos", "min"),
        "last_pos": ("pos", "max"),
        "anomalous_hours": ("timestamp", "size"),
        "seed_hours": ("is_seed", "sum"),
        "max_score": ("score", "max"),
        "mean_score": ("score", "mean"),
    }
    if SITE_COLUMN in flagged.columns:
        agg["site_id"] = (SITE_COLUMN, "first")
    if USE_COLUMN in flagged.columns:
        agg["primary_use"] = (USE_COLUMN, "first")
    if "meter_reading" in flagged.columns:
        agg["_reading_min"] = ("meter_reading", "min")
        agg["_reading_max"] = ("meter_reading", "max")
    if ratio_column in flagged.columns:
        agg["ratio_min"] = (ratio_column, "min")
        agg["ratio_mean"] = (ratio_column, "mean")
        agg["ratio_max"] = (ratio_column, "max")

    events = flagged.groupby("event_id").agg(**agg)
    events = events[events["seed_hours"] > 0]              # drop candidates without a seed
    flagged = flagged[flagged["event_id"].isin(events.index)]

    # Peak hour = the flagged hour with the highest score
    peak = flagged.loc[flagged.groupby("event_id")["score"].idxmax()].set_index("event_id")
    events["peak_time"] = peak["timestamp"]
    for col in PEAK_COLUMNS:
        if col in peak.columns:
            events[f"peak_{col}"] = peak[col]

    if "_reading_min" in events.columns:
        events["reading_range"] = events["_reading_max"] - events["_reading_min"]
        events = events.drop(columns=["_reading_min", "_reading_max"])

    events["duration_hours"] = (events["end"] - events["start"]).dt.total_seconds() / 3600 + 1
    events["scored_hours"] = events["last_pos"] - events["first_pos"] + 1
    events["missing_hours"] = events["duration_hours"] - events["scored_hours"]
    events = events.drop(columns=["first_pos", "last_pos"]).reset_index(drop=True)
    events.insert(0, "event_id", range(1, len(events) + 1))

    extra = [c for c in events.columns if c not in BASE_COLUMNS]
    return events[BASE_COLUMNS + extra]


def _empty_result(df, ratio_column=RATIO_COLUMN):
    columns = list(BASE_COLUMNS)
    if SITE_COLUMN in df.columns:
        columns.append("site_id")
    if USE_COLUMN in df.columns:
        columns.append("primary_use")
    if "meter_reading" in df.columns:
        columns.append("reading_range")
    if ratio_column in df.columns:
        columns += ["ratio_min", "ratio_mean", "ratio_max"]
    columns += [f"peak_{c}" for c in PEAK_COLUMNS if c in df.columns]
    return pd.DataFrame(columns=columns)
