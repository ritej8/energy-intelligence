"""Measure the search and choose the refusal threshold (milestone 4.5).

    python scripts/evaluate_retrieval.py                        # uses tests/data/retrieval_questions.csv
    python scripts/evaluate_retrieval.py --k 3 --show-rows      # also one line per question
    python scripts/evaluate_retrieval.py --write-threshold      # write the suggested min_score into config/rag.json
    python scripts/evaluate_retrieval.py --compare              # vector search against hybrid search (vector + keywords)
    python scripts/evaluate_retrieval.py --mode hybrid          # evaluate the hybrid search alone
    python scripts/evaluate_retrieval.py --show-misses          # print the passages found instead of the expected one

The questions file has the columns question, expected_doc_id, expected_pages, kind, language and, optionally,
also_accept (other correct places, for example doc08:30-33|doc01:12).
Leave expected_doc_id empty for a question the corpus cannot answer: those questions are what lets us
choose a threshold that refuses them.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.rag.embeddings import HashEmbedder, default_embedder          # noqa: E402
from backend.rag.hybrid import HybridSearcher                               # noqa: E402
from backend.rag.retrieval_eval import (evaluate_retrieval, format_report, load_questions,   # noqa: E402
                                        suggest_min_score)
from backend.rag.store import VectorStore, VectorStoreError                 # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--questions", type=Path, default=ROOT / "tests" / "data" / "retrieval_questions.csv")
    parser.add_argument("--embedder", choices=["default", "hash"], default="default")
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--config", type=Path, default=ROOT / "config" / "rag.json")
    parser.add_argument("--mode", choices=["vector", "hybrid"], default="vector")
    parser.add_argument("--compare", action="store_true", help="evaluate both modes and compare them")
    parser.add_argument("--show-misses", action="store_true", help="print the passages found instead of the expected one")
    parser.add_argument("--show-rows", action="store_true")
    parser.add_argument("--write-threshold", action="store_true")
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    embedder = HashEmbedder() if args.embedder == "hash" else default_embedder()
    try:
        store = VectorStore(ROOT / config["store_path"], embedder, config["collection"])
    except VectorStoreError as exc:
        sys.exit(f"Vector store problem: {exc}")
    if store.count() == 0:
        sys.exit("The vector store is empty: run scripts/ingest_corpus.py first.")
    if not args.questions.exists():
        sys.exit(f"Questions file not found: {args.questions}")

    questions = load_questions(args.questions)
    print(f"Store: {store.count()} chunks   Questions: {len(questions)}\n")

    if args.compare:
        hybrid = HybridSearcher(store)
        vector_report = evaluate_retrieval(store, questions, k=args.k)
        hybrid_report = evaluate_retrieval(hybrid, questions, k=args.k)
        print("                 hit@1    hit@%d    MRR" % args.k)
        for name, r in (("vector", vector_report), ("hybrid", hybrid_report)):
            print(f"  {name:8s}      {r.hit_at_1:5.0%}    {r.hit_at_k:5.0%}    {r.mrr:.2f}")
        print()
        report = hybrid_report if hybrid_report.mrr >= vector_report.mrr else vector_report
        print("Detail for the better of the two:\n")
    else:
        report = evaluate_retrieval(HybridSearcher(store) if args.mode == "hybrid" else store, questions, k=args.k)
    print(format_report(report, config.get("min_score"), show_snippets=args.show_misses))

    if args.show_rows:
        print("\nPer question:")
        for row in report.rows:
            kind = "answerable  " if row.answerable else "unanswerable"
            found = "-" if row.rank is None else f"rank {row.rank}"
            print(f"  [{kind}] {found:7s} best {row.top_score:.2f} ({row.top_ref})  {row.question[:70]}")

    suggestion = suggest_min_score(report)
    if args.write_threshold:
        if suggestion is None:
            sys.exit("\nNo clean threshold to write: fix the questions or the retrieval first.")
        config["min_score"] = suggestion
        args.config.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        print(f"\nWrote min_score = {suggestion} into {args.config}")


if __name__ == "__main__":
    main()
