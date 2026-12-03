"""Backend completeness tests: explanation lists, runs that must not mix, empty or broken databases,
error shape, missing readings, bucket boundaries, OpenAPI. Everything runs on test databases only."""

import uuid
from contextlib import contextmanager
from datetime import datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from api_testdata import build_phase3
from backend.app.core.config import Settings
from backend.app.db.session import get_db
from backend.app.integrations.llm_gateway import LlmGateway
from backend.app.integrations.rag_gateway import RagGateway, Retrieval
from backend.app.main import create_app
from backend.llm.LLMadapter import LLMError
from test_api_explanations import PASSAGES, FakeLlm, FakeRag, ScriptedAdapter, evidence_of, good_json

API = "/api/v1"
ERROR_KEYS = {"code", "message", "details"}


# ---- helpers ---------------------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def clean_explanations(engine, loaded):
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM explanations"))


@contextmanager
def active_run(engine, label):
    """Make `label` the active run for the duration of the block, then give 'test-run' back."""
    with engine.begin() as connection:
        connection.execute(text("UPDATE pipeline_runs SET is_active = false"))
        connection.execute(text("UPDATE pipeline_runs SET is_active = true WHERE label = :label"), {"label": label})
    try:
        yield
    finally:
        with engine.begin() as connection:
            connection.execute(text("UPDATE pipeline_runs SET is_active = false"))
            connection.execute(text("UPDATE pipeline_runs SET is_active = true WHERE label = 'test-run'"))


def event_id(client, building_id):
    return client.get(f"{API}/events", params={"building_id": building_id}).json()["items"][0]["id"]


def explain(make_client, client, building_id, adapter=None, language="fr"):
    """Generate (or fail to generate) the explanation of the event of a building through the real endpoint."""
    eid = event_id(client, building_id)
    adapter = adapter or ScriptedAdapter(good_json(evidence_of(client, eid), cite=("[A]", "[A]")))
    api = make_client(llm=FakeLlm(adapter), rag=FakeRag(Retrieval(PASSAGES)))
    return eid, api.post(f"{API}/events/{eid}/explanation", params={"language": language}).json()


def assert_error_shape(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == ERROR_KEYS and body["code"] == code and isinstance(body["message"], str) and body["message"]
    text_ = response.text
    for forbidden in ("Traceback", "psycopg", "postgresql", "sqlalchemy", "/home/", "C:\\", ".py", "secret", "127.0.0.1"):
        assert forbidden not in text_, f"{forbidden!r} leaked in {text_}"


# ---- D. explanations: lists, detail, incident view --------------------------------------------------

@pytest.fixture
def explained(make_client, client):
    """Building 101: good explanation. Building 201: provider failure. Building 202: nothing generated."""
    ok_id, ok = explain(make_client, client, 101)
    failed_id, failed = explain(make_client, client, 201, ScriptedAdapter(LLMError("x", status_code=503)))
    assert ok["status"] == "ok" and failed["status"] == "provider_error"
    return {"ok_event": ok_id, "failed_event": failed_id, "ok": ok, "failed": failed,
            "missing_event": event_id(client, 202)}


def test_explanation_list_is_paginated_and_filterable(client, explained):
    body = client.get(f"{API}/explanations").json()
    assert body["total"] == 2 and {i["status"] for i in body["items"]} == {"ok", "provider_error"}
    ok = next(i for i in body["items"] if i["status"] == "ok")
    assert ok["event_id"] == explained["ok_event"] and ok["building_id"] == 101 and ok["priority"] == "haute"
    assert ok["n_sources"] == 2 and ok["n_cited"] == 1 and ok["n_issues"] == 0 and ok["summary"]
    assert ok["explanation_id"] == explained["ok"]["id"] and ok["model"] == "fake-model"
    failed = next(i for i in body["items"] if i["status"] == "provider_error")
    assert failed["summary"] is None and failed["n_sources"] == 0 and failed["building_id"] == 201

    def total(**params):
        return client.get(f"{API}/explanations", params=params).json()["total"]

    assert total(status="ok") == 1 and total(status="provider_error") == 1 and total(status=["ok", "provider_error"]) == 2
    assert total(priority="haute") == 1 and total(priority="moyenne") == 1 and total(priority="faible") == 0
    assert total(building_id=101) == 1 and total(event_id=explained["failed_event"]) == 1
    assert total(incident_id=ok["incident_id"]) == 1                                 # the events of that incident
    assert total(language="fr") == 2 and total(language="en") == 0
    assert total(status="ok", priority="moyenne") == 0 and total(status="ok", priority="haute", building_id=101) == 1
    page = client.get(f"{API}/explanations", params={"page_size": 1, "page": 2}).json()
    assert page["total"] == 2 and len(page["items"]) == 1 and page["page"] == 2
    assert client.get(f"{API}/explanations", params={"page": 9}).json()["items"] == []


def test_explanation_list_sorting(client, explained):
    by_priority = client.get(f"{API}/explanations", params={"sort_by": "priority", "order": "desc"}).json()["items"]
    assert [i["priority"] for i in by_priority] == ["haute", "moyenne"]
    ascending = client.get(f"{API}/explanations", params={"sort_by": "priority", "order": "asc"}).json()["items"]
    assert [i["priority"] for i in ascending] == ["moyenne", "haute"]
    newest = client.get(f"{API}/explanations", params={"sort_by": "created_at", "order": "desc"}).json()["items"]
    assert newest[0]["created_at"] >= newest[1]["created_at"]


def test_each_language_is_listed_separately(make_client, client, explained):
    explain(make_client, client, 101, language="en")
    assert client.get(f"{API}/explanations").json()["total"] == 3
    assert client.get(f"{API}/explanations", params={"language": "en"}).json()["total"] == 1


def test_explanation_detail_by_id_has_sources_and_citations(client, explained):
    body = client.get(f"{API}/explanations/{explained['ok']['id']}").json()
    assert body["status"] == "ok" and body["event_id"] == explained["ok_event"] and body["id"] == explained["ok"]["id"]
    assert [(s["label"], s["page"], s["cited"]) for s in body["sources"]] == [("A", 12, True), ("B", 7, False)]
    assert body["content"]["cannot_conclude"] and body["facts"]["priority"] == "haute"
    failed = client.get(f"{API}/explanations/{explained['failed']['id']}").json()
    assert failed["status"] == "provider_error" and failed["content"] is None and failed["sources"] == []
    assert "HTTP 503" in failed["error_message"]


def test_the_incident_view_lists_missing_explanations_instead_of_hiding_them(client, explained):
    incident = client.get(f"{API}/events/{explained['ok_event']}").json()["incident"]
    body = client.get(f"{API}/incidents/{incident['id']}/explanations").json()
    assert body["total_events"] == 3 and body["explained_events"] == 1 and body["language"] == "fr"
    statuses = {i["building_id"]: i["status"] for i in body["items"]}
    assert statuses == {101: "ok", 102: "not_generated", 103: "not_generated"}
    missing = next(i for i in body["items"] if i["status"] == "not_generated")
    assert missing["explanation_id"] is None and missing["summary"] is None and missing["n_sources"] == 0
    assert [i["priority_points"] for i in body["items"]] == sorted((i["priority_points"] for i in body["items"]), reverse=True)
    other = client.get(f"{API}/incidents/{incident['id']}/explanations", params={"language": "en"}).json()
    assert other["explained_events"] == 0 and {i["status"] for i in other["items"]} == {"not_generated"}


def test_explanation_reads_work_when_the_llm_and_the_rag_are_down(make_client, client, explained):
    offline = make_client()                    # both gateways disabled, as when Gemini and Chroma are unavailable
    assert offline.get(f"{API}/health").json()["components"]["llm"]["status"] == "not_configured"
    assert offline.get(f"{API}/explanations").json()["total"] == 2
    assert offline.get(f"{API}/explanations/{explained['ok']['id']}").json()["sources"]
    assert offline.get(f"{API}/events/{explained['ok_event']}/explanation").json()["status"] == "ok"
    assert offline.get(f"{API}/events/{explained['missing_event']}/explanation").json()["status"] == "not_generated"
    assert offline.get(f"{API}/events/{explained['missing_event']}").status_code == 200       # events stay readable
    assert offline.get(f"{API}/incidents").status_code == 200 and offline.get(f"{API}/buildings").status_code == 200


def test_explanation_endpoints_validate_their_input(client, explained):
    for params in ({"page": 0}, {"page_size": 0}, {"page_size": 201}, {"status": "not_generated"},
                   {"status": "unknown"}, {"priority": "critique"}, {"language": "de"}, {"sort_by": "password"},
                   {"order": "up"}, {"event_id": 0}, {"unknown_parameter": 1}):
        response = client.get(f"{API}/explanations", params=params)
        assert_error_shape(response, 422, "validation_error")
        assert response.json()["details"], params
    assert_error_shape(client.get(f"{API}/explanations/999999"), 404, "not_found")
    assert_error_shape(client.get(f"{API}/explanations/abc"), 422, "validation_error")
    assert_error_shape(client.get(f"{API}/incidents/999999/explanations"), 404, "not_found")
    assert_error_shape(client.get(f"{API}/incidents/1/explanations", params={"language": "de"}), 422, "validation_error")


# ---- filters combine with AND ------------------------------------------------------------------------

def test_event_filters_combine(client):
    def ids(**params):
        return {e["building_id"] for e in client.get(f"{API}/events", params=params).json()["items"]}

    assert ids(site_id=1, priority="haute") == {101, 102, 103}
    assert ids(site_id=2, priority="haute") == set()
    assert ids(site_id=2, cat_forme="pic") == {201} and ids(site_id=1, cat_forme="pic") == set()
    assert ids(priority=["haute", "moyenne"], start_from="2016-02-09T00:00:00") == {201}
    assert ids(cat_portee="majorité du site", start_to="2016-02-06T00:00:00", min_score=0.9) == {101, 102, 103}
    assert ids(primary_use="Education") == {101, 102} and ids(primary_use="Education", site_id=2) == set()
    assert ids(flat_reading=True) == set()


def test_incident_and_building_filters_combine(client):
    incidents = client.get(f"{API}/incidents", params={"site_id": 1, "min_buildings": 3, "priority": "haute"}).json()
    assert incidents["total"] == 1 and incidents["items"][0]["n_buildings"] == 3
    assert client.get(f"{API}/incidents", params={"site_id": 2, "min_buildings": 2}).json()["total"] == 0
    assert client.get(f"{API}/incidents", params={"start_from": "2016-02-09T00:00:00", "site_id": 1}).json()["total"] == 0
    buildings = client.get(f"{API}/buildings", params={"site_id": 2, "has_events": False}).json()
    assert [b["building_id"] for b in buildings["items"]] == [203]
    assert client.get(f"{API}/buildings", params={"primary_use": "Office", "has_events": True}).json()["total"] == 2


# ---- E. dashboard indicators -------------------------------------------------------------------------

def test_by_use_gives_the_mean_reading_with_its_denominator(client, phase3):
    body = client.get(f"{API}/overview/by-use").json()
    series = phase3["series"].merge(
        pd.DataFrame({"building_id": [101, 102, 103, 201, 202, 203],
                      "use": ["Education", "Education", "Office", "Office", "Lodging", "Education"]}), on="building_id")
    for use, group in series.groupby("use"):
        row = next(i for i in body["items"] if i["primary_use"] == use)
        assert row["measured_hours"] == len(group)                                  # the denominator
        assert row["mean_hourly_reading"] == pytest.approx(group["meter_reading"].sum() / len(group), abs=1e-3)
    assert "never 0" in body["definition"] and "original unit" in body["definition"]
    assert client.get(f"{API}/overview/by-use", params={"site_id": 2}).json()["total_buildings"] == 3


def test_missing_readings_are_not_zeros_in_the_timeline_definition(client):
    definition = client.get(f"{API}/overview/timeline").json()["definition"]
    assert "never a zero" in definition and "null (not 0)" in definition


# ---- records of different pipeline runs never mix ----------------------------------------------------

@pytest.fixture(scope="module")
def other_run(engine, loaded, tmp_path_factory):
    """A second export (no shutdown at site 1, no series), imported but not active."""
    from backend.app.ingestion.importer import import_run
    paths = build_phase3(tmp_path_factory.mktemp("other"), inject_shutdown=False)["paths"]
    import_run(engine, label="other-run", events_path=paths["events.parquet"], incidents_path=paths["incidents.parquet"],
               evidence_path=paths["evidence.jsonl"], activate=False)
    yield
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM pipeline_runs WHERE label = 'other-run'"))


def test_an_inactive_run_is_invisible(client, other_run):
    assert client.get(f"{API}/overview").json()["counts"]["events"] == 5
    assert client.get(f"{API}/events").json()["total"] == 5
    assert client.get(f"{API}/overview").json()["run"]["label"] == "test-run"


def test_activating_another_run_shows_only_its_records(engine, make_client, client, other_run):
    explained_event, _ = explain(make_client, client, 101)
    old_event, old_incident = event_id(client, 101), client.get(f"{API}/incidents").json()["items"][0]["id"]
    old_explanation = client.get(f"{API}/explanations").json()["items"][0]["explanation_id"]
    with active_run(engine, "other-run"):
        overview = client.get(f"{API}/overview").json()
        assert overview["run"]["label"] == "other-run" and overview["counts"]["events"] == 2
        assert overview["counts"]["incidents"] == 2 and overview["metrics"]["explained_event_share"]["numerator"] == 0
        events = client.get(f"{API}/events").json()
        assert events["total"] == 2 and {e["building_id"] for e in events["items"]} == {201, 202}
        for path in (f"/events/{old_event}", f"/incidents/{old_incident}", f"/explanations/{old_explanation}",
                     f"/events/{old_event}/window", f"/events/{old_event}/explanation",
                     f"/incidents/{old_incident}/explanations"):
            assert_error_shape(client.get(API + path), 404, "not_found")
        assert client.get(f"{API}/explanations").json()["total"] == 0
        assert client.get(f"{API}/buildings/101/events").json()["total"] == 0
        # the series of the other run are not mixed in: this export has none
        readings = client.get(f"{API}/buildings/201/readings").json()
        assert readings["points"] == [] and readings["coverage"]["expected_hours"] == 0
        use = client.get(f"{API}/overview/by-use").json()["items"]
        assert all(i["measured_hours"] == 0 and i["mean_hourly_reading"] is None for i in use)
        timeline = client.get(f"{API}/overview/timeline").json()
        assert timeline["total_events"] == 2 and all(b["measured_hours"] == 0 for b in timeline["buckets"])
        assert all(b["events_per_1000_measured_hours"] is None for b in timeline["buckets"])
    assert client.get(f"{API}/events").json()["total"] == 5             # the first run is back
    assert client.get(f"{API}/events/{old_event}").status_code == 200


def test_a_run_without_series_does_not_invent_readings(engine, client, other_run):
    with active_run(engine, "other-run"):
        building = client.get(f"{API}/buildings/201").json()
        assert (building["readings_count"], building["expected_hours"], building["coverage_ratio"]) == (0, 0, None)
        assert client.get(f"{API}/overview").json()["metrics"]["data_coverage"]["value"] is None


# ---- missing readings and bucket boundaries ----------------------------------------------------------

@pytest.fixture(scope="module")
def gap_run(engine, loaded, phase3, tmp_path_factory):
    """The same export, but NO building has a reading on 2016-02-17 (a whole missing day)."""
    from backend.app.ingestion.importer import import_run
    paths = phase3["paths"]
    series = pd.read_parquet(paths["building_timeseries.parquet"])
    gapped = tmp_path_factory.mktemp("gap") / "building_timeseries.parquet"
    series[series["timestamp"].dt.date != datetime(2016, 2, 17).date()].to_parquet(gapped)
    import_run(engine, label="gap-run", events_path=paths["events.parquet"], incidents_path=paths["incidents.parquet"],
               evidence_path=paths["evidence.jsonl"], readings_path=gapped, activate=False)
    yield
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM pipeline_runs WHERE label = 'gap-run'"))


def test_a_whole_missing_day_has_no_rate_and_is_not_counted_as_zero_consumption(engine, client, gap_run):
    with active_run(engine, "gap-run"):
        days = {b["bucket_start"][:10]: b for b in client.get(f"{API}/overview/timeline", params={"bucket": "day"}).json()["buckets"]}
        missing, normal = days["2016-02-17"], days["2016-02-16"]
        assert missing["measured_hours"] == 0 and missing["events_per_1000_measured_hours"] is None
        assert missing["events_total"] == 0 and normal["measured_hours"] == 6 * 24
        assert normal["events_per_1000_measured_hours"] == 0.0 and missing["partial"] is False
        week = client.get(f"{API}/overview/timeline", params={"bucket": "week"}).json()["buckets"][2]
        assert week["measured_hours"] == 6 * 24 * 6 - 6 * 24                       # 6 days of 144 building-hours, minus the day
        readings = client.get(f"{API}/buildings/101/readings").json()
        assert [(g["start"], g["end"], g["hours"]) for g in readings["gaps"]] == [("2016-02-17T00:00:00", "2016-02-17T23:00:00", 24)]
        assert readings["coverage"]["expected_hours"] == 480 and readings["coverage"]["measured_hours"] == 456
        assert all(p["meter_reading"] is not None for p in readings["points"])     # no zero filled in
        daily = {p["ts"][:10]: p for p in client.get(f"{API}/buildings/101/readings", params={"resolution": "daily"}).json()["points"]}
        assert "2016-02-17" not in daily                                            # a missing day is absent, not 0


def test_timeline_bucket_boundaries(client):
    from backend.app.services.overview import _floor, _next
    assert _floor(datetime(2016, 3, 2, 13, 45), "week") == datetime(2016, 2, 29)           # Monday, across a month end
    assert _floor(datetime(2016, 2, 29, 0, 0), "week") == datetime(2016, 2, 29)
    assert _floor(datetime(2016, 3, 6, 23, 0), "week") == datetime(2016, 2, 29)            # Sunday 23:00 is still that week
    assert _floor(datetime(2016, 3, 7, 0, 0), "week") == datetime(2016, 3, 7)
    assert _next(datetime(2016, 12, 1), "month") == datetime(2017, 1, 1)                   # year rollover
    assert _next(datetime(2016, 2, 1), "month") == datetime(2016, 3, 1)
    assert (_next(datetime(2016, 2, 29), "week") - datetime(2016, 2, 29)).days == 7
    month = client.get(f"{API}/overview/timeline", params={"bucket": "month"}).json()["buckets"]
    assert len(month) == 1 and month[0]["bucket_start"] == "2016-02-01T00:00:00" and month[0]["bucket_end"] == "2016-03-01T00:00:00"
    assert month[0]["hours_in_bucket"] == 29 * 24 and month[0]["partial"] is True          # leap year; data ends on Feb 20
    week = client.get(f"{API}/overview/timeline").json()["buckets"]
    assert [b["bucket_start"][:10] for b in week] == ["2016-02-01", "2016-02-08", "2016-02-15"]
    assert [b["partial"] for b in week] == [False, False, True] and week[2]["hours_in_window"] == 6 * 24


# ---- no data, broken database, unexpected errors ----------------------------------------------------

ENDPOINTS = ["/overview", "/overview/timeline", "/overview/by-use", "/rules", "/events", "/events/1", "/events/1/window",
             "/events/1/explanation", "/incidents", "/incidents/1", "/incidents/1/explanations", "/buildings",
             "/buildings/101", "/buildings/101/readings", "/buildings/101/events", "/explanations", "/explanations/1"]


def test_every_data_endpoint_answers_503_when_no_run_is_active(engine, make_client, loaded):
    client = make_client()
    with engine.begin() as connection:
        connection.execute(text("UPDATE pipeline_runs SET is_active = false"))
    try:
        for path in ENDPOINTS:
            assert_error_shape(client.get(API + path), 503, "no_active_run")
        assert_error_shape(client.post(f"{API}/events/1/explanation"), 503, "no_active_run")
        assert client.get(f"{API}/health").status_code == 200
    finally:
        with engine.begin() as connection:
            connection.execute(text("UPDATE pipeline_runs SET is_active = true WHERE label = 'test-run'"))


def _blank_database(database_url, migrate):
    name = f"blank_test_{uuid.uuid4().hex[:10]}"
    admin = create_engine(database_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    url = make_url(database_url).set(database=name).render_as_string(hide_password=False)
    if migrate:
        from backend.app.db.migrate import upgrade
        upgrade(url)
    return admin, name, url


def _client_on(url, **kwargs):
    engine = create_engine(url, connect_args=kwargs.get("connect_args", {}))
    offline = Settings(_env_file=None, llm_enabled=False, rag_enabled=False)
    app = create_app(llm=LlmGateway(offline), rag=RagGateway(offline))

    def override():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_db] = override
    return TestClient(app, raise_server_exceptions=False), engine


def test_a_migrated_but_empty_database_is_a_clean_503(database_url):
    admin, name, url = _blank_database(database_url, migrate=True)
    client, engine = _client_on(url)
    try:
        for path in ENDPOINTS:
            assert_error_shape(client.get(API + path), 503, "no_active_run")
        health = client.get(f"{API}/health").json()
        assert health["status"] == "ok" and health["components"]["database"]["status"] == "ok"
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))


def test_a_database_without_the_schema_is_a_500_that_leaks_nothing_and_health_says_what_to_do(database_url):
    admin, name, url = _blank_database(database_url, migrate=False)
    client, engine = _client_on(url)
    try:
        assert_error_shape(client.get(f"{API}/overview"), 500, "internal_error")
        health = client.get(f"{API}/health").json()
        assert health["status"] == "degraded" and "alembic upgrade head" in health["components"]["database"]["detail"]
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))


def test_an_unreachable_database_is_a_503_without_connection_details():
    client, engine = _client_on("postgresql+psycopg://nobody:secret@127.0.0.1:1/nodb", connect_args={"connect_timeout": 1})
    try:
        for path in ("/overview", "/events", "/buildings/101/readings", "/explanations"):
            assert_error_shape(client.get(API + path), 503, "database_unavailable")
        health = client.get(f"{API}/health")
        assert health.status_code == 200 and health.json()["status"] == "degraded"
        assert health.json()["components"]["database"]["status"] == "error"
        for forbidden in ("secret", "127.0.0.1", "nobody", "nodb"):
            assert forbidden not in health.text
    finally:
        engine.dispose()


def test_an_unexpected_error_is_a_500_without_a_traceback(client, monkeypatch):
    import backend.app.services.queries as queries
    monkeypatch.setattr(queries, "list_events", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom /secret/path.py")))
    response = TestClient(client.app, raise_server_exceptions=False).get(f"{API}/events")
    assert_error_shape(response, 500, "internal_error")
    assert "boom" not in response.text


# ---- one error shape, OpenAPI ------------------------------------------------------------------------

def test_every_error_has_the_same_shape(client):
    cases = [(client.get(f"{API}/nope"), 404, "not_found"),
             (client.post(f"{API}/events"), 405, "method_not_allowed"),
             (client.get(f"{API}/events/abc"), 422, "validation_error"),
             (client.get(f"{API}/events", params={"start_from": "2016-02-10T00:00:00Z"}), 422, "validation_error"),
             (client.get(f"{API}/events", params={"start_from": "2016-03-01T00:00:00", "start_to": "2016-02-01T00:00:00"}), 422, "validation_error"),
             (client.get(f"{API}/events/999999"), 404, "not_found"),
             (client.get(f"{API}/buildings/999999/readings"), 404, "not_found"),
             (client.get(f"{API}/overview/timeline", params={"bucket": "year"}), 422, "validation_error"),
             (client.get(f"{API}/overview/timeline", params={"building_id": 999999}), 404, "not_found")]
    for response, status, code in cases:
        assert_error_shape(response, status, code)
    for response, status, _ in cases[2:5]:
        assert response.json()["details"][0]["message"]


def test_docs_and_openapi_are_served_and_describe_every_route(client):
    docs = client.get("/docs")
    assert docs.status_code == 200 and "text/html" in docs.headers["content-type"]
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    expected = {"/overview", "/overview/timeline", "/overview/by-use", "/rules", "/health", "/events", "/events/{event_id}",
                "/events/{event_id}/window", "/events/{event_id}/explanation", "/incidents", "/incidents/{incident_id}",
                "/incidents/{incident_id}/explanations", "/buildings", "/buildings/{building_id}",
                "/buildings/{building_id}/readings", "/buildings/{building_id}/events", "/explanations",
                "/explanations/{explanation_id}"}
    assert {path.removeprefix(API) for path in spec["paths"]} == expected
    assert "ErrorResponse" in spec["components"]["schemas"]
    operation_ids = [op["operationId"] for ops in spec["paths"].values() for op in ops.values()]
    assert len(operation_ids) == len(set(operation_ids))
    errors = spec["paths"][f"{API}/events"]["get"]["responses"]
    assert {"404", "422", "503"} <= set(errors)
    assert errors["422"]["content"]["application/json"]["schema"]["$ref"].endswith("/ErrorResponse")
    assert "Explanation" in str(spec["paths"][f"{API}/explanations/{{explanation_id}}"])


def test_long_responses_are_compressed_and_short_ones_are_not(client):
    long = client.get(f"{API}/buildings/101/readings", headers={"Accept-Encoding": "gzip"})
    assert long.status_code == 200 and long.headers.get("content-encoding") == "gzip"
    assert len(long.json()["points"]) == 480                                  # httpx decodes it transparently
    short = client.get(f"{API}/health", headers={"Accept-Encoding": "gzip"})
    assert "content-encoding" not in short.headers
    plain = client.get(f"{API}/buildings/101/readings", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers and plain.json() == long.json()
