"""Causal model features for historical simulation replay."""

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

MODEL_FEATURES = (
    "hour",
    "weekday",
    "is_weekend",
    "hour_sin",
    "hour_cos",
    "weekday_sin",
    "weekday_cos",
    "is_holiday",
    "ratio",
    "lag_1",
    "lag_24",
    "lag_168",
    "mean_24",
    "std_24",
    "mean_168",
    "std_168",
    "diff_24",
    "diff_168",
    "z_168",
)


def generate_building_features(meter_readings: pd.Series) -> pd.DataFrame:
    """Generate notebook-compatible features for one building's local hourly readings.

    Pass all available pre-simulation history as well as replay-period readings.
    Missing hours remain NaN; ``invalid_features`` explains why a row is not scoreable.
    """
    if not isinstance(meter_readings, pd.Series):
        raise TypeError("meter_readings must be a pandas Series indexed by timestamps.")

    timestamps = meter_readings.index
    if not isinstance(timestamps, pd.DatetimeIndex):
        raise TypeError("meter_readings must use a DatetimeIndex.")
    if timestamps.hasnans:
        raise ValueError("meter_readings timestamps cannot be missing.")
    if timestamps.tz is not None:
        raise ValueError("meter_readings timestamps must be timezone-naive local time.")
    if timestamps.has_duplicates:
        raise ValueError("meter_readings timestamps must be unique.")
    if not timestamps.is_monotonic_increasing:
        raise ValueError("meter_readings timestamps must be sorted chronologically.")
    if not timestamps.equals(timestamps.floor("h")):
        raise ValueError("meter_readings timestamps must be aligned to whole hours.")
    if meter_readings.empty:
        raise ValueError("at least one meter reading timestamp is required.")
    if not pd.api.types.is_numeric_dtype(meter_readings.dtype) or pd.api.types.is_bool_dtype(
        meter_readings.dtype
    ):
        raise TypeError("meter_readings values must be numeric.")

    readings = meter_readings.astype("float64")
    if np.isinf(readings.to_numpy()).any():
        raise ValueError("meter_readings values cannot be infinite.")

    hours = pd.date_range(timestamps[0], timestamps[-1], freq="h")
    readings = readings.reindex(hours)
    mediane_ref = readings.shift(1).rolling(672, min_periods=168).median()
    ratio = readings / mediane_ref.where(mediane_ref > 0)

    features = pd.DataFrame(index=hours)
    features["hour"] = hours.hour
    features["weekday"] = hours.dayofweek
    features["is_weekend"] = (hours.dayofweek >= 5).astype(int)
    features["hour_sin"] = np.sin(2 * np.pi * hours.hour / 24)
    features["hour_cos"] = np.cos(2 * np.pi * hours.hour / 24)
    features["weekday_sin"] = np.sin(2 * np.pi * hours.dayofweek / 7)
    features["weekday_cos"] = np.cos(2 * np.pi * hours.dayofweek / 7)
    holidays = USFederalHolidayCalendar().holidays(
        start=hours[0].normalize(),
        end=hours[-1].normalize(),
    )
    features["is_holiday"] = hours.normalize().isin(holidays).astype("int8")
    features["ratio"] = ratio

    for lag in (1, 24, 168):
        features[f"lag_{lag}"] = ratio.shift(lag)

    ratio_past = ratio.shift(1)
    for window in (24, 168):
        rolling = ratio_past.rolling(window, min_periods=window // 2)
        features[f"mean_{window}"] = rolling.mean()
        features[f"std_{window}"] = rolling.std()

    features["diff_24"] = ratio - features["lag_24"]
    features["diff_168"] = ratio - features["lag_168"]
    features["z_168"] = (ratio - features["mean_168"]) / features["std_168"].clip(lower=0.05)
    features = features.loc[:, list(MODEL_FEATURES)]
    features.index.name = "timestamp"

    invalid = ~np.isfinite(features.to_numpy(dtype=np.float64))
    features["feature_valid"] = ~invalid.any(axis=1)
    features["invalid_features"] = [
        tuple(name for name, is_invalid in zip(MODEL_FEATURES, row, strict=True) if is_invalid)
        for row in invalid
    ]
    return features
