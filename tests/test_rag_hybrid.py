from pathlib import Path

import pytest

from backend.rag.chunker import Chunk
from backend.rag.corpus import SourceDoc
from backend.rag.embeddings import HashEmbedder
from backend.rag.hybrid import Bm25Index, HybridSearcher, rrf_fuse, stem, tokenize
from backend.rag.store import Hit, VectorStore


# ------------------------------------------------------------------ words

def test_tokenize_drops_stopwords_numbers_and_short_words():
    assert tokenize("What should the operator check when 12 meters are frozen?") == ["operator", "check", "meter", "frozen"]


def test_the_small_stemmer_makes_plurals_and_forms_equal():
    assert stem("meters") == stem("meter")
    assert stem("readings") == stem("reading")
    assert stem("operations") == stem("operation")
    assert stem("bus") == "bus"                       # too short to cut


# ------------------------------------------------------------------ BM25

DOCS = {
    "a": "frozen meter readings repeat the same value because the communication failed",
    "b": "meter installation requires a certified electrician and a labelled panel",
    "c": "night setback schedules reduce heating outside occupied hours",
    "d": "meter meter meter meter meter",
}


def test_the_passage_with_the_query_words_comes_first():
    ranking = Bm25Index(DOCS).search("frozen meter readings")

    assert ranking[0][0] == "a"


def test_a_rare_word_weighs_more_than_a_common_one():
    ranking = dict(Bm25Index(DOCS).search("frozen meter"))

    assert ranking["a"] > ranking["d"]                 # "frozen" is rare; "meter" is in most passages


def test_a_passage_without_any_query_word_is_not_returned():
    assert "c" not in dict(Bm25Index(DOCS).search("frozen meter"))
    assert Bm25Index(DOCS).search("zzz qqq") == []


def test_repeating_a_word_does_not_make_a_passage_win_by_a_lot():
    ranking = dict(Bm25Index(DOCS).search("meter"))

    assert ranking["d"] < 2.6 * ranking["b"]           # saturation: five times the word is not five times the score


def test_empty_index_and_limit():
    assert Bm25Index({}).search("meter") == []
    assert len(Bm25Index(DOCS).search("meter", n=1)) == 1


# ------------------------------------------------------------------ fusion

def test_rrf_by_hand():
    fused = rrf_fuse([["a", "b", "c"], ["b", "d"]], k=60)
    scores = dict(fused)

    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["d"] == pytest.approx(1 / 62)
    assert fused[0][0] == "b"                          # in both rankings: first


def test_rrf_weights_change_the_order():
    equal = rrf_fuse([["a"], ["b"]], k=60)
    weighted = rrf_fuse([["a"], ["b"]], weights=[1.0, 3.0], k=60)

    assert equal[0][0] == "a"                          # equal weights: tie broken by id
    assert weighted[0][0] == "b"


# ------------------------------------------------------------------ the hybrid searcher on a real (small) store

def doc(doc_id):
    return SourceDoc(id=doc_id, title=f"Guide {doc_id}", publisher="p", url=f"https://example.org/{doc_id}", language="en",
                     license_note="free", topics=(), file_name=f"{doc_id}.pdf", path=Path(f"{doc_id}.pdf"))


def chunk(doc_id, page, text):
    return Chunk(chunk_id=f"{doc_id}-p{page:04d}-c00", doc_id=doc_id, page=page, index=0, text=text)


@pytest.fixture
def store(tmp_path):
    s = VectorStore(tmp_path / "chroma", HashEmbedder())
    s.upsert_chunks([chunk("doc01", 1, "night setback schedules for heating and ventilation equipment"),
                     chunk("doc01", 2, "lighting controls and occupancy sensors in offices"),
                     chunk("doc02", 5, "frozen meter readings and communication failure of the data collection"),
                     chunk("doc02", 6, "meter installation requires a certified electrician")],
                    {"doc01": doc("doc01"), "doc02": doc("doc02")})
    return s


def test_all_chunks_returns_everything_across_pages(store):
    assert len(list(store.all_chunks(page_size=3))) == 4
    assert {c.chunk_id for c in store.all_chunks(page_size=1)} == {c.chunk_id for c in store.all_chunks(page_size=100)}


def test_score_chunks_is_the_cosine_used_by_search(store):
    hits = store.search("frozen meter readings communication", k=4)

    scores = store.score_chunks("frozen meter readings communication", [h.chunk_id for h in hits])

    for hit in hits:
        assert scores[hit.chunk_id] == pytest.approx(hit.score, abs=1e-3)
    assert store.score_chunks("anything", []) == {}


def test_hybrid_search_returns_hits_with_cosine_scores_and_sources(store):
    hits = HybridSearcher(store).search("frozen meter readings", k=2)

    assert isinstance(hits[0], Hit)
    assert hits[0].doc_id == "doc02" and hits[0].page == 5
    assert hits[0].title == "Guide doc02" and hits[0].url == "https://example.org/doc02"
    assert all(0.0 <= h.score <= 1.0 for h in hits)


def test_a_passage_found_only_by_words_still_gets_a_cosine_score(store):
    class VectorBlind:
        """A store whose vector search finds nothing, so the passage can only come from the keywords."""

        def __init__(self, real):
            self.real = real

        def all_chunks(self, page_size=500):
            return self.real.all_chunks(page_size)

        def search(self, query, k=4, doc_ids=None):
            return []

        def score_chunks(self, query, ids):
            return self.real.score_chunks(query, ids)

    hits = HybridSearcher(VectorBlind(store)).search("certified electrician", k=1)

    assert hits[0].doc_id == "doc02" and hits[0].page == 6
    assert hits[0].score > 0.0


def test_hybrid_respects_k_and_the_document_filter(store):
    hybrid = HybridSearcher(store)

    assert len(hybrid.search("meter", k=1)) == 1
    assert {h.doc_id for h in hybrid.search("meter schedules lighting", k=4, doc_ids=["doc01"])} == {"doc01"}
    assert hybrid.search("meter", k=0) == []


def test_hybrid_on_an_empty_store_returns_nothing(tmp_path):
    assert HybridSearcher(VectorStore(tmp_path / "empty", HashEmbedder())).search("meter") == []


def test_hybrid_brings_up_a_passage_that_the_vector_search_ranks_too_low(tmp_path):
    """Two short decoys repeat one query word, so the vector search ranks them first. The passage that holds
    BOTH rare query words is only third for the vectors, but first for the keywords: the hybrid keeps it in the top 2."""
    s = VectorStore(tmp_path / "chroma", HashEmbedder())
    s.upsert_chunks([chunk("doc01", 1, "sensor sensor sensor sensor"),
                     chunk("doc01", 2, "sensor sensor sensor"),
                     chunk("doc02", 1, "flatline sensor readings schedules heating ventilation lighting occupancy offices equipment controls")],
                    {"doc01": doc("doc01"), "doc02": doc("doc02")})
    target = ("doc02", 1)

    vector_top2 = {(h.doc_id, h.page) for h in s.search("flatline sensor", k=2)}
    hybrid_top2 = {(h.doc_id, h.page) for h in HybridSearcher(s).search("flatline sensor", k=2)}

    assert target not in vector_top2                      # the vector search alone misses it
    assert target in hybrid_top2                          # the keywords bring it back


def test_hybrid_still_answers_when_the_keywords_find_nothing(tmp_path):
    """A question made only of common words gives no keyword at all: the vector search must carry the answer."""
    s = VectorStore(tmp_path / "chroma", HashEmbedder())
    s.upsert_chunks([chunk("doc01", 1, "certified electrician installs panels"), chunk("doc09", 1, "what the same value repeats")],
                    {"doc01": doc("doc01"), "doc09": doc("doc09")})        # the right passage sorts LAST by id on purpose
    assert tokenize("what the same") == []                 # no keyword left after removing the common words

    hits = HybridSearcher(s).search("what the same", k=1)

    assert (hits[0].doc_id, hits[0].page) == ("doc09", 1)
