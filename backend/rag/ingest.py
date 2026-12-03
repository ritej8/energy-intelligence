"""Corpus to vector store."""

from dataclasses import dataclass, field

from backend.rag.boilerplate import boilerplate_reason
from backend.rag.chunker import chunk_pages
from backend.rag.corpus import load_sources
from backend.rag.loader import PdfLoadError, load_pdf_pages
from backend.rag.store import VectorStore


@dataclass
class IngestReport:
    docs_ok: list[str] = field(default_factory=list)
    docs_skipped: dict[str, str] = field(default_factory=dict)       # doc id -> reason
    docs_removed: list[str] = field(default_factory=list)            # in the store but no longer in the sheet
    pages: int = 0
    chunks: int = 0
    per_doc: dict[str, tuple[int, int]] = field(default_factory=dict)      # doc id -> (pages, chunks)
    samples: dict[str, list[str]] = field(default_factory=dict)            # doc id -> first chunk texts, to eyeball
    sample_pages: dict[str, list[int]] = field(default_factory=dict)
    dropped: dict[str, dict[str, int]] = field(default_factory=dict)       # doc id -> {reason: number of chunks left out}


def ingest_corpus(sources_csv, corpus_dir, store: VectorStore, max_chars=1200, overlap_chars=150,
                  min_chars=150, prune=True, drop_boilerplate=True, sample_chunks=2) -> IngestReport:
    """Load every downloaded document, cut it into chunks and put them in the store.

    It can be run again at any time: the chunks of a document are replaced, never duplicated. A document
    that cannot be read is reported in `docs_skipped` and does not stop the others. With prune=True,
    documents that are no longer in the sheet are removed from the store. Pages listed in the sheet's
    `skip_pages` column are left out; boilerplate passages can also be excluded.
    """
    docs = load_sources(sources_csv, corpus_dir)
    docs_by_id = {d.id: d for d in docs}
    report = IngestReport()

    for doc in docs:
        try:
            pages = load_pdf_pages(doc.path)
        except PdfLoadError as exc:
            report.docs_skipped[doc.id] = str(exc)
            continue
        pages = [p for p in pages if not any(low <= p.number <= high for low, high in doc.skip_pages)]
        chunks = chunk_pages(doc.id, pages, max_chars=max_chars, overlap_chars=overlap_chars, min_chars=min_chars)
        if drop_boilerplate:
            kept, reasons = [], {}
            for chunk in chunks:
                reason = boilerplate_reason(chunk.text)
                if reason:
                    reasons[reason] = reasons.get(reason, 0) + 1
                else:
                    kept.append(chunk)
            chunks = kept
            if reasons:
                report.dropped[doc.id] = reasons
        if not chunks:
            report.docs_skipped[doc.id] = "no text left after cleaning"
            continue
        store.delete_doc(doc.id)                                       # no old chunk survives a change
        store.upsert_chunks(chunks, docs_by_id)
        report.docs_ok.append(doc.id)
        report.pages += len(pages)
        report.chunks += len(chunks)
        report.per_doc[doc.id] = (len(pages), len(chunks))
        samples = chunks[:max(0, sample_chunks)]
        report.samples[doc.id] = [c.text for c in samples]
        report.sample_pages[doc.id] = [c.page for c in samples]

    if prune:
        for stale in sorted(store.doc_ids() - set(docs_by_id)):
            store.delete_doc(stale)
            report.docs_removed.append(stale)
    return report
