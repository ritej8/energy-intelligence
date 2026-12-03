"""Time-series helpers. All timestamps are local site time, without a time zone: the naive clock is used,
so a day always has 24 hours and a week 168 (no daylight-saving arithmetic).

Definitions used by the API:
  * a measured hour has a row; an unmeasured hour has none (it is a gap, never a zero);
  * coverage window = requested range limited to the building's first and last measured hour;
  * expected hours = clock hours in that window, both ends included;
  * coverage ratio = measured hours / expected hours.
"""

from datetime import datetime, timedelta

from backend.app.api import schemas

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)


def ceil_hour(value: datetime) -> datetime:
    floored = value.replace(minute=0, second=0, microsecond=0)
    return floored if floored == value else floored + HOUR


def floor_hour(value: datetime) -> datetime:
    return value.replace(minute=0, second=0, microsecond=0)


def clock_hours(start: datetime, end: datetime) -> int:
    """Hours from start to end inclusive (0 when end is before start)."""
    return int((end - start) / HOUR) + 1 if end >= start else 0


def coverage_window(requested_start: datetime | None, requested_end: datetime | None,
                    first: datetime | None, last: datetime | None) -> tuple[datetime, datetime] | None:
    """The requested range limited to the measured series, aligned on whole hours. None when it is empty."""
    if first is None or last is None:
        return None
    start = max(ceil_hour(requested_start), first) if requested_start else first
    end = min(floor_hour(requested_end), last) if requested_end else last
    return (start, end) if end >= start else None


def make_coverage(window: tuple[datetime, datetime] | None, measured: int) -> schemas.Coverage:
    if window is None:
        return schemas.Coverage(window_start=None, window_end=None, measured_hours=measured, expected_hours=0, ratio=None)
    expected = clock_hours(*window)
    return schemas.Coverage(window_start=window[0], window_end=window[1], measured_hours=measured,
                            expected_hours=expected, ratio=round(measured / expected, 4) if expected else None)


def find_gaps(hours: list[datetime]) -> list[schemas.Gap]:
    """Runs of unmeasured hours BETWEEN two measured hours (before the first and after the last are not gaps)."""
    gaps = []
    for previous, current in zip(hours, hours[1:]):
        missing = int((current - previous) / HOUR) - 1
        if missing > 0:
            gaps.append(schemas.Gap(start=previous + HOUR, end=current - HOUR, hours=missing))
    return gaps


def finish_points(rows: list[dict], resolution: str, window: tuple[datetime, datetime] | None) -> list[schemas.ReadingPoint]:
    """Add expected_hours / partial. A daily point is partial when its day is cut by the coverage window."""
    points = []
    for row in rows:
        if resolution == "daily" and window is not None:
            day_start, day_end = row["ts"], row["ts"] + DAY - HOUR
            expected = clock_hours(max(day_start, window[0]), min(day_end, window[1]))
        else:
            expected = 1 if resolution == "hourly" else 24
        points.append(schemas.ReadingPoint(**row, expected_hours=expected,
                                           partial=resolution == "daily" and expected < 24))
    return points
