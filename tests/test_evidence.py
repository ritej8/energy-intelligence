import json

import numpy as np
import pandas as pd
import pytest

from evidence import LIMITS, build_evidence, evidence_for_events, validate_evidence, write_jsonl

T0 = pd.Timestamp("2016-03-01 22:00")


def full_event(**over):
    row = {
        "event_id": np.int64(7), "incident_id": np.int64(3), "building_id": np.int64(1253),
        "site_id": 9.0, "primary_use": "Education",
        "start": T0, "end": T0 + pd.Timedelta(hours=11), "duration_hours": 12.0,
        "scored_hours": 12, "missing_hours": 0.0, "peak_time": T0 + pd.Timedelta(hours=3),
        "max_score": 0.9991234, "mean_score": 0.97, "anomalous_hours": 12, "seed_hours": 9,
        "peak_meter_reading": 0.0, "peak_expected_reading": 330.25, "peak_mediane_ref": 320.0,
        "ratio_min": 0.0, "ratio_mean": 0.01, "ratio_max": 0.05, "reading_range": 0.0,
        "cat_forme": "arrêt complet", "cat_duree": "soutenue", "cat_portee": "majorité du site",
        "cat_moment": "nuit", "flat_reading": np.bool_(True),
        "category": "arrêt complet · soutenue · majorité du site · nuit · valeur constante",
        "priority": "haute", "priority_points": np.int64(8), "priority_reasons": "forme +3, durée +2, portée +2, score +1",
        "site_buildings_affected": 14, "site_share_affected": 0.93,
    }
    row.update(over)
    return row


DETECTION = {"model": "HistGradientBoostingClassifier", "threshold": 0.906, "continue_threshold": 0.7}


def test_full_event_gives_all_blocks_with_plain_json_types():
    ev = build_evidence(full_event(), detection=DETECTION)
    assert ev["event_id"] == 7 and isinstance(ev["event_id"], int)
    assert ev["building"] == {"building_id": 1253, "site_id": 9, "primary_use": "Education"}
    assert isinstance(ev["building"]["site_id"], int)           # 9.0 from a float column becomes 9
    assert ev["period"]["start"] == "2016-03-01T22:00:00"
    assert ev["period"]["peak_time"] == "2016-03-02T01:00:00"
    assert ev["detection"]["model"] == "HistGradientBoostingClassifier"
    assert ev["detection"]["max_score"] == 0.999
    assert ev["observation"]["expected_at_peak_hour"] == 330.25
    assert ev["category"]["constant_reading"] is True
    assert ev["priority"] == {"level": "haute", "points": 8, "reasons": "forme +3, durée +2, portée +2, score +1"}
    assert ev["site_context"]["buildings_affected_at_same_time"] == 14
    json.dumps(ev, allow_nan=False)


def test_missing_and_nan_values_become_null_not_invented():
    ev = build_evidence(full_event(peak_expected_reading=float("nan"), primary_use=None,
                                   peak_mediane_ref=pd.NA, ratio_max=np.nan))
    assert ev["observation"]["expected_at_peak_hour"] is None
    assert ev["observation"]["usual_level_28_days"] is None
    assert ev["observation"]["ratio_max"] is None
    assert ev["building"]["primary_use"] is None
    json.dumps(ev, allow_nan=False)


def test_minimal_event_still_works():
    ev = build_evidence({"event_id": 1, "building_id": 5, "start": T0, "end": T0})
    assert ev["category"]["shape"] is None and ev["priority"]["level"] is None
    assert ev["incident"] is None


def test_required_fields_are_enforced():
    with pytest.raises(ValueError):
        build_evidence({"event_id": 1, "building_id": 5, "start": T0})


def test_limits_state_that_the_cause_is_unknown():
    ev = build_evidence(full_event())
    assert ev["limits"] == list(LIMITS)
    assert "unknown" in ev["limits"][0].lower()
    assert not any(key in ev for key in ("cause", "diagnosis", "probable_cause"))


def test_incident_block_is_added_when_given():
    incident = pd.Series({"incident_id": 3, "n_buildings": 14, "n_events": 15,
                          "start": T0, "end": T0 + pd.Timedelta(hours=20), "duration_hours": 21.0,
                          "site_share_affected": 0.93})
    ev = build_evidence(full_event(), incident=incident)
    assert ev["incident"]["n_buildings"] == 14
    assert ev["incident"]["start"] == "2016-03-01T22:00:00"


def test_evidence_for_events_links_incidents_and_writes_jsonl(tmp_path):
    events = pd.DataFrame([full_event(), full_event(event_id=8, incident_id=4, building_id=99)])
    incidents = pd.DataFrame([
        {"incident_id": 3, "n_buildings": 14, "n_events": 15, "start": T0, "end": T0, "duration_hours": 1.0,
         "site_share_affected": 0.9}])
    items = evidence_for_events(events, DETECTION, incidents)
    assert len(items) == 2
    assert items[0]["incident"]["n_buildings"] == 14
    assert items[1]["incident"] is None                       # incident 4 not in the table
    path = tmp_path / "evidence.jsonl"
    write_jsonl(items, path)
    lines = path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[1])["building"]["building_id"] == 99


def test_validate_rejects_nan_and_missing_blocks():
    good = build_evidence(full_event())
    bad = dict(good)
    bad["observation"] = {"ratio_min": float("nan")}
    with pytest.raises(ValueError):
        validate_evidence(bad)
    del good["priority"]
    with pytest.raises(ValueError):
        validate_evidence(good)
