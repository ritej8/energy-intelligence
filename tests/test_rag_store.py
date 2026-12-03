from pathlib import Path

import numpy as np
import pytest
from chromadb import EmbeddingFunction

from backend.rag.chunker import Chunk
from backend.rag.corpus import SourceDoc
from backend.rag.embeddings import HashEmbedder
from backend.rag.store import VectorStore, VectorStoreError


def doc(doc_id, title="Guide"):
    return SourceDoc(id=doc_id, title=title, publisher="p", url=f"https://example.org/{doc_id}", language="en",
                     license_note="free", topics=(), file_name=f"{doc_id}.pdf", path=Path(f"{doc_id}.pdf"))


def chunk(doc_id, page, text, index=0):
    return Chunk(chunk_id=f"{doc_id}-p{page:04d}-c{index:02d}", doc_id=doc_id, page=page, index=index, text=text)


@pytest.fixture
def store(tmp_path):
    s = VectorStore(tmp_path / "chroma", HashEmbedder())
    docs = {"doc01": doc("doc01", "Scheduling guide"), "doc02": doc("doc02", "Metering guide")}
    s.upsert_chunks([chunk("doc01", 1, "night setback schedule for heating and ventilation equipment"),
                     chunk("doc01", 2, "lighting controls and occupancy sensors in offices"),
                     chunk("doc02", 5, "meter readings frozen communication failure data collection")], docs)
    return s


def test_search_returns_the_right_passage_with_its_source(store):
    hits = store.search("what to check when meter readings are frozen", k=2)

    assert hits[0].doc_id == "doc02"
    assert hits[0].page == 5
    assert hits[0].title == "Metering guide"
    assert hits[0].url == "https://example.org/doc02"
    assert "frozen" in hits[0].text


def test_results_are_sorted_by_decreasing_score(store):
    hits = store.search("night setback schedule", k=3)

    scores = [h.score for h in hits]
    assert scores == sorted(scores, reverse=True)
    assert hits[0].doc_id == "doc01" and hits[0].page == 1
    assert 0.0 <= hits[0].score <= 1.0


def test_upserting_twice_does_not_duplicate(store):
    docs = {"doc01": doc("doc01")}
    before = store.count()

    store.upsert_chunks([chunk("doc01", 1, "night setback schedule for heating and ventilation equipment")], docs)

    assert store.count() == before


def test_filter_on_one_or_several_documents(store):
    only_doc01 = store.search("meter readings frozen", k=5, doc_ids=["doc01"])
    both = store.search("meter readings frozen", k=5, doc_ids=["doc01", "doc02"])

    assert {h.doc_id for h in only_doc01} == {"doc01"}
    assert {h.doc_id for h in both} == {"doc01", "doc02"}


def test_delete_doc_removes_all_its_chunks(store):
    store.delete_doc("doc01")

    assert store.count() == 1
    assert store.doc_ids() == {"doc02"}


def test_empty_store_and_k_larger_than_content(tmp_path, store):
    empty = VectorStore(tmp_path / "other", HashEmbedder())

    assert empty.search("anything") == []
    assert len(store.search("schedule", k=50)) == store.count()
    assert store.search("schedule", k=0) == []


def test_store_keeps_its_data_when_reopened(tmp_path, store):
    reopened = VectorStore(tmp_path / "chroma", HashEmbedder())

    assert reopened.count() == store.count()


def test_opening_with_another_embedding_model_is_refused(tmp_path, store):
    class Other(EmbeddingFunction):
        def __init__(self):
            pass

        def __call__(self, input):
            return [np.ones(8, dtype=np.float32) for _ in input]

        @staticmethod
        def name():
            return "other-embedder"

        def get_config(self):
            return {}

        @staticmethod
        def build_from_config(config):
            return Other()

    with pytest.raises(VectorStoreError, match="embedding model"):
        VectorStore(tmp_path / "chroma", Other())


def test_upserting_the_same_id_replaces_the_text(store):
    docs = {"doc01": doc("doc01")}

    store.upsert_chunks([chunk("doc01", 1, "completely new text about chillers and cooling towers")], docs)

    hits = store.search("chillers cooling towers", k=1)
    assert hits[0].chunk_id == "doc01-p0001-c00"
    assert "chillers" in hits[0].text
    assert all("night setback" not in h.text for h in store.search("night setback", k=5) if h.chunk_id == "doc01-p0001-c00")
