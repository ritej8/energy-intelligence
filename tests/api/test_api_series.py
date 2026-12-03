"""Time series: a missing hour is a gap, never a zero; coverage has a stated denominator."""

import pytest

API = "/api/v1"


def readings(client, building, **params):
    response = client.get(f"{API}/buildings/{building}/readings", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_a_building_with_a_hole_reports_the_gap_and_the_coverage(client):
    body = readings(client, 103)
    assert body["gaps"] == [{"start": "2016-02-03T05:00:00", "end": "2016-02-03T07:00:00", "hours": 3}]
    assert len(body["points"]) == 477 and all(p["meter_reading"] is not None for p in body["points"])
    assert not any(p["ts"] in ("2016-02-03T05:00:00", "2016-02-03T06:00:00", "2016-02-03T07:00:00") for p in body["points"])
    coverage = body["coverage"]
    assert (coverage["measured_hours"], coverage["expected_hours"]) == (477, 480)
    assert coverage["ratio"] == pytest.approx(477 / 480, abs=1e-4)
    assert (coverage["window_start"], coverage["window_end"]) == ("2016-02-01T00:00:00", "2016-02-20T23:00:00")


def test_a_complete_series_has_no_gap(client):
    body = readings(client, 101)
    assert body["gaps"] == [] and body["coverage"]["ratio"] == 1.0 and len(body["points"]) == 480
    assert {p["expected_hours"] for p in body["points"]} == {1} and not any(p["partial"] for p in body["points"])


def test_daily_points_keep_the_gap_visible(client):
    body = readings(client, 103, resolution="daily")
    assert len(body["points"]) == 20 and body["resolution"] == "daily"
    feb3 = next(p for p in body["points"] if p["ts"] == "2016-02-03T00:00:00")
    assert (feb3["n_hours"], feb3["expected_hours"], feb3["partial"]) == (21, 24, False)   # 3 hours missing, day inside window
    assert body["gaps"] == [{"start": "2016-02-03T05:00:00", "end": "2016-02-03T07:00:00", "hours": 3}]
    assert body["coverage"]["measured_hours"] == 477


def test_the_requested_range_defines_the_expected_hours(client):
    body = readings(client, 101, start="2016-02-01T10:30:00", end="2016-02-02T05:15:00")
    assert len(body["points"]) == 19                                    # 11:00 on the 1st to 05:00 on the 2nd
    assert body["coverage"]["window_start"] == "2016-02-01T11:00:00" and body["coverage"]["window_end"] == "2016-02-02T05:00:00"
    assert body["coverage"]["expected_hours"] == 19 and body["coverage"]["ratio"] == 1.0


def test_days_cut_by_the_range_are_partial_with_their_own_denominator(client):
    points = readings(client, 101, start="2016-02-01T12:00:00", end="2016-02-03T11:00:00", resolution="daily")["points"]
    assert [(p["n_hours"], p["expected_hours"], p["partial"]) for p in points] == [(12, 12, True), (24, 24, False), (12, 12, True)]
    cut = readings(client, 103, start="2016-02-03T00:00:00", end="2016-02-03T11:00:00", resolution="daily")["points"]
    assert [(p["n_hours"], p["expected_hours"], p["partial"]) for p in cut] == [(9, 12, True)]


def test_a_range_outside_the_series_is_empty_not_an_error(client):
    body = readings(client, 101, start="2017-01-01T00:00:00")
    assert body["points"] == [] and body["gaps"] == []
    assert body["coverage"] == {"window_start": None, "window_end": None, "measured_hours": 0,
                                "expected_hours": 0, "ratio": None}


def test_a_building_without_any_reading_has_an_empty_series(client, engine):
    from sqlalchemy import text
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO buildings (building_id, site_id) VALUES (9998, 2)"))
    try:
        body = readings(client, 9998)
        assert body["points"] == [] and body["coverage"]["ratio"] is None
        detail = client.get(f"{API}/buildings/9998").json()
        assert detail["readings_count"] == 0 and detail["expected_hours"] == 0 and detail["coverage_ratio"] is None
    finally:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM buildings WHERE building_id = 9998"))


def test_building_detail_states_its_coverage(client):
    complete, with_gap = client.get(f"{API}/buildings/101").json(), client.get(f"{API}/buildings/103").json()
    assert (complete["readings_count"], complete["expected_hours"], complete["coverage_ratio"]) == (480, 480, 1.0)
    assert (with_gap["readings_count"], with_gap["expected_hours"]) == (477, 480)
    assert with_gap["coverage_ratio"] == pytest.approx(477 / 480, abs=1e-4)


def test_the_event_window_reports_its_gaps_and_coverage(client):
    event = client.get(f"{API}/events", params={"building_id": 103}).json()["items"][0]       # starts 2016-02-05 04:00
    body = client.get(f"{API}/events/{event['id']}/window", params={"before_hours": 72, "after_hours": 6}).json()
    assert body["window_start"] == "2016-02-02T04:00:00"
    assert body["gaps"] == [{"start": "2016-02-03T05:00:00", "end": "2016-02-03T07:00:00", "hours": 3}]
    assert body["coverage"]["measured_hours"] == len(body["points"])
    assert body["coverage"]["expected_hours"] == body["coverage"]["measured_hours"] + 3


def test_series_parameters_are_validated(client):
    base = f"{API}/buildings/101/readings"
    assert client.get(base, params={"start": "2016-02-05T00:00:00", "end": "2016-02-01T00:00:00"}).status_code == 422
    assert client.get(base, params={"start": "2016-02-05T00:00:00+01:00"}).status_code == 422
    assert client.get(base, params={"resolution": "weekly"}).status_code == 422
    assert client.get(base, params={"from": "2016-02-05T00:00:00"}).status_code == 422          # misspelt parameter
    assert client.get(f"{API}/buildings/101/events", params={"page": 0}).status_code == 422
    window = f"{API}/events/1/window"
    assert client.get(window, params={"before_hours": -1}).status_code == 422
    assert client.get(window, params={"after_hours": 721}).status_code == 422
    assert client.get(f"{API}/buildings/999/readings").json()["code"] == "not_found"
