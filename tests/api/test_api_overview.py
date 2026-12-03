"""Overview metrics, timeline and breakdown by usage, on the synthetic export:
20 days of hourly data (2016-02-01 00:00 Monday to 2016-02-20 23:00 Saturday), 6 buildings, 3 unmeasured hours
(building 103, 2016-02-03 05:00-07:00), 5 events: 3 on site 1 starting 2016-02-05 04:00, one on 2016-02-09 08:00
(building 201) and one on 2016-02-13 12:00 (building 202)."""

from datetime import datetime

import pytest
from sqlalchemy import text

API = "/api/v1"


@pytest.fixture(autouse=True)
def no_explanations(engine, loaded):
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM explanations"))


def timeline(client, **params):
    response = client.get(f"{API}/overview/timeline", params=params)
    assert response.status_code == 200, response.text
    return response.json()


# ---- metrics --------------------------------------------------------------------------------------

def test_every_metric_gives_its_numerator_denominator_and_definition(client, phase3):
    metrics = client.get(f"{API}/overview").json()["metrics"]
    assert set(metrics) == {"high_priority_event_share", "multi_building_event_share", "buildings_with_events_share",
                            "explained_event_share", "data_coverage"}
    assert all(m["definition"] and "denominator" in m for m in metrics.values())
    assert (metrics["high_priority_event_share"]["numerator"], metrics["high_priority_event_share"]["denominator"]) == (3, 5)
    assert metrics["high_priority_event_share"]["value"] == 0.6
    assert metrics["multi_building_event_share"]["value"] == 0.6
    assert (metrics["buildings_with_events_share"]["numerator"], metrics["buildings_with_events_share"]["denominator"]) == (5, 6)
    assert metrics["explained_event_share"]["value"] == 0.0
    coverage = metrics["data_coverage"]
    assert coverage["numerator"] == len(phase3["series"]) and coverage["denominator"] == 6 * 480
    assert coverage["value"] == pytest.approx(2877 / 2880, abs=1e-4)


def test_the_explained_share_follows_the_stored_explanations(client, engine):
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO explanations (event_id, language, prompt_version, status) "
                                "SELECT id, 'fr', 'explain_v1', 'ok' FROM events ORDER BY id LIMIT 1"))
        connection.execute(text("INSERT INTO explanations (event_id, language, prompt_version, status) "
                                "SELECT id, 'fr', 'explain_v1', 'provider_error' FROM events ORDER BY id DESC LIMIT 1"))
    assert client.get(f"{API}/overview").json()["metrics"]["explained_event_share"]["value"] == 0.2   # a failure does not count
    assert client.get(f"{API}/events", params={"has_explanation": True}).json()["total"] == 1
    assert client.get(f"{API}/events", params={"has_explanation": False}).json()["total"] == 4
    flags = [e["has_explanation"] for e in client.get(f"{API}/events", params={"page_size": 10}).json()["items"]]
    assert sorted(flags) == [False] * 4 + [True]


# ---- timeline -------------------------------------------------------------------------------------

def test_weeks_run_from_monday_to_monday_and_the_last_one_is_partial(client):
    body = timeline(client, bucket="week")
    buckets = body["buckets"]
    assert [b["bucket_start"] for b in buckets] == ["2016-02-01T00:00:00", "2016-02-08T00:00:00", "2016-02-15T00:00:00"]
    assert all(datetime.fromisoformat(b["bucket_start"]).weekday() == 0 for b in buckets)           # Monday
    assert buckets[0]["bucket_end"] == buckets[1]["bucket_start"]                                  # end is exclusive
    assert [b["hours_in_bucket"] for b in buckets] == [168, 168, 168]
    assert [b["hours_in_window"] for b in buckets] == [168, 168, 144]                              # data stops on Saturday
    assert [b["partial"] for b in buckets] == [False, False, True]
    assert (body["window_start"], body["window_end"]) == ("2016-02-01T00:00:00", "2016-02-20T23:00:00")
    assert "START time" in body["definition"] and "Monday" in body["definition"]


def test_events_are_counted_in_the_bucket_of_their_start_by_priority(client):
    buckets = timeline(client, bucket="week")["buckets"]
    assert [b["events_total"] for b in buckets] == [3, 2, 0]
    assert buckets[0]["events_by_priority"] == {"faible": 0, "moyenne": 0, "haute": 3}
    assert buckets[1]["events_by_priority"] == {"faible": 1, "moyenne": 1, "haute": 0}
    assert all(sum(b["events_by_priority"].values()) == b["events_total"] for b in buckets)


def test_the_rate_uses_the_measured_hours_of_the_bucket_as_denominator(client):
    first, second, third = timeline(client, bucket="week")["buckets"]
    assert first["measured_hours"] == 6 * 168 - 3                                                  # 3 unmeasured hours
    assert first["events_per_1000_measured_hours"] == pytest.approx(3 / 1005 * 1000, abs=1e-3)
    assert second["measured_hours"] == 6 * 168 and second["events_per_1000_measured_hours"] == pytest.approx(2 / 1008 * 1000, abs=1e-3)
    assert third["measured_hours"] == 6 * 144 and third["events_per_1000_measured_hours"] == 0.0    # zero events is a value


def test_the_buckets_add_up_to_the_events_of_the_export(client):
    body = timeline(client, bucket="week")
    assert body["total_events"] == sum(b["events_total"] for b in body["buckets"]) == client.get(f"{API}/overview").json()["counts"]["events"]
    assert sum(b["measured_hours"] for b in body["buckets"]) == client.get(f"{API}/overview").json()["readings"]["rows"]


def test_day_and_month_buckets(client):
    days = timeline(client, bucket="day")
    assert len(days["buckets"]) == 20 and not any(b["partial"] for b in days["buckets"])
    assert {b["bucket_start"][:10]: b["events_total"] for b in days["buckets"] if b["events_total"]} == {
        "2016-02-05": 3, "2016-02-09": 1, "2016-02-13": 1}
    (month,) = timeline(client, bucket="month")["buckets"]
    assert month["bucket_start"] == "2016-02-01T00:00:00" and month["bucket_end"] == "2016-03-01T00:00:00"
    assert month["hours_in_bucket"] == 29 * 24 and month["hours_in_window"] == 480 and month["partial"]   # 2016 is a leap year


def test_the_date_range_limits_the_window_and_flags_the_cut_bucket(client):
    body = timeline(client, bucket="week", start_from="2016-02-10T12:00:00")
    first = body["buckets"][0]
    assert body["window_start"] == "2016-02-10T12:00:00"
    assert first["bucket_start"] == "2016-02-08T00:00:00" and first["partial"] is True
    assert first["hours_in_window"] == 108 and first["events_total"] == 1       # only the event of 02-13 starts after 02-10 12:00
    assert body["total_events"] == 1
    aligned = timeline(client, bucket="week", start_from="2016-02-08T00:00:00")
    assert aligned["buckets"][0]["partial"] is False


def test_a_period_without_event_still_lists_buckets_with_zero(client):
    body = timeline(client, bucket="day", start_to="2016-02-03T23:00:00")
    assert len(body["buckets"]) == 3 and body["total_events"] == 0
    assert all(b["events_total"] == 0 and b["events_per_1000_measured_hours"] == 0.0 for b in body["buckets"])


def test_a_period_outside_the_data_is_empty_not_an_error(client):
    body = timeline(client, bucket="week", start_from="2017-01-01T00:00:00")
    assert body["buckets"] == [] and body["total_events"] == 0


def test_filters_apply_to_both_the_events_and_the_hours(client):
    site = timeline(client, bucket="week", site_id=1)
    assert site["total_events"] == 3 and sum(b["measured_hours"] for b in site["buckets"]) == 3 * 480 - 3
    building = timeline(client, bucket="week", building_id=201)
    assert building["total_events"] == 1 and sum(b["measured_hours"] for b in building["buckets"]) == 480
    use = timeline(client, bucket="week", primary_use="Education")                   # buildings 101, 102, 203
    assert use["total_events"] == 2 and sum(b["measured_hours"] for b in use["buckets"]) == 3 * 480


def test_timeline_errors(client, monkeypatch):
    assert client.get(f"{API}/overview/timeline", params={"building_id": 999}).status_code == 404
    bad = client.get(f"{API}/overview/timeline", params={"bucket": "year"})
    assert bad.status_code == 422 and bad.json()["details"][0]["field"] == "bucket"
    assert client.get(f"{API}/overview/timeline", params={"start_from": "2016-02-10T00:00:00Z"}).status_code == 422
    assert client.get(f"{API}/overview/timeline", params={"start_from": "2016-02-10", "start_to": "2016-02-01"}).status_code == 422
    monkeypatch.setattr("backend.app.services.overview.MAX_BUCKETS", 5)
    too_many = client.get(f"{API}/overview/timeline", params={"bucket": "day"})
    assert too_many.status_code == 422 and too_many.json()["details"][0]["field"] == "bucket"
    assert "coarser bucket" in too_many.json()["message"]


def test_without_readings_the_window_is_the_period_of_the_events(engine, loaded, phase3, make_client):
    from backend.app.ingestion.importer import import_run
    paths = phase3["paths"]
    import_run(engine, label="no-readings", events_path=paths["events.parquet"], incidents_path=paths["incidents.parquet"],
               evidence_path=paths["evidence.jsonl"])
    try:
        body = make_client().get(f"{API}/overview/timeline", params={"bucket": "day"}).json()
        assert body["window_start"] == "2016-02-05T04:00:00" and body["window_end"] == "2016-02-13T12:00:00"
        assert body["total_events"] == 5 and all(b["measured_hours"] == 0 for b in body["buckets"])
        assert all(b["events_per_1000_measured_hours"] is None for b in body["buckets"])      # no denominator: no rate
        assert [b["partial"] for b in body["buckets"]][0] is True                              # 02-05 starts at 04:00
    finally:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM pipeline_runs WHERE label = 'no-readings'"))
            connection.execute(text("UPDATE pipeline_runs SET is_active = true WHERE label = 'test-run'"))


# ---- by usage -------------------------------------------------------------------------------------

def by_use(client, **params):
    response = client.get(f"{API}/overview/by-use", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_by_use_rows_with_their_denominators(client):
    body = by_use(client)
    rows = {r["label"]: r for r in body["items"]}
    assert body["total_events"] == 5 and body["total_buildings"] == 6
    assert [r["label"] for r in body["items"]] == ["Education", "Office", "Lodging"]    # most events first, then name
    education = rows["Education"]
    assert (education["buildings"], education["buildings_with_events"], education["events"]) == (3, 2, 2)
    assert education["share_of_events"] == 0.4 and education["events_per_building"] == pytest.approx(2 / 3, abs=1e-3)
    assert education["measured_hours"] == 3 * 480
    assert education["events_per_1000_measured_hours"] == pytest.approx(2 / 1440 * 1000, abs=1e-3)
    office = rows["Office"]                                                              # building 103 has 3 unmeasured hours
    assert office["measured_hours"] == 480 + 477 and office["events_per_building"] == 1.0
    assert sum(r["events"] for r in body["items"]) == 5 and sum(r["buildings"] for r in body["items"]) == 6
    assert all(sum(r["events_by_priority"].values()) == r["events"] for r in body["items"])
    assert "denominator" in body["definition"]


def test_by_use_can_be_limited_to_a_site(client):
    body = by_use(client, site_id=1)
    assert [(r["label"], r["buildings"], r["events"]) for r in body["items"]] == [("Education", 2, 2), ("Office", 1, 1)]
    assert body["total_events"] == 3 and body["total_buildings"] == 3
    empty = by_use(client, site_id=99)
    assert empty["items"] == [] and empty["total_events"] == 0


def test_a_building_without_usage_is_shown_as_unknown(client, engine):
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO buildings (building_id, site_id) VALUES (9999, 1)"))
    try:
        unknown = next(r for r in by_use(client)["items"] if r["primary_use"] is None)
        assert unknown["label"] == "(unknown)" and unknown["buildings"] == 1 and unknown["events"] == 0
        assert unknown["events_per_building"] == 0.0 and unknown["events_per_1000_measured_hours"] is None
        assert unknown["share_of_events"] == 0.0
    finally:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM buildings WHERE building_id = 9999"))


def test_by_use_rejects_unknown_parameters(client):
    response = client.get(f"{API}/overview/by-use", params={"site": 1})
    assert response.status_code == 422 and response.json()["details"][0]["type"] == "extra_forbidden"
