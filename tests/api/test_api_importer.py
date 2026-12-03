import json
from datetime import datetime

import pandas as pd
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.app.db.models import (
    Building, Event, EventEvidence, HourlyReading, Incident, PipelineRun,
)
from backend.app.ingestion.checks import ImportCheckError
from backend.app.ingestion.importer import import_run, load_readings


def _count(session, model):
    return session.scalar(select(func.count()).select_from(model))


def test_import_counts_and_relations(engine, loaded, phase3):
    with Session(engine) as s:
        assert loaded.counts["events"] == len(phase3["events"]) == _count(s, Event)
        assert loaded.counts["incidents"] == len(phase3["incidents"]) == _count(s, Incident)
        assert _count(s, EventEvidence) == len(phase3["evidence"])
        assert _count(s, HourlyReading) == len(phase3["series"])
        assert _count(s, Building) == 6
        # every event belongs to an incident of the same run
        orphans = s.scalar(text(
            "SELECT count(*) FROM events e JOIN incidents i ON i.id = e.incident_id WHERE i.run_id <> e.run_id"))
        assert orphans == 0


def test_run_is_active_and_carries_the_detector_settings(engine, loaded):
    with Session(engine) as s:
        run = s.scalar(select(PipelineRun).where(PipelineRun.label == "test-run"))
        assert run.is_active and run.threshold == 0.906 and run.continue_threshold == 0.7
        assert run.max_gap_hours == 0 and run.evidence_schema_version == "1.0"
        assert run.rules["priority"]["high_min_points"] == 5
        assert run.source_info["readings"]["rows"] == _count(s, HourlyReading)


def test_missing_hours_are_not_rows_and_never_zero(engine, loaded):
    with Session(engine) as s:
        # building 103 has 3 unmeasured hours on 2016-02-03 (05:00-07:00)
        n = s.scalar(select(func.count()).select_from(HourlyReading).where(
            HourlyReading.building_id == 103, HourlyReading.ts >= datetime(2016, 2, 3, 5),
            HourlyReading.ts <= datetime(2016, 2, 3, 7)))
        assert n == 0
        assert s.scalar(select(func.count()).select_from(HourlyReading).where(HourlyReading.meter_reading.is_(None))) == 0


def test_nulls_stay_null_and_priority_reasons_are_split(engine, loaded, phase3):
    with Session(engine) as s:
        event = s.scalar(select(Event).where(Event.export_event_id == 1))
        assert event.points_shape + event.points_duration + event.points_scope + event.points_score \
            + event.points_constant == event.priority_points
        buildings = {b.building_id: b for b in s.scalars(select(Building))}
        assert buildings[103].year_built is None and buildings[101].square_feet == 1000


def test_timestamps_have_no_time_zone(engine, loaded):
    with Session(engine) as s:
        types = dict(s.execute(text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name IN ('events', 'hourly_readings') AND column_name IN ('start', 'ts')")).all())
        assert set(types.values()) == {"timestamp without time zone"}


def test_reimport_needs_replace_and_is_idempotent(engine, loaded, phase3):
    paths = phase3["paths"]
    args = dict(label="test-run", events_path=paths["events.parquet"], incidents_path=paths["incidents.parquet"],
                evidence_path=paths["evidence.jsonl"], readings_path=paths["building_timeseries.parquet"])
    with pytest.raises(ValueError, match="already exists"):
        import_run(engine, **args)
    report = import_run(engine, replace=True, **args)
    with Session(engine) as s:
        assert _count(s, Event) == report.counts["events"]
        assert _count(s, PipelineRun) == 1
        assert s.scalar(select(func.count()).select_from(PipelineRun).where(PipelineRun.is_active)) == 1


def test_a_second_run_becomes_the_only_active_one(engine, loaded, phase3):
    paths = phase3["paths"]
    import_run(engine, label="second-run", events_path=paths["events.parquet"], incidents_path=paths["incidents.parquet"],
               evidence_path=paths["evidence.jsonl"])
    with Session(engine) as s:
        active = s.scalars(select(PipelineRun.label).where(PipelineRun.is_active)).all()
        assert active == ["second-run"]
        # the first run keeps its own events: ids are never reused across runs
        assert _count(s, Event) == 2 * len(phase3["events"])
    import_run(engine, label="test-run", events_path=paths["events.parquet"], incidents_path=paths["incidents.parquet"],
               evidence_path=paths["evidence.jsonl"], readings_path=paths["building_timeseries.parquet"],
               replace=True)
    with Session(engine) as s:
        s.execute(text("DELETE FROM pipeline_runs WHERE label = 'second-run'"))
        s.commit()


def test_inconsistent_evidence_stops_the_import(engine, phase3, tmp_path):
    paths = phase3["paths"]
    records = [json.loads(line) for line in paths["evidence.jsonl"].read_text(encoding="utf-8").splitlines()]
    records[0]["priority"]["level"] = "faible"          # evidence now disagrees with events
    bad = tmp_path / "evidence.jsonl"
    bad.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records), encoding="utf-8")
    with pytest.raises(ImportCheckError, match="evidence disagrees"):
        import_run(engine, label="bad", events_path=paths["events.parquet"],
                   incidents_path=paths["incidents.parquet"], evidence_path=bad)
    with Session(engine) as s:       # nothing was written
        assert s.scalar(select(func.count()).select_from(PipelineRun).where(PipelineRun.label == "bad")) == 0


def test_unknown_label_stops_the_import(engine, phase3, tmp_path):
    paths = phase3["paths"]
    events = pd.read_parquet(paths["events.parquet"])
    events.loc[0, "cat_forme"] = "forme inconnue"
    bad = tmp_path / "events.parquet"
    events.to_parquet(bad)
    with pytest.raises(ImportCheckError, match="unknown label"):
        import_run(engine, label="bad", events_path=bad, incidents_path=paths["incidents.parquet"],
                   evidence_path=paths["evidence.jsonl"])


def test_legacy_series_export_is_recognised(phase3, tmp_path):
    """The first export: 'expected_reading' was the 28-day median, and it carried the reference labels."""
    series = phase3["series"]
    legacy = tmp_path / "building_timeseries.parquet"
    pd.DataFrame({"building_id": series["building_id"], "timestamp": series["timestamp"],
                  "meter_reading": series["meter_reading"], "expected_reading": series["mediane_ref"],
                  "anomaly": 0}).to_parquet(legacy)
    (tmp_path / "building_timeseries_manifest.json").write_text(
        json.dumps({"expected_reading_source": "mediane_ref"}), encoding="utf-8")
    df, warnings = load_readings(legacy)
    assert "anomaly" not in df.columns
    assert df["mediane_ref"].notna().all() and df["expected_reading"].isna().all() and df["score"].isna().all()
    assert any("legacy export" in w for w in warnings)
