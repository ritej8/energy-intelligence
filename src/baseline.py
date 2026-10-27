"""Expected consumption for the same hour of the week (Phase 3).

Buildings have a daily and weekly rhythm: low at night, high in the afternoon.
Comparing an hour to one flat median makes normal nights look like drops and
normal afternoons look like spikes. The expected reading compares each hour to
the SAME hour of the previous weeks (for example Tuesday 14:00 against the last
4 Tuesdays at 14:00). It uses the past only, so nothing leaks from the future.
"""

import numpy as np
import pandas as pd

KEYS = ["building_id", "timestamp"]


def expected_reading(readings, weeks=4, min_weeks=2):
    """Median of the readings 168, 336, ... hours earlier, per building.

    Parameters
    ----------
    readings : DataFrame with building_id, timestamp, meter_reading, one row per
        measured hour. Pass ALL measured hours, not only the scored ones, so the
        past weeks are available as early as possible in the year.
    weeks : how many previous weeks to look back.
    min_weeks : minimum number of those weeks that must have a reading.
        Otherwise the expected reading is NaN (not enough past).

    Returns
    -------
    DataFrame with building_id, timestamp, expected_reading (same rows as `readings`).
    """
    if min_weeks < 1 or min_weeks > weeks:
        raise ValueError("min_weeks must be between 1 and weeks")
    missing = [c for c in (*KEYS, "meter_reading") if c not in readings.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    base = readings[[*KEYS, "meter_reading"]].copy()
    base["timestamp"] = pd.to_datetime(base["timestamp"])
    if base.duplicated(KEYS).any():
        raise ValueError("Duplicate (building_id, timestamp) rows")

    out = base[KEYS].copy()
    past_columns = []
    for k in range(1, weeks + 1):
        # The reading made k weeks ago, moved forward k weeks to line up with "now"
        past = base.assign(timestamp=base["timestamp"] + pd.Timedelta(hours=168 * k))
        past = past.rename(columns={"meter_reading": f"week_{k}"})
        out = out.merge(past, on=KEYS, how="left")
        past_columns.append(f"week_{k}")

    values = out[past_columns]
    out["expected_reading"] = values.median(axis=1).where(values.notna().sum(axis=1) >= min_weeks)
    return out[[*KEYS, "expected_reading"]]


def add_expected(scores, readings, weeks=4, min_weeks=2, floor_fraction=0.10):
    """Add expected_reading and ratio_expected to `scores`.

    ratio_expected = meter_reading / expected_reading, with one safeguard.
    When the expected reading is tiny compared with the building's usual level
    (below floor_fraction x mediane_ref, if that column exists), a ratio would
    explode or collapse for no real reason (0.4 against 0.1 is a ratio of 4,
    but nothing happened). In that case the reference is the floor itself:
        reading and expected both below the floor -> ratio 1 (no deviation)
        reading above the floor                   -> reading / floor (a real rise)
    Without enough past (expected is NaN) the ratio stays NaN.
    """
    exp = expected_reading(readings, weeks=weeks, min_weeks=min_weeks)
    out = scores.copy()
    out["timestamp"] = pd.to_datetime(out["timestamp"])
    out = out.merge(exp, on=KEYS, how="left", validate="one_to_one")

    floor = floor_fraction * out["mediane_ref"].fillna(0) if "mediane_ref" in out.columns else 0.0
    expected, reading = out["expected_reading"], out["meter_reading"]
    tiny_reference = expected < floor                       # False when expected is NaN
    normal = reading / expected.where(expected > 0)
    safe_floor = floor.where(floor > 0) if hasattr(floor, "where") else np.nan
    floored = np.maximum(reading, floor) / safe_floor
    out["ratio_expected"] = np.where(tiny_reference, floored, normal)
    return out
