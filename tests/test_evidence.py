import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.llm.evidence_schema import Evidence, Duration, Moment, PriorityLevel, Scope, Shape

SAMPLE_FILE = Path(__file__).parent / "evidence_sample.jsonl"


def real_records():
    return [json.loads(line) for line in SAMPLE_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.fixture
def record():
    return copy.deepcopy(real_records()[0])


def rejected(record):
    with pytest.raises(ValidationError):
        Evidence.model_validate(record)


# ---- valid inputs -----------------------------------------------------------

def test_real_records_are_valid():
    for rec in real_records():
        Evidence.model_validate(rec)


def test_timestamps_become_datetimes(record):
    e = Evidence.model_validate(record)
    assert e.period.start.year == 2016 and e.period.end > e.period.start


def test_one_hour_event_is_valid(record):
    record["period"].update(start="2016-01-20T03:00:00", end="2016-01-20T03:00:00",
                            duration_hours=1.0, scored_hours=1, missing_hours=0.0, peak_time="2016-01-20T03:00:00")
    record["detection"].update(flagged_hours=1, seed_hours=1)
    Evidence.model_validate(record)


def test_track_record_is_optional_and_parsed_when_present(record):
    assert Evidence.model_validate(record).track_record is None
    record["track_record"] = {"group": "haute · un seul bâtiment", "events_in_reference": 259,
                              "share_matching_labeled_anomaly": 0.687, "meaning": "prediction quality, not cause"}
    assert Evidence.model_validate(record).track_record.share_matching_labeled_anomaly == 0.687


def test_detection_keeps_extra_parameters(record):
    record["detection"]["custom_parameter"] = 42
    assert Evidence.model_validate(record).detection.custom_parameter == 42


# ---- rejected inputs --------------------------------------------------------

def test_end_before_start_is_rejected(record):
    record["period"]["end"] = "2016-01-19T10:00:00"
    rejected(record)


def test_wrong_duration_is_rejected(record):
    record["period"]["duration_hours"] = 99.0
    rejected(record)


def test_scored_plus_missing_must_match_duration(record):
    record["period"]["missing_hours"] = 3.0
    rejected(record)


def test_peak_outside_the_event_is_rejected(record):
    record["period"]["peak_time"] = "2016-02-01T00:00:00"
    rejected(record)


@pytest.mark.parametrize("path,value", [
    (("priority", "level"), "urgent"),
    (("category", "shape"), "banana"),
    (("category", "duration"), "eternelle"),
    (("category", "scope"), "tout le pays"),
    (("category", "moment"), "midi"),
])
def test_unknown_labels_are_rejected(record, path, value):
    record[path[0]][path[1]] = value
    rejected(record)


@pytest.mark.parametrize("path,value", [
    (("observation", "ratio_min"), -5),
    (("observation", "reading_at_peak_hour"), -1),
    (("site_context", "share_of_site_affected"), 1.7),
    (("detection", "max_score"), 1.2),
    (("detection", "threshold"), -0.1),
    (("priority", "points"), -1),
])
def test_out_of_range_numbers_are_rejected(record, path, value):
    record[path[0]][path[1]] = value
    rejected(record)


def test_continue_threshold_above_threshold_is_rejected(record):
    record["detection"]["continue_threshold"] = 0.95
    rejected(record)


def test_seed_hours_above_flagged_hours_is_rejected(record):
    record["detection"]["seed_hours"] = 20
    rejected(record)


def test_unknown_top_level_field_is_rejected(record):
    record["cause"] = "chiller failure"
    rejected(record)


def test_unknown_nested_field_is_rejected(record):
    record["priority"]["probable_cause"] = "x"
    rejected(record)


def test_missing_limits_is_rejected(record):
    record["limits"] = []
    rejected(record)


def test_missing_category_is_rejected(record):
    del record["category"]["shape"]
    rejected(record)


def test_wrong_schema_version_is_rejected(record):
    record["schema_version"] = "2.0"
    rejected(record)


def test_incident_id_mismatch_is_rejected(record):
    record["incident_id"] = 1
    rejected(record)


def test_incident_with_fewer_events_than_buildings_is_rejected(record):
    record["incident"]["n_events"] = 2
    rejected(record)


def test_affected_buildings_cannot_exceed_incident_buildings(record):
    record["site_context"]["buildings_affected_at_same_time"] = 500
    rejected(record)


# ---- contract with the decision engine --------------------------------------

def test_labels_match_the_decision_engine():
    categories = pytest.importorskip("categories")
    priority = pytest.importorskip("priority")
    from typing import get_args
    assert set(get_args(Shape)) == set(categories.FORME)
    assert set(get_args(Duration)) == set(categories.DUREE)
    assert set(get_args(Scope)) == set(categories.PORTEE)
    assert set(get_args(Moment)) == set(categories.MOMENT)
    assert set(get_args(PriorityLevel)) == {priority.LOW, priority.MEDIUM, priority.HIGH}