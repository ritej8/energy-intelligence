"""Load the corpus into the vector store (milestone 4.4).

Run from anywhere:
    python scripts/ingest_corpus.py                    # real embedding model (downloads it the first time)
    python scripts/ingest_corpus.py --embedder hash    # offline demo model: no download, not semantic
    python scripts/ingest_corpus.py --preview 2        # also print the first 2 chunks of each document

Paths and chunk sizes come from config/rag.json. It can be run again at any time: nothing is duplicated.
"""
import argparse
import json
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # the repository root (contains backend/)
sys.path.insert(0, str(ROOT))

from backend.rag.corpus import CorpusError, sheet_status_counts   # noqa: E402
from backend.rag.embeddings import HashEmbedder, default_embedder   # noqa: E402
from backend.rag.ingest import ingest_corpus        # noqa: E402
from backend.rag.store import VectorStore, VectorStoreError          # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--embedder", choices=["default", "hash"], default="default")
    parser.add_argument("--preview", type=int, default=0, help="print the first N chunks of each document")
    parser.add_argument("--config", type=Path, default=ROOT / "config" / "rag.json")
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    embedder = HashEmbedder() if args.embedder == "hash" else default_embedder()
    if args.embedder == "default":
        print("Using the default embedding model (the first run downloads it: please wait)...")

    try:
        store = VectorStore(ROOT / config["store_path"], embedder, config["collection"])
        report = ingest_corpus(ROOT / config["sources_csv"], ROOT / config["corpus_dir"], store,
                               max_chars=config["chunk_max_chars"], overlap_chars=config["chunk_overlap_chars"],
                               min_chars=config["chunk_min_chars"], sample_chunks=max(args.preview, 2))
    except CorpusError as exc:
        print("The corpus sheet has problems:")
        for problem in exc.problems:
            print(f"  - {problem}")
        sys.exit(1)
    except VectorStoreError as exc:
        sys.exit(f"Vector store problem: {exc}")

    print(f"\nDocuments loaded : {len(report.docs_ok)}   pages: {report.pages}   chunks: {report.chunks}")
    for doc_id in report.docs_ok:
        pages, chunks = report.per_doc[doc_id]
        print(f"  {doc_id}: {pages} pages, {chunks} chunks")
    for doc_id, reasons in report.dropped.items():
        print(f"  {doc_id}: left out " + ", ".join(f"{n} x {why}" for why, n in reasons.items()))
    for doc_id, reason in report.docs_skipped.items():
        print(f"  SKIPPED {doc_id}: {reason}")
    for doc_id in report.docs_removed:
        print(f"  removed from the store: {doc_id}")
    print(f"Chunks now in the store: {store.count()}")

    if not report.docs_ok:
        sheet = ROOT / config["sources_csv"]
        counts = sheet_status_counts(sheet)
        print("\nNOTHING WAS LOADED.")
        print(f"  Sheet: {sheet}")
        print(f"  Rows by status: {counts or 'no rows'}")
        if not counts.get("downloaded"):
            print("  No row has status 'downloaded'. For each PDF you saved in corpus/raw/, fill the columns")
            print("  file_name and license_note and set status to downloaded, then run this script again.")
        elif report.docs_skipped:
            print("  Documents were found but could not be read (see SKIPPED above).")

    if args.preview:
        for doc_id in report.docs_ok:
            for i, text in enumerate(report.samples[doc_id][:args.preview], start=1):
                page = report.sample_pages[doc_id][i - 1]
                print(f"\n--- {doc_id}, PDF page {page}, chunk {i} ({len(text)} characters) ---")
                sample = textwrap.shorten(text.replace("\n", " "), width=600, placeholder=" ...")
                encoding = sys.stdout.encoding or "utf-8"
                print(sample.encode(encoding, errors="replace").decode(encoding))


if __name__ == "__main__":
    main()
