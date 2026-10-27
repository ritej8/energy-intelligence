import numpy as np
import pandas as pd
import pytest

from baseline import add_expected, expected_reading

T0 = pd.Timestamp("2016-01-04 00:00")      # a Monday


def weekly_series(building_id, weeks, value_of_week):
    """One reading at the same hour (Monday 00:00) in each week, plus other hours."""
    rows = []
    for w in range(weeks):
        for h in (0, 12):
            rows.append({"building_id": building_id,
                         "timestamp": T0 + pd.Timedelta(hours=168 * w + h),
                         "meter_reading": value_of_week(w) + (100 if h == 12 else 0)})
    return pd.DataFrame(rows)


def at(out, building_id, week, hour=0):
    ts = T0 + pd.Timedelta(hours=168 * week + hour)
    return out[(out["building_id"] == building_id) & (out["timestamp"] == ts)]["expected_reading"].iloc[0]


def test_expected_is_median_of_previous_weeks():
    df = weekly_series(1, 6, lambda w: [10, 20, 30, 40, 50, 60][w])
    out = expected_reading(df, weeks=4, min_weeks=2)
    assert at(out, 1, 5) == 35.0          # median of weeks 1..4 = 20, 30, 40, 50 -> 35
    assert at(out, 1, 4) == 25.0          # median of weeks 0..3 = 10, 20, 30, 40


def test_not_enough_past_gives_nan():
    df = weekly_series(1, 6, lambda w: 10 * (w + 1))
    out = expected_reading(df, weeks=4, min_weeks=2)
    assert np.isnan(at(out, 1, 0))
    assert np.isnan(at(out, 1, 1))        # only 1 previous week
    assert at(out, 1, 2) == 15.0          # 2 previous weeks: 10 and 20


def test_does_not_use_current_or_future_values():
    a = weekly_series(1, 6, lambda w: 10 * (w + 1))
    b = a.copy()
    b.loc[b["timestamp"] >= T0 + pd.Timedelta(hours=168 * 4), "meter_reading"] = 0.0   # change weeks 4 and 5
    ea, eb = expected_reading(a), expected_reading(b)
    for w in range(5):                    # up to week 4 only weeks 0..3 matter: unchanged
        x, y = at(ea, 1, w), at(eb, 1, w)
        assert (np.isnan(x) and np.isnan(y)) or x == y
    assert at(ea, 1, 5) != at(eb, 1, 5)   # week 5 does look at the changed week 4


def test_missing_past_week_uses_remaining_weeks():
    df = weekly_series(1, 6, lambda w: 10 * (w + 1))
    df = df[~((df["timestamp"] == T0 + pd.Timedelta(hours=168 * 3)))]   # week 3, hour 0 missing
    out = expected_reading(df, weeks=4, min_weeks=2)
    assert at(out, 1, 5) == pytest.approx(np.median([20, 30, 50]))      # weeks 1, 2, 4


def test_buildings_are_independent():
    df = pd.concat([weekly_series(1, 4, lambda w: 10), weekly_series(2, 4, lambda w: 1000)])
    out = expected_reading(df)
    assert at(out, 1, 3) == 10.0
    assert at(out, 2, 3) == 1000.0


def test_same_hour_of_week_not_other_hours():
    df = weekly_series(1, 4, lambda w: 10)
    out = expected_reading(df)
    assert at(out, 1, 3, hour=12) == 110.0   # compares Monday 12:00 with Monday 12:00


def test_add_expected_adds_ratio_and_keeps_rows():
    readings = weekly_series(1, 5, lambda w: 10)
    scores = readings.iloc[10:].copy()
    scores["score"] = 0.5
    out = add_expected(scores, readings)
    assert len(out) == len(scores)
    done = out.dropna(subset=["expected_reading"])
    assert (done["ratio_expected"] == done["meter_reading"] / done["expected_reading"]).all()


def test_zero_expected_gives_nan_ratio():
    readings = weekly_series(1, 4, lambda w: 0)
    readings.loc[readings["timestamp"].dt.hour == 12, "meter_reading"] = 0.0
    out = add_expected(readings, readings)
    assert out["ratio_expected"].isna().all()


def test_invalid_inputs_raise():
    df = weekly_series(1, 4, lambda w: 10)
    with pytest.raises(ValueError):
        expected_reading(df, weeks=4, min_weeks=5)
    with pytest.raises(ValueError):
        expected_reading(df.drop(columns="meter_reading"))
    with pytest.raises(ValueError):
        expected_reading(pd.concat([df, df]))


def readings_with_median(expected_level, reading_now, median_ref):
    """Three past weeks at `expected_level`, then a fourth Monday reading `reading_now`."""
    df = weekly_series(1, 4, lambda w: expected_level if w < 3 else reading_now)
    df["mediane_ref"] = median_ref
    return df


def ratio_at_week3(df):
    out = add_expected(df, df)
    return out[(out["timestamp"] == T0 + pd.Timedelta(hours=168 * 3))]["ratio_expected"].iloc[0]


def test_ratio_is_plain_division_when_expected_is_above_the_floor():
    df = readings_with_median(expected_level=100.0, reading_now=50.0, median_ref=100.0)
    assert ratio_at_week3(df) == pytest.approx(0.5)


def test_tiny_expected_and_tiny_reading_give_no_deviation():
    # building median 100 -> floor 10 ; expected 0.3, reading 1.0 : both negligible
    df = readings_with_median(expected_level=0.3, reading_now=1.0, median_ref=100.0)
    assert ratio_at_week3(df) == pytest.approx(1.0)


def test_zero_expected_and_zero_reading_give_no_deviation_not_a_stop():
    df = readings_with_median(expected_level=0.0, reading_now=0.0, median_ref=100.0)
    assert ratio_at_week3(df) == pytest.approx(1.0)


def test_real_rise_from_a_tiny_expected_is_still_a_spike():
    # expected 0, reading 440, floor 10 -> ratio 44
    df = readings_with_median(expected_level=0.0, reading_now=440.0, median_ref=100.0)
    assert ratio_at_week3(df) == pytest.approx(44.0)
