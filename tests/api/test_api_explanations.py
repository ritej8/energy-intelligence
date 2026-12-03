import json

import pytest
from sqlalchemy import text

from backend.app.integrations.llm_gateway import LlmNotConfigured
from backend.app.integrations.rag_gateway import Passage, RagUnavailable, Retrieval
from backend.llm.LLMadapter import LLMAdapter, LLMError, LLMResponse

API = "/api/v1"

PASSAGES = [
    Passage("A", "chunk-a", "doc01", "Metering best practices", "https://example.org/a.pdf", 12, 0.81,
            "Loss of communication with several meters can interrupt data collection."),
    Passage("B", "chunk-b", "doc02", "Meter troubleshooting", None, 7, 0.64,
            "Compare neighbouring meters to tell a measurement problem from a real change."),
]


class ScriptedAdapter(LLMAdapter):
    """Returns the given steps in order (the last one repeats). An exception step is raised."""

    def __init__(self, *steps):
        self.steps = list(steps)
        self.calls = []

    def generate(self, system, user):
        self.calls.append((system, user))
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        if isinstance(step, Exception):
            raise step
        return LLMResponse(text=step, model="fake-model", input_tokens=10, output_tokens=20, total_tokens=30,
                           latency_seconds=0.1)


class FakeLlm:
    def __init__(self, adapter=None, error=None):
        self.adapter, self.error = adapter, error

    def get_adapter(self):
        if self.error:
            raise LlmNotConfigured(self.error)
        return self.adapter

    def status(self):
        return ("not_configured", self.error) if self.error else ("ok", None)


class FakeRag:
    def __init__(self, retrieval=None, error=None, chunks=2071):
        self.retrieval, self.error, self.chunks, self.queries = retrieval, error, chunks, []

    def retrieve(self, query):
        self.queries.append(query)
        if self.error:
            raise RagUnavailable(self.error)
        return self.retrieval

    def status(self):
        return ("error", self.error) if self.error else ("ok", f"{self.chunks} chunks")


def good_json(evidence, cite=("[A]", "[B]"), extra_sentence=""):
    building = evidence["building"]["building_id"]
    duration = evidence["period"]["duration_hours"]
    peak = evidence["observation"]["reading_at_peak_hour"]
    return json.dumps({
        "summary": f"Le bâtiment {building} présente un écart qui a duré {duration} heures. {extra_sentence}".strip(),
        "observations": [f"Le relevé à l'heure du pic est de {peak}.", f"La durée de l'événement est de {duration} heures."],
        "cannot_conclude": "La cause ne peut pas être déterminée à partir des données disponibles.",
        "checks": [
            {"action": f"Vérifier le compteur du bâtiment {building}. {cite[0]}",
             "reason": "Une perte de communication pourrait expliquer un relevé anormal."},
            {"action": "Comparer avec les autres bâtiments du site.",
             "reason": f"Un écart commun serait compatible avec une cause partagée. {cite[1]}"}],
        "reliability_note": None}, ensure_ascii=False)


@pytest.fixture(autouse=True)
def clean_explanations(engine, loaded):
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM explanations"))


@pytest.fixture
def event(client):
    return client.get(f"{API}/events", params={"building_id": 101}).json()["items"][0]


def evidence_of(client, event_id):
    return client.get(f"{API}/events/{event_id}").json()["evidence"]


def post(client, event_id, **params):
    return client.post(f"{API}/events/{event_id}/explanation", params=params)


def test_before_generation_the_status_is_not_generated_and_the_llm_is_not_called(make_client, event):
    adapter = ScriptedAdapter("{}")
    client = make_client(llm=FakeLlm(adapter), rag=FakeRag(Retrieval(PASSAGES)))
    body = client.get(f"{API}/events/{event['id']}/explanation").json()
    assert body["status"] == "not_generated" and body["content"] is None and body["sources"] == []
    assert body["facts"]["priority"] == "haute" and adapter.calls == []


def test_generation_stores_the_explanation_with_its_sources_and_citations(make_client, client, event):
    evidence = evidence_of(client, event["id"])
    adapter = ScriptedAdapter(good_json(evidence, cite=("[A]", "[A]")))
    rag = FakeRag(Retrieval(PASSAGES))
    api = make_client(llm=FakeLlm(adapter), rag=rag)
    body = post(api, event["id"]).json()
    assert body["status"] == "ok" and body["issues"] == []
    assert body["prompt_version"] == "explain_v2_rag" and body["model"] == "fake-model"
    assert body["content"]["cannot_conclude"] and len(body["content"]["checks"]) == 2
    assert body["total_tokens"] == 30
    assert [(s["label"], s["page"], s["cited"]) for s in body["sources"]] == [("A", 12, True), ("B", 7, False)]
    assert body["sources"][0]["title"] == "Metering best practices"
    assert body["retrieval_query"] and rag.queries == [body["retrieval_query"]]
    system, user = adapter.calls[0]
    assert "[A] Metering best practices — p. 12" in user and "explain_v2_rag" in system
    assert api.get(f"{API}/events/{event['id']}/explanation").json() == body       # GET returns what was stored


def test_an_existing_explanation_is_reused_unless_forced(engine, make_client, client, event):
    adapter = ScriptedAdapter(good_json(evidence_of(client, event["id"])))
    api = make_client(llm=FakeLlm(adapter), rag=FakeRag(Retrieval(PASSAGES)))
    post(api, event["id"])
    post(api, event["id"])
    assert len(adapter.calls) == 1
    post(api, event["id"], force=True)
    assert len(adapter.calls) == 2
    with engine.connect() as connection:
        count = connection.execute(text("SELECT count(*) FROM explanations")).scalar()
    assert count == 1                                                       # replaced, not duplicated


def test_priority_and_score_always_come_from_phase_3(make_client, client, event):
    api = make_client(llm=FakeLlm(ScriptedAdapter(good_json(evidence_of(client, event["id"])))),
                      rag=FakeRag(Retrieval(PASSAGES)))
    facts = post(api, event["id"]).json()["facts"]
    detail = client.get(f"{API}/events/{event['id']}").json()
    assert facts == {"priority": detail["priority"], "priority_points": detail["priority_points"],
                     "max_score": detail["max_score"]}


def test_provider_failure_is_a_status_and_can_be_retried(make_client, client, event):
    adapter = ScriptedAdapter(LLMError("Gemini API request failed.", status_code=503),
                              good_json(evidence_of(client, event["id"])))
    api = make_client(llm=FakeLlm(adapter), rag=FakeRag(Retrieval(PASSAGES)))
    failed = post(api, event["id"])
    assert failed.status_code == 200
    body = failed.json()
    assert body["status"] == "provider_error" and body["content"] is None and "HTTP 503" in body["error_message"]
    assert api.get(f"{API}/events/{event['id']}/explanation").json()["status"] == "provider_error"
    assert post(api, event["id"]).json()["status"] == "ok"                  # a failure is retried without `force`


def test_a_failed_regeneration_keeps_the_explanation_that_worked(make_client, client, event):
    adapter = ScriptedAdapter(good_json(evidence_of(client, event["id"])),
                              LLMError("Gemini API request failed.", status_code=503))
    api = make_client(llm=FakeLlm(adapter), rag=FakeRag(Retrieval(PASSAGES)))
    assert post(api, event["id"]).json()["status"] == "ok"
    assert post(api, event["id"], force=True).json()["status"] == "provider_error"
    kept = api.get(f"{API}/events/{event['id']}/explanation").json()
    assert kept["status"] == "ok" and kept["content"] is not None


def test_invalid_json_is_a_validation_error(make_client, event):
    api = make_client(llm=FakeLlm(ScriptedAdapter("this is not json")), rag=FakeRag(Retrieval(PASSAGES)))
    body = post(api, event["id"]).json()
    assert body["status"] == "validation_error" and "not valid JSON" in body["error_message"]


def test_a_number_missing_from_the_evidence_is_reported_not_hidden(make_client, client, event):
    text_with_invented_number = good_json(evidence_of(client, event["id"]), extra_sentence="Pic de 777 kW.")
    api = make_client(llm=FakeLlm(ScriptedAdapter(text_with_invented_number)), rag=FakeRag(Retrieval(PASSAGES)))
    body = post(api, event["id"]).json()
    assert body["status"] == "ok_with_issues" and body["content"] is not None
    assert [i["code"] for i in body["issues"]] == ["number_not_in_evidence"]


def test_citing_a_passage_that_was_not_provided_is_reported(make_client, client, event):
    api = make_client(llm=FakeLlm(ScriptedAdapter(good_json(evidence_of(client, event["id"]), cite=("[A]", "[Z]")))),
                      rag=FakeRag(Retrieval(PASSAGES)))
    body = post(api, event["id"]).json()
    assert body["status"] == "ok_with_issues"
    assert [i["code"] for i in body["issues"]] == ["unknown_source_reference"]
    assert [s["cited"] for s in body["sources"]] == [True, False]


@pytest.mark.parametrize("rag", [
    FakeRag(error="vector store folder not found"),
    FakeRag(Retrieval([], "No passage reached the relevance threshold (min_score = 0.3).")),
])
def test_without_reference_passages_the_explanation_is_still_produced(make_client, client, event, rag):
    adapter = ScriptedAdapter(good_json(evidence_of(client, event["id"]), cite=("", "")))
    body = post(make_client(llm=FakeLlm(adapter), rag=rag), event["id"]).json()
    assert body["status"] == "ok" and body["sources"] == [] and body["retrieval_note"]
    assert body["prompt_version"] == "explain_v1"
    assert "PASSAGES" not in adapter.calls[0][1] and "[A]" not in adapter.calls[0][1]


def test_without_an_llm_generation_is_a_503_but_everything_else_works(make_client, event):
    api = make_client(llm=FakeLlm(error="GEMINI_API_KEY is not set."), rag=FakeRag(Retrieval(PASSAGES)))
    response = post(api, event["id"])
    assert response.status_code == 503 and response.json()["code"] == "llm_not_configured"
    assert "GEMINI" not in response.json()["message"] and ".json" not in response.json()["message"]   # reason: logs only
    assert api.get(f"{API}/events/{event['id']}").status_code == 200
    assert api.get(f"{API}/events/{event['id']}/explanation").json()["status"] == "not_generated"
    health = api.get(f"{API}/health").json()
    assert health["components"]["llm"]["status"] == "not_configured" and health["status"] == "ok"


def test_health_reports_the_state_of_each_optional_component(make_client):
    api = make_client(llm=FakeLlm(ScriptedAdapter("{}")), rag=FakeRag(error="cannot open the vector store (X)"))
    health = api.get(f"{API}/health").json()
    assert health["components"]["llm"]["status"] == "ok"
    assert health["components"]["rag"] == {"status": "error", "detail": "cannot open the vector store (X)"}
    assert health["status"] == "degraded"
    ok = make_client(llm=FakeLlm(ScriptedAdapter("{}")), rag=FakeRag(Retrieval(PASSAGES))).get(f"{API}/health").json()
    assert ok["components"]["rag"]["detail"] == "2071 chunks" and ok["status"] == "ok"


def test_each_language_has_its_own_explanation(make_client, client, event):
    api = make_client(llm=FakeLlm(ScriptedAdapter(good_json(evidence_of(client, event["id"])))),
                      rag=FakeRag(Retrieval(PASSAGES)))
    assert post(api, event["id"], language="en").json()["status"] == "ok"
    assert api.get(f"{API}/events/{event['id']}/explanation", params={"language": "fr"}).json()["status"] == "not_generated"
    assert api.get(f"{API}/events/{event['id']}/explanation", params={"language": "en"}).json()["status"] == "ok"
    assert post(api, event["id"], language="de").status_code == 422


def test_unknown_event_is_a_404(make_client):
    api = make_client(llm=FakeLlm(ScriptedAdapter("{}")), rag=FakeRag(Retrieval(PASSAGES)))
    assert api.get(f"{API}/events/999999/explanation").status_code == 404
    assert post(api, 999999).status_code == 404


def test_pregenerate_explains_the_most_severe_events_once(engine, client):
    from backend.app.services.pregenerate import pregenerate
    evidence = evidence_of(client, client.get(f"{API}/events").json()["items"][0]["id"])
    # the same answer is returned for every event: only its numbers matter for the status, not for this test
    adapter = ScriptedAdapter("not json")
    llm, rag = FakeLlm(adapter), FakeRag(Retrieval(PASSAGES))
    pauses = []
    counts = pregenerate(engine, llm, rag, top=2, failure_pause=7, sleep=pauses.append, log=lambda *_: None)
    assert counts == {"validation_error": 2} and pauses == [7, 7] and len(adapter.calls) == 2
    # a failure is retried on the next run; a success would be skipped
    adapter.steps = [good_json(evidence)]
    again = pregenerate(engine, llm, rag, top=1, sleep=pauses.append, log=lambda *_: None)
    assert sum(again.values()) == 1
