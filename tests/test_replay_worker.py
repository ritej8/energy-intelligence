import numpy as np
import pandas as pd
import pytest

from backend.app.services.replay_worker import ReplayRunError, prepare_replay_features
from backend.app.services.simulation_features import MODEL_FEATURES
from backend.app.api.schemas import SimulationCreate


def readings(periods: int = 500, value: float = 100.0) -> pd.Series:
    index = pd.date_range("2016-01-01 00:00", periods=periods, freq="h")
    return pd.Series(np.full(periods, value), index=index, name="meter_reading")


def test_preparation_keeps_buildings_independent_and_groups_same_timestamp():
    building_a = readings(value=100.0)
    building_b = readings(value=1000.0)
    start = building_a.index[336]
    prepared = prepare_replay_features(
        {101: building_a, 102: building_b},
        start,
        start + pd.Timedelta(hours=2),
    )

    at_start = prepared.xs(start, level="timestamp")
    assert at_start.index.tolist() == [101, 102]
    assert at_start["ratio"].tolist() == [1.0, 1.0]
    assert at_start["feature_valid"].all()
    assert list(prepared.columns[:len(MODEL_FEATURES)]) == list(MODEL_FEATURES)


def test_resume_cursor_excludes_committed_hours_but_retains_available_history():
    source = readings()
    start = source.index[336]
    cursor = start

    prepared = prepare_replay_features(
        {101: source, 102: source.copy()},
        start,
        start + pd.Timedelta(hours=2),
        last_processed_ts=cursor,
    )

    timestamps = prepared.index.get_level_values("timestamp")
    assert timestamps.min() == start + pd.Timedelta(hours=1)
    assert timestamps.max() == start + pd.Timedelta(hours=2)
    assert len(prepared) == 4


def test_preparation_preserves_and_explains_unscoreable_measurements():
    source = readings()
    missing_at = source.index[400]
    source.loc[missing_at] = np.nan

    prepared = prepare_replay_features({101: source}, missing_at, missing_at)

    row = prepared.loc[(missing_at, 101)]
    assert not row["feature_valid"]
    assert row["invalid_features"] == ("ratio", "diff_24", "diff_168", "z_168")


def test_preparation_rejects_non_hourly_replay_bounds():
    source = readings()
    with pytest.raises(ReplayRunError, match="aligned to whole hours"):
        prepare_replay_features(
            {101: source},
            source.index[336] + pd.Timedelta(minutes=30),
            source.index[337],
        )


def test_empty_source_for_a_building_does_not_create_fabricated_readings():
    empty = pd.Series(
        [],
        index=pd.DatetimeIndex([], name="timestamp"),
        dtype="float64",
        name="meter_reading",
    )

    prepared = prepare_replay_features(
        {101: empty},
        pd.Timestamp("2016-01-01 00:00"),
        pd.Timestamp("2016-01-01 01:00"),
    )

    assert prepared.empty


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("period_start", "2016-01-15T00:30:00"),
        ("period_end", "2016-01-15T01:00:01"),
    ],
)
def test_simulation_request_rejects_non_hourly_period_bounds(field: str, value: str):
    payload = {
        "source_run_id": 1,
        "period_start": "2016-01-15T00:00:00",
        "period_end": "2016-01-15T01:00:00",
        "building_ids": [101],
        "speed": 1,
    }
    payload[field] = value

    with pytest.raises(ValueError, match="aligned to whole hours"):
        SimulationCreate.model_validate(payload)
