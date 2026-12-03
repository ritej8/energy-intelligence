"""Evaluate the retrieval of the technical corpus, scenario by scenario.

1) Run the queries and write a table to fill in by hand (opens in Excel):
       python scripts\\eval_retrieval.py
       python scripts\\eval_retrieval.py --k 6 --queries config\\retrieval_queries.json

2) Open the CSV, fill the column `pertinent` with  o  (relevant) or  n  (not relevant) for each row,
   then compute the precision of each query:
       python scripts\\eval_retrieval.py --summary docs\\evaluation_rag\\resultats_20261123_1030.csv

The queries tested are the built-in ones (variant "v1_actuelle", the ones used by the API) plus the variants
of the optional JSON file: {"<scenario>": {"<variant name>": "<query text>", ...}, ...}.
It uses neither Gemini nor the API: no cost, no quota.
"""

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.integrations.rag_query import SCENARIOS  # noqa: E402

BUILT_IN = "v1_actuelle"
COLUMNS = ["scenario", "variante", "rang", "document", "doc_id", "page_pdf", "score", "au_dessus_seuil",
           "extrait", "pertinent", "commentaire", "requete"]
YES, NO = {"o", "oui", "y", "yes", "1", "x"}, {"n", "non", "no", "0"}


def load_queries(path: Path | None) -> list[tuple[str, str, str]]:
    """(scenario, variant, text): the built-in query of each scenario, then the variants of the file."""
    queries = [(scenario, BUILT_IN, text) for scenario, text in SCENARIOS.items()]
    if path is not None and path.exists():
        extra = json.loads(path.read_text(encoding="utf-8"))
        for scenario, variants in extra.items():
            if scenario not in SCENARIOS:
                raise SystemExit(f"Unknown scenario '{scenario}' in {path.name}. Known: {', '.join(SCENARIOS)}")
            queries += [(scenario, name, text) for name, text in variants.items()]
    return queries


def run_queries(store, queries, k: int, min_score: float) -> list[dict]:
    rows = []
    for scenario, variant, text in queries:
        for rank, hit in enumerate(store.search(text, k=k), start=1):
            rows.append({
                "scenario": scenario, "variante": variant, "rang": rank, "document": hit.title,
                "doc_id": hit.doc_id, "page_pdf": hit.page, "score": f"{hit.score:.3f}".replace(".", ","),
                "au_dessus_seuil": "oui" if hit.score >= min_score else "non",
                "extrait": " ".join(hit.text.split())[:400], "pertinent": "", "commentaire": "", "requete": text})
    return rows


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig and ';' so that Excel (French settings) shows the accents and the columns correctly
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def summarize(path: Path) -> list[dict]:
    """Precision of each (scenario, variant): relevant passages / passages marked."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    stats: dict[tuple[str, str], dict] = {}
    for row in rows:
        entry = stats.setdefault((row["scenario"], row["variante"]), {"marked": 0, "relevant": 0, "total": 0})
        entry["total"] += 1
        mark = (row.get("pertinent") or "").strip().lower()
        if mark in YES or mark in NO:
            entry["marked"] += 1
            entry["relevant"] += mark in YES
    return [{"scenario": s, "variante": v, **e,
             "precision": (e["relevant"] / e["marked"]) if e["marked"] else None}
            for (s, v), e in stats.items()]


def print_summary(summary: list[dict]) -> None:
    print(f"{'scenario':<26}{'variante':<16}{'marques':>8}{'pertinents':>12}{'precision':>11}")
    for row in summary:
        precision = "-" if row["precision"] is None else f"{row['precision']:.0%}"
        note = "" if row["marked"] == row["total"] else f"   ({row['total'] - row['marked']} non marque(s))"
        print(f"{row['scenario']:<26}{row['variante']:<16}{row['marked']:>8}{row['relevant']:>12}{precision:>11}{note}")
    print()
    for scenario in dict.fromkeys(r["scenario"] for r in summary):
        scored = [r for r in summary if r["scenario"] == scenario and r["precision"] is not None]
        if scored:
            best = max(scored, key=lambda r: r["precision"])
            print(f"Meilleure variante pour {scenario} : {best['variante']} ({best['precision']:.0%})")


def open_store():
    from backend.rag.embeddings import default_embedder
    from backend.rag.store import VectorStore
    config = json.loads((ROOT / "config" / "rag.json").read_text(encoding="utf-8"))
    store = VectorStore(ROOT / config["store_path"], default_embedder(), config["collection"])
    return store, config


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--k", type=int, default=None, help="passages per query (default: k of config/rag.json)")
    parser.add_argument("--queries", type=Path, default=ROOT / "config" / "retrieval_queries.json")
    parser.add_argument("--out", type=Path, default=None, help="CSV to write (default: docs/evaluation_rag/resultats_<date>.csv)")
    parser.add_argument("--summary", type=Path, default=None, help="compute the precision from a filled-in CSV")
    args = parser.parse_args()

    if args.summary:
        print_summary(summarize(args.summary))
        return 0

    store, config = open_store()
    k = args.k or int(config.get("k", 4))
    queries = load_queries(args.queries)
    rows = run_queries(store, queries, k, float(config.get("min_score", 0.0)))
    out = args.out or ROOT / "docs" / "evaluation_rag" / f"resultats_{datetime.now():%Y%m%d_%H%M}.csv"
    write_csv(rows, out)
    print(f"{len(queries)} requete(s), {len(rows)} passage(s) -> {out}")
    print("Ouvre le fichier, remplis la colonne 'pertinent' avec o ou n, puis :")
    print(f"  python scripts\\eval_retrieval.py --summary {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
