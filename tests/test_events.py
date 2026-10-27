import pandas as pd
import pytest

from events import group_into_events

T0 = pd.Timestamp("2016-03-01 00:00")


def make_df(building_id, flagged_hours, n_hours=12, absent_hours=(), site_id=1):
    """Hourly rows for one building: score 0.95 on flagged hours, 0.10 elsewhere."""
    hours = [h for h in range(n_hours) if h not in set(absent_hours)]
    return pd.DataFrame({
        "building_id": building_id,
        "site_id": site_id,
        "timestamp": [T0 + pd.Timedelta(hours=h) for h in hours],
        "score": [0.95 if h in flagged_hours else 0.10 for h in hours],
        "ratio": [0.2 if h in flagged_hours else 1.0 for h in hours],
        "meter_reading": [10.0 + h for h in hours],
        "mediane_ref": 50.0,
    })


def test_no_flag_returns_empty_frame_with_columns():
    out = group_into_events(make_df(1, flagged_hours=[]))
    assert out.empty
    assert {"event_id", "building_id", "start", "end", "duration_hours"} <= set(out.columns)


def test_one_block_of_three_hours():
    out = group_into_events(make_df(1, [4, 5, 6]))
    assert len(out) == 1
    row = out.iloc[0]
    assert row["duration_hours"] == 3
    assert row["anomalous_hours"] == 3
    assert row["scored_hours"] == 3
    assert row["missing_hours"] == 0


def test_max_gap_decides_between_one_and_two_events():
    df = make_df(1, [0, 3])                      # two normal hours between the flags
    assert len(group_into_events(df, max_gap=1)) == 2
    merged = group_into_events(df, max_gap=2)
    assert len(merged) == 1
    assert merged.iloc[0]["duration_hours"] == 4
    assert merged.iloc[0]["anomalous_hours"] == 2
    assert merged.iloc[0]["scored_hours"] == 4


def test_buildings_never_merge():
    df = pd.concat([make_df(1, [5]), make_df(2, [6])], ignore_index=True)
    out = group_into_events(df, max_gap=6)
    assert len(out) == 2
    assert set(out["building_id"]) == {1, 2}


def test_input_order_does_not_matter():
    df = pd.concat([make_df(1, [1, 2, 7]), make_df(2, [3])], ignore_index=True)
    shuffled = df.sample(frac=1, random_state=0)
    a = group_into_events(df, max_gap=2)
    b = group_into_events(shuffled, max_gap=2)
    pd.testing.assert_frame_equal(a, b)


def test_missing_row_inside_a_block_counts_as_gap_hour():
    df = make_df(1, [0, 2], absent_hours=[1])    # hour 1 has no row at all
    assert len(group_into_events(df, max_gap=0)) == 2
    merged = group_into_events(df, max_gap=1)
    assert len(merged) == 1
    row = merged.iloc[0]
    assert row["duration_hours"] == 3
    assert row["scored_hours"] == 2
    assert row["missing_hours"] == 1


def test_event_summary_columns():
    df = make_df(1, [2, 3, 4])
    df.loc[df["timestamp"] == T0 + pd.Timedelta(hours=3), "score"] = 0.99
    row = group_into_events(df).iloc[0]
    assert row["max_score"] == pytest.approx(0.99)
    assert row["peak_time"] == T0 + pd.Timedelta(hours=3)
    assert row["peak_meter_reading"] == 13.0
    assert row["peak_mediane_ref"] == 50.0
    assert row["ratio_min"] == pytest.approx(0.2)
    assert row["ratio_max"] == pytest.approx(0.2)
    assert row["site_id"] == 1


def test_threshold_is_inclusive():
    df = make_df(1, [3])
    df.loc[df["score"] > 0.5, "score"] = 0.906
    assert len(group_into_events(df, threshold=0.906)) == 1


def test_works_without_optional_columns():
    df = make_df(1, [3, 4])[["building_id", "timestamp", "score"]]
    out = group_into_events(df)
    assert len(out) == 1
    assert "site_id" not in out.columns


def test_invalid_inputs_raise():
    df = make_df(1, [3])
    with pytest.raises(ValueError):
        group_into_events(df.drop(columns="score"))
    with pytest.raises(ValueError):
        group_into_events(df, max_gap=-1)
    with pytest.raises(ValueError):
        group_into_events(pd.concat([df, df]))   # duplicate keys


# ---- Hysteresis (continue_threshold) ----------------------------------------

def scores_df(values, building_id=1):
    """One building, one score per hour, starting at T0."""
    return pd.DataFrame({
        "building_id": building_id,
        "timestamp": [T0 + pd.Timedelta(hours=h) for h in range(len(values))],
        "score": values,
    })


def test_no_hysteresis_by_default():
    df = scores_df([0.1, 0.7, 0.95, 0.8, 0.6, 0.55, 0.4, 0.1])
    out = group_into_events(df, threshold=0.906)
    assert len(out) == 1
    assert out.iloc[0]["duration_hours"] == 1


def test_hysteresis_extends_event_from_seed():
    df = scores_df([0.1, 0.7, 0.95, 0.8, 0.6, 0.55, 0.4, 0.1])
    out = group_into_events(df, threshold=0.906, continue_threshold=0.5)
    assert len(out) == 1
    row = out.iloc[0]
    assert row["start"] == T0 + pd.Timedelta(hours=1)      # 0.7 is above 0.5
    assert row["end"] == T0 + pd.Timedelta(hours=5)        # 0.4 stops it
    assert row["duration_hours"] == 5
    assert row["anomalous_hours"] == 5
    assert row["seed_hours"] == 1


def test_run_without_seed_is_dropped():
    df = scores_df([0.1, 0.6, 0.7, 0.6, 0.1, 0.1, 0.95, 0.1])
    out = group_into_events(df, threshold=0.906, continue_threshold=0.5)
    assert len(out) == 1                                   # only the seeded one
    assert out.iloc[0]["start"] == T0 + pd.Timedelta(hours=6)


def test_hysteresis_with_equal_thresholds_is_identical():
    df = pd.concat([make_df(1, [1, 2, 7]), make_df(2, [3])], ignore_index=True)
    a = group_into_events(df, threshold=0.906, max_gap=1)
    b = group_into_events(df, threshold=0.906, max_gap=1, continue_threshold=0.906)
    pd.testing.assert_frame_equal(a, b)


def test_continue_threshold_above_threshold_raises():
    with pytest.raises(ValueError):
        group_into_events(scores_df([0.5, 0.95]), threshold=0.9, continue_threshold=0.95)


# ---- ratio_column ------------------------------------------------------------

def test_ratio_column_changes_only_the_ratio_summary():
    df = make_df(1, [3, 4])
    df["ratio_expected"] = 5.0
    a = group_into_events(df)
    b = group_into_events(df, ratio_column="ratio_expected")
    assert b.iloc[0]["ratio_min"] == 5.0 and b.iloc[0]["ratio_max"] == 5.0
    assert a.iloc[0]["ratio_min"] == pytest.approx(0.2)
    assert (a["start"] == b["start"]).all() and (a["end"] == b["end"]).all()


def test_unknown_ratio_column_raises():
    with pytest.raises(ValueError):
        group_into_events(make_df(1, [3]), ratio_column="nope")


def test_peak_expected_reading_is_kept():
    df = make_df(1, [3])
    df["expected_reading"] = 77.0
    assert group_into_events(df).iloc[0]["peak_expected_reading"] == 77.0


def test_reading_range_is_max_minus_min_of_the_event():
    df = make_df(1, [3, 4, 5])
    out = group_into_events(df).iloc[0]
    assert out["reading_range"] == 2.0                  # meter_reading 13, 14, 15
    flat = make_df(1, [3, 4, 5]).assign(meter_reading=7.0)
    assert group_into_events(flat).iloc[0]["reading_range"] == 0.0
