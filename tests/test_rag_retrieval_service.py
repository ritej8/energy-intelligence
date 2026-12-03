import json

import pytest

from backend.rag.retrieval_service import RetrievalConfig, RetrievalService
from backend.rag.store import Hit
from rag_helpers import build_store


def hit(chunk_id, score, doc_id="doc01", page=1, text=None, title="Guide"):
    return Hit(chunk_id=chunk_id, doc_id=doc_id, title=title, url=f"https://example.org/{doc_id}", page=page,
               text=text or f"passage {chunk_id} about meters and schedules", score=score)


class FakeStore:
    """A store that returns prepared hits, and remembers how it was called."""

    def __init__(self, hits):
        self.hits, self.calls = hits, []

    def search(self, query, k=4, doc_ids=None):
        self.calls.append({"query": query, "k": k})
        return list(self.hits)[:k]


def service(hits, **config):
    store = FakeStore(hits)
    return RetrievalService(store, RetrievalConfig(**config)), store


# ------------------------------------------------------------------ the five jobs

def test_relevant_passages_come_back_numbered_with_their_references():
    svc, _ = service([hit("a", 0.8, "doc01", 3), hit("b", 0.6, "doc02", 7, title="Metering guide")])

    result = svc.retrieve("what to check when meter readings are frozen")

    assert not result.insufficient and result.reason is None
    assert [p.id for p in result.passages] == ["S1", "S2"]
    first, second = result.references
    assert (first.passage_id, first.doc_id, first.page, first.score) == ("S1", "doc01", 3, 0.8)
    assert (second.title, second.url, second.page) == ("Metering guide", "https://example.org/doc02", 7)


def test_passages_below_the_threshold_are_dropped_and_counted():
    svc, _ = service([hit("a", 0.8), hit("b", 0.2, page=2), hit("c", 0.1, page=3)], min_score=0.5)

    result = svc.retrieve("question")

    assert [p.hit.chunk_id for p in result.passages] == ["a"]
    assert result.rejected_below_threshold == 2


def test_a_score_equal_to_the_threshold_is_accepted():
    svc, _ = service([hit("a", 0.5)], min_score=0.5)

    assert not svc.retrieve("question").insufficient


def test_nothing_relevant_is_signalled_not_guessed():
    svc, _ = service([hit("a", 0.25), hit("b", 0.2, page=2)], min_score=0.5)

    result = svc.retrieve("question")

    assert result.insufficient and result.reason == "below_threshold"
    assert result.passages == [] and result.references == []
    assert result.best_score == 0.25                      # the caller can still see how close it was


def test_empty_store_is_signalled():
    svc, _ = service([])

    result = svc.retrieve("question")

    assert result.insufficient and result.reason == "no_results" and result.best_score is None


def test_at_most_k_passages_are_returned():
    hits = [hit(f"c{i}", 0.9 - i * 0.01, page=i) for i in range(8)]
    svc, _ = service(hits, k=3, candidates=8)

    result = svc.retrieve("question")

    assert [p.hit.chunk_id for p in result.passages] == ["c0", "c1", "c2"]
    assert result.rejected_by_limits == 5


def test_at_most_max_per_page_passages_come_from_one_page():
    hits = [hit("a", 0.9, page=1), hit("b", 0.85, page=1), hit("c", 0.8, page=1), hit("d", 0.7, page=2)]
    svc, _ = service(hits, max_per_page=2, k=4, candidates=4)

    result = svc.retrieve("question")

    assert [p.hit.chunk_id for p in result.passages] == ["a", "b", "d"]


def test_context_size_stays_within_the_budget():
    hits = [hit(f"c{i}", 0.9 - i * 0.05, page=i, text="x" * 1200) for i in range(5)]
    svc, _ = service(hits, max_context_chars=3000, k=5, candidates=5)

    result = svc.retrieve("question")

    assert result.context_chars <= 3000
    assert len(result.passages) == 2
    assert result.rejected_by_limits == 3
    assert result.context_chars == sum(len(p.hit.text) for p in result.passages)


def test_a_budget_smaller_than_any_passage_is_reported():
    svc, _ = service([hit("a", 0.9, text="x" * 1200)], max_context_chars=500)

    result = svc.retrieve("question")

    assert result.insufficient and result.reason == "context_budget_too_small"


def test_the_order_given_by_the_store_is_kept_and_the_best_score_is_the_maximum():
    # a hybrid search ranks by fused rank, not by score: the service must not reorder
    svc, _ = service([hit("first", 0.4, page=1), hit("second", 0.9, page=2), hit("third", 0.6, page=3)])

    result = svc.retrieve("question")

    assert [p.hit.chunk_id for p in result.passages] == ["first", "second", "third"]
    assert [p.id for p in result.passages] == ["S1", "S2", "S3"]
    assert result.best_score == 0.9


def test_the_store_is_asked_for_the_candidates_not_only_k():
    svc, store = service([hit("a", 0.9)], k=4, candidates=12)

    svc.retrieve("  what about meters?  ")

    assert store.calls == [{"query": "what about meters?", "k": 12}]


@pytest.mark.parametrize("query", ["", "   ", None])
def test_an_empty_question_is_refused(query):
    svc, _ = service([hit("a", 0.9)])

    with pytest.raises(ValueError):
        svc.retrieve(query)


def test_the_excerpt_is_short_and_marked_when_cut():
    svc, _ = service([hit("a", 0.9, text="y" * 900), hit("b", 0.8, page=2, text="short text")])

    first, second = svc.retrieve("question").references

    assert len(first.excerpt) <= 303 and first.excerpt.endswith("...")
    assert second.excerpt == "short text"


# ------------------------------------------------------------------ with a real store

def test_with_a_real_store_a_related_question_is_answered_and_an_unrelated_one_is_refused(tmp_path):
    store, _, _ = build_store(tmp_path)
    svc = RetrievalService(store, RetrievalConfig(min_score=0.3, k=3))

    related = svc.retrieve("Check the electrical supply logs for power cuts at the site")
    unrelated = svc.retrieve("recipe for chocolate cake")

    assert not related.insufficient
    assert related.references[0].doc_id == "doc03"
    assert related.references[0].title == "Power supply guide"
    assert unrelated.insufficient and unrelated.reason == "below_threshold"


# ------------------------------------------------------------------ configuration

@pytest.mark.parametrize("bad", [{"k": 0}, {"min_score": 1.5}, {"min_score": -0.1}, {"k": 5, "candidates": 3},
                                 {"max_context_chars": 100}, {"max_per_page": 0}])
def test_invalid_configuration_is_refused(bad):
    with pytest.raises(ValueError):
        RetrievalConfig(**bad)


def test_configuration_is_read_from_the_json_file(tmp_path):
    path = tmp_path / "rag.json"
    path.write_text(json.dumps({"store_path": "x", "k": 5, "min_score": 0.42, "max_context_chars": 4000,
                                "max_per_page": 1, "candidates": 20, "unrelated_key": True}), encoding="utf-8")

    config = RetrievalConfig.from_json(path)

    assert (config.k, config.min_score, config.max_context_chars, config.max_per_page, config.candidates) == (5, 0.42, 4000, 1, 20)
