from datetime import datetime

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from backend.app.db.models import HourlyReading as R


def fetch_readings(session: Session, run_id: int, building_id: int, start: datetime | None,
                   end: datetime | None, resolution: str) -> list[dict]:
    """Measured hours only: an unmeasured hour has no row, so a gap stays a gap."""
    conditions = [R.run_id == run_id, R.building_id == building_id]
    if start is not None:
        conditions.append(R.ts >= start)
    if end is not None:
        conditions.append(R.ts <= end)
    if resolution == "daily":
        day = func.date_trunc("day", R.ts)
        stmt = (select(day.label("ts"), func.avg(R.meter_reading), func.avg(R.mediane_ref),
                       func.avg(R.expected_reading), func.max(R.score), func.count())
                .where(*conditions).group_by(day).order_by(day))
    else:
        stmt = (select(R.ts, R.meter_reading, R.mediane_ref, R.expected_reading, R.score, literal_column("1"))
                .where(*conditions).order_by(R.ts))
    return [
        {"ts": ts, "meter_reading": reading, "mediane_ref": ref, "expected_reading": expected,
         "score": score, "n_hours": int(n)}
        for ts, reading, ref, expected, score, n in session.execute(stmt).all()
    ]


def fetch_hours(session: Session, run_id: int, building_id: int, start: datetime | None,
                end: datetime | None) -> list[datetime]:
    """Only the timestamps of the measured hours (cheap), used to find gaps."""
    conditions = [R.run_id == run_id, R.building_id == building_id]
    if start is not None:
        conditions.append(R.ts >= start)
    if end is not None:
        conditions.append(R.ts <= end)
    return list(session.scalars(select(R.ts).where(*conditions).order_by(R.ts)))
