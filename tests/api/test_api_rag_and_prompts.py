"""Tests that need no database, no Chroma and no network."""

import json
from types import SimpleNamespace

import pytest

from backend.app.core.config import Settings
from backend.app.integrations.llm_gateway import LlmGateway, LlmNotConfigured
from backend.app.integrations.rag_gateway import RagGateway, RagUnavailable
from backend.app.integrations.rag_query import SCENARIOS, build_retrieval_query
from backend.llm.explanation_schema import Explanation
from backend.llm.prompts import PROMPT_VERSION
from backend.llm.prompts_rag import PROMPT_VERSION_RAG, ReferencePassage, build_rag_prompt
from backend.llm.rag_explainer import RagExplanationService, read_citations


def evidence(**category):
    return {"event_id": 1, "category": category}


# ---- retrieval query ------------------------------------------------------------------------------

@pytest.mark.parametrize("category, scenario", [
    (dict(constant_reading=True, shape="arrêt complet", scope="majorité du site"), "flat_reading"),
    (dict(constant_reading=False, shape="arrêt complet", scope="majorité du site"), "site_wide_drop"),
    (dict(constant_reading=False, shape="chute profonde", scope="plusieurs bâtiments"), "site_wide_drop"),
    (dict(constant_reading=False, shape="pic", scope="propre au bâtiment", moment="nuit"), "after_hours_consumption"),
    (dict(constant_reading=False, shape="pic", scope="propre au bâtiment", moment="journée de semaine"),
     "generic_deviation"),
    (dict(constant_reading=False, shape="baisse partielle", scope="propre au bâtiment"), "single_building_drop"),
    (dict(constant_reading=False, shape="arrêt complet", scope="propre au bâtiment"), "single_building_drop"),
    (dict(constant_reading=False, shape="écart modéré", scope="propre au bâtiment"), "generic_deviation"),
    (dict(shape="indéterminée"), "generic_deviation"),
])
def test_the_query_follows_what_the_data_shows(category, scenario):
    query = build_retrieval_query(evidence(**category))
    assert query.scenario == scenario and query.text == SCENARIOS[scenario]


def test_the_site_wide_query_is_the_one_of_the_retrieval_script():
    assert SCENARIOS["site_wide_drop"].startswith("Advanced metering infrastructure (AMI) communication outage")


# ---- prompt ---------------------------------------------------------------------------------------

PASSAGES = [ReferencePassage("A", "Doc one", 12, "First passage text."),
            ReferencePassage("B", "Doc two", 7, "Second passage text.")]


@pytest.mark.parametrize("language", ["fr", "en"])
def test_the_prompt_lists_passages_with_letters_and_pages(language):
    system, user = build_rag_prompt({"event_id": 1}, PASSAGES, language)
    assert PROMPT_VERSION_RAG in system and PROMPT_VERSION not in system
    assert "[A] Doc one — p. 12\nFirst passage text." in user and "[B] Doc two — p. 7" in user
    assert user.startswith("{")              # the evidence record comes first, unchanged
    assert json.loads(user[: user.index("\n\n")])["event_id"] == 1


def test_citations_use_letters_never_digits():
    """The validator flags every number that is not in the evidence: a digit in a citation would be flagged."""
    system, user = build_rag_prompt({"event_id": 1}, PASSAGES, "fr")
    assert "[A]" in system and "[S1]" not in system and "[1]" not in system


def test_a_prompt_without_passages_is_refused():
    with pytest.raises(ValueError):
        build_rag_prompt({}, [], "fr")


def make_explanation(*texts):
    return Explanation(summary=texts[0], observations=[texts[1], texts[2]], cannot_conclude="Cause inconnue.",
                       checks=[{"action": texts[3], "reason": "Parce que."}, {"action": "Autre.", "reason": texts[4]}])


def test_citations_are_read_in_order_and_unknown_letters_are_reported():
    explanation = make_explanation("Résumé [B].", "Fait [A][B].", "Fait.", "Vérifier [C].", "Raison [A].")
    cited, issues = read_citations(explanation, PASSAGES)
    assert cited == ["B", "A"]
    assert [i.code for i in issues] == ["unknown_source_reference"] and "[C]" in issues[0].detail


def test_no_citation_is_not_an_issue():
    cited, issues = read_citations(make_explanation("a", "b", "c", "d", "e"), PASSAGES)
    assert cited == [] and issues == []


def test_without_passages_the_original_prompt_is_used():
    seen = []

    class Adapter:
        def generate(self, system, user):
            seen.append(system)
            raise RuntimeError("stop here")

    with pytest.raises(RuntimeError):
        RagExplanationService(Adapter()).explain({"event_id": 1}, [], "fr")
    assert PROMPT_VERSION in seen[0] and PROMPT_VERSION_RAG not in seen[0]


# ---- RAG gateway ----------------------------------------------------------------------------------

def hit(i, score, text="x" * 100):
    return SimpleNamespace(chunk_id=f"c{i}", doc_id=f"doc{i}", title=f"Title {i}", url="", page=i, text=text, score=score)


class FakeStore:
    def __init__(self, hits):
        self.hits, self.requested = hits, []

    def search(self, query, k):
        self.requested.append((query, k))
        return self.hits

    def count(self):
        return 2071


def gateway(tmp_path, hits, **config):
    path = tmp_path / "rag.json"
    path.write_text(json.dumps({"store_path": "data/chroma", "collection": "energyguard", "k": 4,
                                "min_score": 0.3, "max_context_chars": 6000, **config}), encoding="utf-8")
    settings = Settings(_env_file=None, rag_config_path=path)
    store = FakeStore(hits)
    return RagGateway(settings, store_factory=lambda cfg: store), store


def test_passages_below_the_threshold_are_dropped_and_the_rest_labelled(tmp_path):
    rag, store = gateway(tmp_path, [hit(1, 0.9), hit(2, 0.5), hit(3, 0.2)])
    retrieval = rag.retrieve("query")
    assert [(p.label, p.chunk_id, p.page) for p in retrieval.passages] == [("A", "c1", 1), ("B", "c2", 2)]
    assert retrieval.passages[0].url is None and retrieval.note is None
    assert store.requested == [("query", 4)]


def test_the_context_budget_truncates_then_stops(tmp_path):
    rag, _ = gateway(tmp_path, [hit(1, 0.9, "a" * 100), hit(2, 0.8, "b" * 100), hit(3, 0.7, "c" * 100)],
                     max_context_chars=150)
    passages = rag.retrieve("q").passages
    assert [len(p.text) for p in passages] == [100, 50]


def test_nothing_above_the_threshold_explains_why(tmp_path):
    rag, _ = gateway(tmp_path, [hit(1, 0.1)])
    retrieval = rag.retrieve("q")
    assert retrieval.passages == [] and "min_score = 0.3" in retrieval.note


def test_status_reports_the_chunk_count(tmp_path):
    rag, _ = gateway(tmp_path, [])
    assert rag.status() == ("ok", "2071 chunks")


def test_a_missing_vector_store_is_not_configured_not_an_error(tmp_path):
    path = tmp_path / "rag.json"
    path.write_text(json.dumps({"store_path": "folder/that/does/not/exist", "collection": "c"}), encoding="utf-8")
    rag = RagGateway(Settings(_env_file=None, rag_config_path=path))
    status, detail = rag.status()
    assert (status, detail) == ("not_configured", "store_missing")          # a stable code, no path, no script name
    with pytest.raises(RagUnavailable):
        rag.retrieve("q")


def test_a_search_failure_becomes_rag_unavailable(tmp_path):
    rag, store = gateway(tmp_path, [])
    store.search = lambda query, k: (_ for _ in ()).throw(RuntimeError("boom"))
    with pytest.raises(RagUnavailable, match="search failed"):
        rag.retrieve("q")


def test_a_disabled_rag_is_not_configured():
    assert RagGateway(Settings(_env_file=None, rag_enabled=False)).status() == ("not_configured", "disabled")


# ---- LLM gateway ----------------------------------------------------------------------------------

def test_no_key_means_not_configured(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    path = tmp_path / "llm.json"
    path.write_text(json.dumps({"provider": "google", "model": "m", "timeout": 5, "max_retries": 1}), encoding="utf-8")
    gateway_ = LlmGateway(Settings(_env_file=None, llm_config_path=path))
    status, detail = gateway_.status()
    assert (status, detail) == ("not_configured", "api_key_missing")
    with pytest.raises(LlmNotConfigured):
        gateway_.get_adapter()


def test_the_status_never_contains_the_key(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    path = tmp_path / "llm.json"
    path.write_text(json.dumps({"provider": "google", "model": "m", "timeout": 5, "max_retries": 1}), encoding="utf-8")
    secret = "AIza-this-is-a-secret"
    status, detail = LlmGateway(Settings(_env_file=None, llm_config_path=path, gemini_api_key=secret)).status()
    assert secret not in f"{status} {detail}"


def test_a_missing_config_file_is_not_configured(tmp_path):
    status, detail = LlmGateway(Settings(_env_file=None, llm_config_path=tmp_path / "nope.json")).status()
    assert (status, detail) == ("not_configured", "config_missing")        # the file name is not exposed


def test_a_disabled_llm_is_not_configured():
    assert LlmGateway(Settings(_env_file=None, llm_enabled=False)).status()[0] == "not_configured"
