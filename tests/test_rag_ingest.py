from backend.rag.embeddings import HashEmbedder
from backend.rag.ingest import ingest_corpus
from backend.rag.store import VectorStore
from rag_helpers import build_store, make_corpus, make_pdf, topic_text


def test_corpus_is_loaded_into_the_store(tmp_path):
    corpus_dir = tmp_path / "corpus"
    sheet = make_corpus(corpus_dir)
    store = VectorStore(tmp_path / "chroma", HashEmbedder())

    report = ingest_corpus(sheet, corpus_dir, store)

    assert report.docs_ok == ["doc01", "doc02", "doc03"]
    assert report.pages == 6
    assert report.chunks == store.count() >= 6
    assert report.docs_skipped == {}


def test_running_twice_gives_the_same_count(tmp_path):
    store, sheet, corpus_dir = build_store(tmp_path)
    before = store.count()

    ingest_corpus(sheet, corpus_dir, store)

    assert store.count() == before


def test_a_changed_document_leaves_no_old_chunk(tmp_path):
    store, sheet, corpus_dir = build_store(tmp_path)
    make_pdf(corpus_dir / "raw" / "doc01.pdf", [topic_text("outage", 1) * 3])          # one page now

    ingest_corpus(sheet, corpus_dir, store)

    pages = {h.page for h in store.search("power supply shutdown", k=50, doc_ids=["doc01"])}
    assert pages == {1}


def test_a_scanned_document_is_skipped_with_its_reason_and_the_rest_passes(tmp_path):
    corpus_dir = tmp_path / "corpus"
    sheet = make_corpus(corpus_dir)
    make_pdf(corpus_dir / "raw" / "doc02.pdf", ["", ""])
    store = VectorStore(tmp_path / "chroma", HashEmbedder())

    report = ingest_corpus(sheet, corpus_dir, store)

    assert "doc02" in report.docs_skipped and "scanned" in report.docs_skipped["doc02"]
    assert report.docs_ok == ["doc01", "doc03"]


def test_documents_removed_from_the_sheet_are_pruned(tmp_path):
    store, sheet, corpus_dir = build_store(tmp_path)
    text = sheet.read_text(encoding="utf-8").replace(",downloaded", ",candidate", 1)    # doc01 is no longer downloaded
    sheet.write_text(text, encoding="utf-8")

    report = ingest_corpus(sheet, corpus_dir, store)

    assert report.docs_removed == ["doc01"]
    assert store.doc_ids() == {"doc02", "doc03"}


def test_pruning_can_be_disabled(tmp_path):
    store, sheet, corpus_dir = build_store(tmp_path)
    sheet.write_text(sheet.read_text(encoding="utf-8").replace(",downloaded", ",candidate", 1), encoding="utf-8")

    ingest_corpus(sheet, corpus_dir, store, prune=False)

    assert "doc01" in store.doc_ids()


def test_chunk_parameters_change_the_number_of_chunks(tmp_path):
    corpus_dir = tmp_path / "corpus"
    sheet = make_corpus(corpus_dir)
    small = VectorStore(tmp_path / "a", HashEmbedder())
    large = VectorStore(tmp_path / "b", HashEmbedder())

    ingest_corpus(sheet, corpus_dir, small, max_chars=300, overlap_chars=0)
    ingest_corpus(sheet, corpus_dir, large, max_chars=1500)

    assert small.count() > large.count()


def test_report_gives_pages_chunks_and_samples_per_document(tmp_path):
    corpus_dir = tmp_path / "corpus"
    sheet = make_corpus(corpus_dir)
    store = VectorStore(tmp_path / "chroma", HashEmbedder())

    report = ingest_corpus(sheet, corpus_dir, store)

    assert set(report.per_doc) == {"doc01", "doc02", "doc03"}
    assert report.per_doc["doc01"][0] == 2
    assert sum(chunks for _, chunks in report.per_doc.values()) == report.chunks
    assert all(1 <= len(texts) <= 2 and all(texts) for texts in report.samples.values())


def _add_skip_pages(sheet, doc_id, value):
    import csv
    with sheet.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    with sheet.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]) + ["skip_pages"])
        writer.writeheader()
        writer.writerows([{**r, "skip_pages": value if r["id"] == doc_id else ""} for r in rows])


def test_skip_pages_leaves_those_pages_out(tmp_path):
    corpus_dir = tmp_path / "corpus"
    sheet = make_corpus(corpus_dir)
    _add_skip_pages(sheet, "doc01", "1")
    store = VectorStore(tmp_path / "chroma", HashEmbedder())

    report = ingest_corpus(sheet, corpus_dir, store)

    assert report.per_doc["doc01"][0] == 1
    assert {h.page for h in store.search("meter readings frozen night setback", k=50, doc_ids=["doc01"])} == {2}


def test_boilerplate_chunks_are_left_out_and_counted(tmp_path):
    corpus_dir = tmp_path / "corpus"
    sheet = make_corpus(corpus_dir)
    legal = ("DISCLAIMER This report was prepared as an account of work. Neither the United States Government nor any "
             "agency thereof makes any warranty, express or implied. " * 3)
    make_pdf(corpus_dir / "raw" / "doc01.pdf", [legal, topic_text("meter")])
    store = VectorStore(tmp_path / "chroma", HashEmbedder())

    report = ingest_corpus(sheet, corpus_dir, store)

    assert report.dropped["doc01"] == {"legal notice": 1}
    assert all("DISCLAIMER" not in h.text for h in store.search("disclaimer warranty government", k=50, doc_ids=["doc01"]))


def test_boilerplate_filter_can_be_disabled(tmp_path):
    corpus_dir = tmp_path / "corpus"
    sheet = make_corpus(corpus_dir)
    legal = ("DISCLAIMER This report was prepared as an account of work. Neither the United States Government nor any "
             "agency thereof makes any warranty, express or implied. " * 3)
    make_pdf(corpus_dir / "raw" / "doc01.pdf", [legal, topic_text("meter")])
    store = VectorStore(tmp_path / "chroma", HashEmbedder())

    report = ingest_corpus(sheet, corpus_dir, store, drop_boilerplate=False)

    assert report.dropped == {}
    assert any("DISCLAIMER" in h.text for h in store.search("disclaimer warranty government", k=50, doc_ids=["doc01"]))
