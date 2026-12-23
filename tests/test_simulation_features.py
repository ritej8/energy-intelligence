import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backend.app.services.simulation_features import MODEL_FEATURES, generate_building_features


def hourly_readings(periods: int, start: str = "2016-01-01 00:00") -> pd.Series:
    index = pd.date_range(start, periods=periods, freq="h")
    return pd.Series(np.full(periods, 100.0), index=index, name="meter_reading")


def test_feature_order_and_warmup_validity():
    readings = hourly_readings(500)

    features = generate_building_features(readings)

    expected_columns = [
        "hour", "weekday", "is_weekend", "hour_sin", "hour_cos",
        "weekday_sin", "weekday_cos", "is_holiday", "ratio", "lag_1",
        "lag_24", "lag_168", "mean_24", "std_24", "mean_168", "std_168",
        "diff_24", "diff_168", "z_168",
    ]
    assert list(features.columns[:len(MODEL_FEATURES)]) == expected_columns
    assert features.index[features["feature_valid"]][0] == readings.index[336]
    assert not features["feature_valid"].iloc[:336].any()


def test_missing_measurement_stays_missing_and_lists_invalid_features():
    readings = hourly_readings(500)
    missing_at = readings.index[400]
    readings.loc[missing_at] = np.nan

    features = generate_building_features(readings)

    row = features.loc[missing_at]
    assert pd.isna(row["ratio"])
    assert not row["feature_valid"]
    assert row["invalid_features"] == ("ratio", "diff_24", "diff_168", "z_168")


def test_us_federal_holiday_is_recomputed_from_timestamp():
    readings = hourly_readings(48, start="2016-07-04 00:00")

    features = generate_building_features(readings)

    assert features.loc[pd.Timestamp("2016-07-04 12:00"), "is_holiday"] == 1
    assert features.loc[pd.Timestamp("2016-07-05 12:00"), "is_holiday"] == 0


def test_future_readings_do_not_change_past_features():
    readings = hourly_readings(800)
    readings.iloc[450:] = np.arange(350, dtype=float) + 100
    changed = readings.copy()
    changed.iloc[601] += 1000
    cutoff = readings.index[600]

    original_features = generate_building_features(readings)
    changed_features = generate_building_features(changed)

    pd.testing.assert_frame_equal(
        original_features.loc[:cutoff, list(MODEL_FEATURES)],
        changed_features.loc[:cutoff, list(MODEL_FEATURES)],
    )


@pytest.mark.parametrize(
    ("readings", "error", "message"),
    [
        (pd.Series([1.0], index=pd.DatetimeIndex(["2016-01-01 00:30"])),
         ValueError, "whole hours"),
        (pd.Series([1.0], index=pd.DatetimeIndex(["2016-01-01 00:00"], tz="UTC")),
         ValueError, "timezone-naive"),
        (pd.Series([1.0, 2.0], index=pd.DatetimeIndex(["2016-01-01", "2016-01-01"])),
         ValueError, "unique"),
        (pd.Series([1.0, 2.0], index=pd.DatetimeIndex(["2016-01-01 01:00", "2016-01-01 00:00"])),
         ValueError, "chronologically"),
        (pd.Series([True], index=pd.DatetimeIndex(["2016-01-01"])),
         TypeError, "numeric"),
    ],
)
def test_invalid_input_is_rejected(readings, error, message):
    with pytest.raises(error, match=message):
        generate_building_features(readings)


def test_features_match_training_reference_when_source_data_is_configured():
    train_csv = os.environ.get("ENERGYGUARD_TRAIN_CSV")
    reference_parquet = os.environ.get("ENERGYGUARD_FEATURES_REFERENCE")
    if not train_csv or not reference_parquet:
        pytest.skip(
            "Set ENERGYGUARD_TRAIN_CSV and ENERGYGUARD_FEATURES_REFERENCE to run "
            "the full training-reference parity check."
        )

    train_path = Path(train_csv)
    reference_path = Path(reference_parquet)
    if not train_path.is_file() or not reference_path.is_file():
        raise FileNotFoundError("The configured training or feature-reference dataset does not exist.")

    reference = pd.read_parquet(
        reference_path,
        columns=["building_id", "timestamp", *MODEL_FEATURES],
    )
    building_ids = set(reference["building_id"].unique())
    raw = pd.read_csv(
        train_path,
        usecols=["building_id", "timestamp", "meter_reading"],
        parse_dates=["timestamp"],
    )
    raw = raw[raw["building_id"].isin(building_ids)]
    raw_by_building = raw.groupby("building_id", sort=False)
    reference_by_building = reference.groupby("building_id", sort=False)

    compared_rows = 0
    for building_id in sorted(building_ids):
        readings = (
            raw_by_building.get_group(building_id)
            .dropna(subset=["meter_reading"])
            .set_index("timestamp")["meter_reading"]
        )
        generated = generate_building_features(readings)
        expected = reference_by_building.get_group(building_id).set_index("timestamp")[list(MODEL_FEATURES)]
        actual = generated.loc[expected.index, list(MODEL_FEATURES)]

        assert generated.loc[expected.index, "feature_valid"].all()
        np.testing.assert_allclose(actual, expected, rtol=1e-10, atol=1e-12, equal_nan=True)
        compared_rows += len(expected)

    assert compared_rows == len(reference)
