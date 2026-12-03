
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.rag.embeddings import default_embedder
from backend.rag.store import VectorStore


def main():
    config_path = ROOT / "config" / "rag.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))

    store = VectorStore(
        ROOT / config["store_path"],
        default_embedder(),
        config["collection"]
    )

    query = (
        "Advanced metering infrastructure (AMI) communication outage "
        "affecting multiple electricity meters simultaneously. "
        "Common network failure, meter data collection system outage, "
        "head-end system failure, gateway failure, communication "
        "concentrator failure, loss of communication with multiple "
        "meters, centralized meter data acquisition interruption."
    )

    hits = store.search(query, k=config["k"])

    print(f"Query: {query}")
    print(f"Results: {len(hits)}")

    for i, hit in enumerate(hits, start=1):
        print(f"\n{'=' * 60}")
        print(f"Result {i}")
        print(f"Document : {hit.title} ({hit.doc_id})")
        print(f"Page     : {hit.page}")
        print(f"Score    : {hit.score}")
        print(f"Text     :\n{hit.text}")


if __name__ == "__main__":
    main()
