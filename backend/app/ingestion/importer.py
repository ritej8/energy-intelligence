"""Load a Phase 3 export into PostgreSQL.

Inputs are files only (parquet / jsonl / json): the API side never imports the
notebook code. The whole import runs in one transaction, so a failure leaves the
database as it was. Importing an existing label needs `replace=True`.
"""

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from backend.app.db.models import (
    Building, Event, EventEvidence, Incident, PipelineRun,
)
from backend.app.ingestion import checks

BUILDING_METADATA = ("site_id", "primary_use", "square_feet", "year_built", "floor_count")
READING_OPTIONAL = ("mediane_ref", "expected_reading", "score")
EVENT_DIRECT = tuple(c for c in checks.EVENT_COLUMNS if c not in ("event_id", "incident_id"))
INCIDENT_DIRECT = tuple(c for c in checks.INCIDENT_COLUMNS if c not in ("incident_id", "main_event_id"))


@dataclass
class ImportReport:
    run_id: int
    label: str
    counts: dict[str, int]
    warnings: list[str] = field(default_factory=list)


def py(value):
    """numpy / pandas scalar -> plain Python value (NaN and NaT become None)."""
    if value is None or value is pd.NaT or value is pd.NA:      # pd.NA comes from nullable Int64 columns
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return None if math.isnan(value) else float(value)
    return value


def read_evidence(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_readings(path: Path) -> tuple[pd.DataFrame, list[str]]:
    """Read the hourly series. Handles the first export, whose `expected_reading` was the 28-day median."""
    warnings: list[str] = []
    df = pd.read_parquet(path)
    missing = [c for c in ("building_id", "timestamp", "meter_reading") if c not in df.columns]
    if missing:
        raise checks.ImportCheckError([f"readings: missing column(s) {missing}"])
    manifest_path = path.with_name(path.stem + "_manifest.json")
    if manifest_path.exists() and "mediane_ref" not in df.columns and "expected_reading" in df.columns:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("expected_reading_source") == "mediane_ref":
            df = df.rename(columns={"expected_reading": "mediane_ref"})
            warnings.append("readings: legacy export, its 'expected_reading' is the 28-day median and was "
                            "imported as mediane_ref; the same-hour-of-week expected_reading and the score are empty")
    if "anomaly" in df.columns:
        df = df.drop(columns=["anomaly"])        # reference labels are not part of the application data
    for column in READING_OPTIONAL:
        if column not in df.columns:
            df[column] = np.nan
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    errors = []
    if df["timestamp"].dt.tz is not None:
        errors.append("readings: timestamps must be local site time without a time zone")
    if df["meter_reading"].isna().any():
        errors.append("readings: meter_reading has missing values (unmeasured hours must have no row)")
    if df.duplicated(["building_id", "timestamp"]).any():
        errors.append("readings: duplicated (building_id, timestamp)")
    if errors:
        raise checks.ImportCheckError(errors)
    return df[["building_id", "timestamp", "meter_reading", *READING_OPTIONAL]], warnings


def _building_rows(events: pd.DataFrame, readings: pd.DataFrame | None, metadata: pd.DataFrame | None) -> list[dict]:
    base = events.groupby("building_id").agg(site_id=("site_id", "first"), primary_use=("primary_use", "first"))
    if metadata is not None:
        metadata = metadata.set_index("building_id")
        base = base.reindex(base.index.union(metadata.index))
        for column in BUILDING_METADATA:
            if column in metadata.columns:
                base[column] = base[column].combine_first(metadata[column]) if column in base else metadata[column]
    if readings is not None:
        base = base.reindex(base.index.union(readings["building_id"].unique()))
    rows = []
    for building_id, row in base.iterrows():
        record = {"building_id": int(building_id)}
        for column in BUILDING_METADATA:
            value = py(row[column]) if column in row.index else None
            if value is not None and column not in ("primary_use",):
                value = int(value)
            record[column] = value
        rows.append(record)
    return rows


def _copy_readings(session: Session, run_id: int, readings: pd.DataFrame, chunk: int = 200_000) -> None:
    """Bulk load with COPY (about a million rows in a few seconds, instead of minutes with INSERT)."""
    raw = session.connection().connection.driver_connection
    sql = ("COPY hourly_readings (run_id, building_id, ts, meter_reading, mediane_ref, expected_reading, score) "
           "FROM STDIN WITH (FORMAT csv)")
    with raw.cursor() as cur, cur.copy(sql) as copy:
        for start in range(0, len(readings), chunk):
            part = readings.iloc[start:start + chunk]
            frame = pd.DataFrame({
                "run_id": run_id,
                "building_id": part["building_id"].to_numpy(),
                "ts": part["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S").to_numpy(),
                "meter_reading": part["meter_reading"].to_numpy(),
                "mediane_ref": part["mediane_ref"].to_numpy(),
                "expected_reading": part["expected_reading"].to_numpy(),
                "score": part["score"].to_numpy(),
            })
            copy.write(frame.to_csv(index=False, header=False, na_rep=""))


def _readings_statistics(readings: pd.DataFrame) -> dict:
    per_building = readings.groupby("building_id")["timestamp"].agg(["min", "max", "size"])
    expected = float(((per_building["max"] - per_building["min"]) / pd.Timedelta(hours=1) + 1).sum())
    rows = int(per_building["size"].sum())
    return {
        "rows": rows,
        "buildings": int(len(per_building)),
        "first": readings["timestamp"].min().isoformat(),
        "last": readings["timestamp"].max().isoformat(),
        "expected_hours": int(expected),          # hours between each building's first and last reading
        "coverage_ratio": round(rows / expected, 4) if expected else None,
        "columns_filled": {c: int(readings[c].notna().sum()) for c in READING_OPTIONAL},
    }


def import_run(
    engine: Engine, *, label: str, events_path: Path, incidents_path: Path, evidence_path: Path,
    readings_path: Path | None = None, buildings_path: Path | None = None, rules_path: Path | None = None,
    replace: bool = False, activate: bool = True,
) -> ImportReport:
    events = pd.read_parquet(events_path)
    incidents = pd.read_parquet(incidents_path)
    evidence = read_evidence(evidence_path)
    readings, warnings = (None, [])
    if readings_path is not None:
        readings, warnings = load_readings(Path(readings_path))
    metadata = None
    if buildings_path is not None:
        buildings_path = Path(buildings_path)
        metadata = pd.read_parquet(buildings_path) if buildings_path.suffix == ".parquet" else pd.read_csv(buildings_path)

    errors = checks.check_events(events)
    if not errors:
        errors += checks.check_incidents(incidents, events)
        errors += checks.check_evidence(events, evidence)
    if errors:
        raise checks.ImportCheckError(errors)
    warnings += checks.detection_warnings(events, evidence)
    if readings is not None:
        warnings += checks.check_readings(events, readings)

    detection = evidence[0]["detection"]
    rules = json.loads(Path(rules_path).read_text(encoding="utf-8")) if rules_path else None
    counts = {"events": len(events), "incidents": len(incidents), "evidence": len(evidence)}
    source_info: dict = {"counts": counts, "files": {
        "events": Path(events_path).name, "incidents": Path(incidents_path).name,
        "evidence": Path(evidence_path).name,
        "readings": Path(readings_path).name if readings_path else None}}

    with Session(engine) as session, session.begin():
        existing = session.scalar(select(PipelineRun.id).where(PipelineRun.label == label))
        if existing is not None:
            if not replace:
                raise ValueError(f"A run labelled '{label}' already exists (use replace to overwrite it).")
            session.execute(delete(PipelineRun).where(PipelineRun.id == existing))   # cascades to the whole run
            session.flush()

        run = PipelineRun(
            label=label, is_active=False, model=detection.get("model"), threshold=py(detection.get("threshold")),
            continue_threshold=py(detection.get("continue_threshold")), max_gap_hours=detection.get("max_gap_hours"),
            evidence_schema_version=str(evidence[0].get("schema_version")), rules=rules)
        session.add(run)
        session.flush()

        # buildings (upsert: they outlive a run; a value already known is kept when the new one is empty)
        rows = _building_rows(events, readings, metadata)
        stmt = pg_insert(Building).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["building_id"],
            set_={c: func.coalesce(getattr(stmt.excluded, c), getattr(Building, c)) for c in BUILDING_METADATA})
        session.execute(stmt)

        incident_ids: dict[int, int] = {}
        incident_objects = []
        for rec in incidents.to_dict("records"):
            obj = Incident(run_id=run.id, export_incident_id=int(rec["incident_id"]),
                           main_event_export_id=int(rec["main_event_id"]),
                           **{c: py(rec[c]) for c in INCIDENT_DIRECT})
            incident_objects.append((int(rec["incident_id"]), obj))
        session.add_all(o for _, o in incident_objects)
        session.flush()
        incident_ids = {export_id: obj.id for export_id, obj in incident_objects}

        evidence_by_id = {r["event_id"]: r for r in evidence}
        event_objects = []
        for rec in events.to_dict("records"):
            reasons = checks.parse_priority_reasons(rec["priority_reasons"])
            record = evidence_by_id[int(rec["event_id"])]
            canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            obj = Event(
                run_id=run.id, export_event_id=int(rec["event_id"]), incident_id=incident_ids[int(rec["incident_id"])],
                **{c: py(rec[c]) for c in EVENT_DIRECT}, **reasons,
                evidence_row=EventEvidence(
                    schema_version=str(record.get("schema_version")), evidence=record,
                    sha256=hashlib.sha256(canonical.encode("utf-8")).hexdigest()))
            event_objects.append(obj)
        session.add_all(event_objects)
        session.flush()

        if readings is not None:
            _copy_readings(session, run.id, readings)
            source_info["readings"] = _readings_statistics(readings)
            counts["readings"] = len(readings)
        counts["buildings"] = len(rows)
        source_info["warnings"] = warnings
        run.source_info = source_info

        if activate:
            session.execute(update(PipelineRun).where(PipelineRun.id != run.id).values(is_active=False))
            session.flush()
            run.is_active = True
        run_id = run.id

    return ImportReport(run_id=run_id, label=label, counts=counts, warnings=warnings)
