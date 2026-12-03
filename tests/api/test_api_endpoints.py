from datetime import datetime

import pytest

API = "/api/v1"


def test_health_reports_the_database_and_the_optional_components(client):
    body = client.get(f"{API}/health").json()
    assert body["status"] == "ok"
    assert body["components"]["database"]["status"] == "ok"
    assert body["components"]["llm"]["status"] == "not_configured"


def test_overview(client, phase3):
    body = client.get(f"{API}/overview").json()
    assert body["counts"]["events"] == 5 and body["counts"]["incidents"] == 3
    assert body["counts"]["buildings"] == 6 and body["counts"]["sites"] == 2
    assert body["events_by_priority"] == {"faible": 1, "moyenne": 1, "haute": 3}
    assert body["incidents_by_priority"] == {"faible": 1, "moyenne": 1, "haute": 1}
    assert body["events_by_shape"]["arrêt complet"] == 3
    assert body["run"]["threshold"] == 0.906
    assert body["readings"]["rows"] == len(phase3["series"])
    assert 0.99 < body["readings"]["coverage_ratio"] < 1       # three unmeasured hours


def test_events_list_is_sorted_by_severity_and_paginated(client):
    body = client.get(f"{API}/events").json()
    assert body["total"] == 5 and len(body["items"]) == 5
    points = [e["priority_points"] for e in body["items"]]
    assert points == sorted(points, reverse=True)
    page = client.get(f"{API}/events", params={"page_size": 2, "page": 2}).json()
    assert page["total"] == 5 and len(page["items"]) == 2 and page["page"] == 2


def test_events_filters(client):
    assert client.get(f"{API}/events", params={"priority": "haute"}).json()["total"] == 3
    assert client.get(f"{API}/events", params={"priority": ["moyenne", "faible"]}).json()["total"] == 2
    assert client.get(f"{API}/events", params={"cat_forme": "pic"}).json()["total"] == 1
    assert client.get(f"{API}/events", params={"cat_portee": "majorité du site"}).json()["total"] == 3
    assert client.get(f"{API}/events", params={"building_id": 201}).json()["total"] == 1
    assert client.get(f"{API}/events", params={"site_id": 1}).json()["total"] == 3
    assert client.get(f"{API}/events", params={"min_score": 0.99}).json()["total"] == 3
    assert client.get(f"{API}/events", params={"start_from": "2016-02-10T00:00:00"}).json()["total"] == 1
    assert client.get(f"{API}/events", params={"start_to": "2016-02-09T23:59:59"}).json()["total"] == 4


def test_invalid_parameters_are_rejected(client):
    assert client.get(f"{API}/events", params={"priority": "critique"}).status_code == 422
    assert client.get(f"{API}/events", params={"page_size": 1000}).status_code == 422
    assert client.get(f"{API}/events", params={"sort_by": "password"}).status_code == 422


def test_a_time_zone_in_a_query_is_refused(client):
    response = client.get(f"{API}/events", params={"start_from": "2016-02-10T00:00:00Z"})
    body = response.json()
    assert response.status_code == 422 and body["code"] == "validation_error"
    assert body["details"][0]["field"] == "start_from" and "time zone" in body["details"][0]["message"]


def test_event_detail_has_evidence_and_incident_without_changing_phase3_values(client, phase3):
    listed = client.get(f"{API}/events", params={"building_id": 101}).json()["items"][0]
    detail = client.get(f"{API}/events/{listed['id']}").json()
    original = phase3["events"].set_index("event_id").loc[detail["export_event_id"]]
    assert detail["priority"] == original["priority"] and detail["priority_points"] == original["priority_points"]
    assert detail["max_score"] == pytest.approx(original["max_score"])
    assert detail["evidence"]["schema_version"] == "1.0"
    assert detail["evidence"]["limits"], "the evidence record is returned whole, limits included"
    assert detail["incident"]["n_buildings"] == 3
    assert detail["points_shape"] + detail["points_duration"] + detail["points_scope"] \
        + detail["points_score"] + detail["points_constant"] == detail["priority_points"]
    assert detail["start"] == "2016-02-05T04:00:00"       # local time, no offset


def test_ratios_missing_in_phase3_stay_null(client):
    detail = client.get(f"{API}/events/{client.get(f'{API}/events').json()['items'][0]['id']}").json()
    assert "ratio_min" in detail          # the key is present; its value is a number or null, never invented


def test_unknown_event_is_a_404(client):
    response = client.get(f"{API}/events/999999")
    assert response.status_code == 404 and response.json()["code"] == "not_found"
    assert "not found" in response.json()["message"]


def test_event_window_covers_before_during_and_after(client):
    event = client.get(f"{API}/events", params={"building_id": 201}).json()["items"][0]
    body = client.get(f"{API}/events/{event['id']}/window", params={"before_hours": 6, "after_hours": 6}).json()
    stamps = [datetime.fromisoformat(p["ts"]) for p in body["points"]]
    assert stamps == sorted(stamps)
    assert len(stamps) == 3 + 6 + 6
    assert min(stamps) == datetime.fromisoformat(body["window_start"])
    assert body["peak_time"] and body["event"]["building_id"] == 201
    during = [p for p in body["points"] if event["start"] <= p["ts"] <= event["end"]]
    assert len(during) == 3 and all(p["score"] > 0.9 for p in during)


def test_incidents(client):
    body = client.get(f"{API}/incidents").json()
    assert body["total"] == 3 and body["items"][0]["priority"] == "haute"
    big = body["items"][0]
    assert big["n_buildings"] == 3 and big["main_event_id"] is not None
    detail = client.get(f"{API}/incidents/{big['id']}").json()
    assert len(detail["events"]) == 3 and {e["building_id"] for e in detail["events"]} == {101, 102, 103}
    assert client.get(f"{API}/incidents", params={"site_id": 2}).json()["total"] == 2
    assert client.get(f"{API}/incidents/999999").status_code == 404


def test_buildings_list_and_filters(client):
    body = client.get(f"{API}/buildings").json()
    assert body["total"] == 6
    first = body["items"][0]
    assert first["n_events"] >= 1
    by_id = {b["building_id"]: b for b in body["items"]}
    assert by_id[203]["n_events"] == 0 and by_id[203]["max_priority"] is None     # no event, still listed
    assert by_id[101]["max_priority"] == "haute" and by_id[201]["max_priority"] == "moyenne"
    assert client.get(f"{API}/buildings", params={"site_id": 1}).json()["total"] == 3
    assert client.get(f"{API}/buildings", params={"primary_use": "Education"}).json()["total"] == 3
    assert client.get(f"{API}/buildings", params={"q": "20"}).json()["total"] == 3


def test_building_detail(client):
    body = client.get(f"{API}/buildings/101").json()
    assert body["events_by_priority"] == {"faible": 0, "moyenne": 0, "haute": 1}
    assert body["readings_count"] == 480 and body["readings_first"] == "2016-02-01T00:00:00"
    assert body["square_feet"] == 1000 and body["year_built"] == 1950
    assert client.get(f"{API}/buildings/999").status_code == 404


def test_building_readings_hourly_and_daily(client):
    hourly = client.get(f"{API}/buildings/103/readings", params={"start": "2016-02-03T00:00:00",
                                                                  "end": "2016-02-03T23:00:00"}).json()
    assert len(hourly["points"]) == 24 - 3            # the three unmeasured hours are absent, not zero
    assert all(p["meter_reading"] is not None for p in hourly["points"])
    daily = client.get(f"{API}/buildings/103/readings", params={"resolution": "daily"}).json()
    assert len(daily["points"]) == 20 and daily["resolution"] == "daily"
    feb3 = next(p for p in daily["points"] if p["ts"].startswith("2016-02-03"))
    assert feb3["n_hours"] == 21


def test_building_events(client):
    body = client.get(f"{API}/buildings/201/events").json()
    assert body["total"] == 1 and body["items"][0]["cat_forme"] == "pic"
    assert client.get(f"{API}/buildings/999/events").status_code == 404


def test_rules_are_the_ones_exported_with_the_run(client):
    body = client.get(f"{API}/rules").json()
    assert body["rules"]["priority"]["high_min_points"] == 5
    assert body["rules"]["categories"]["stop_ratio"] == 0.05


def test_without_an_active_run_the_api_answers_503(engine, loaded, make_client):
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    client = make_client()
    with Session(engine) as s:
        s.execute(text("UPDATE pipeline_runs SET is_active = false"))
        s.commit()
    try:
        response = client.get(f"{API}/overview")
        assert response.status_code == 503 and response.json()["code"] == "no_active_run"
        message = response.json()["message"]
        assert "python" not in message and "backend" not in message          # no internal command or module path
        assert "Import the data" in response.json()["message"]
        assert client.get(f"{API}/health").status_code == 200       # health does not need data
    finally:
        with Session(engine) as s:
            s.execute(text("UPDATE pipeline_runs SET is_active = true WHERE label = 'test-run'"))
            s.commit()
