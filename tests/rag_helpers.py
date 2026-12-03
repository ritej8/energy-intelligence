"""Helpers shared by the RAG tests: fake PDFs, a scripted LLM, sample corpus."""
import csv
import json
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from backend.rag.embeddings import HashEmbedder
from backend.rag.store import VectorStore

HERE = Path(__file__).parent

SENTENCES = {
    "setback": ["Equipment should be switched to night setback outside occupied hours.",
                "Check the schedule of heating and ventilation for weekends and nights.",
                "Review the building automation schedule when consumption rises at night."],
    "meter": ["Verify that the meter communicates and that readings are not frozen.",
              "A reading that repeats the same value for hours may come from the data collection chain.",
              "Compare the meter with the supervision system and check the communication logs."],
    "outage": ["A complete shutdown of many buildings at the same time can come from a shared power supply.",
               "Check the electrical supply logs and the alarms of the site for power cuts.",
               "Ask the operator whether a planned shutdown was recorded on that day."],
}


def topic_text(topic: str, repeat: int = 3) -> str:
    """A few lines of text (more than 200 characters) about one topic."""
    return "\n".join(SENTENCES[topic] * repeat)


def make_pdf(path, pages: list[str], header: str | None = None, page_numbers: bool = False,
             footer_fmt: str | None = None):
    """Write a simple PDF: one string per page, lines separated by newlines."""
    c = canvas.Canvas(str(path), pagesize=A4)
    for number, text in enumerate(pages, start=1):
        if header:
            c.drawString(60, 810, header)
        y = 780
        for line in text.splitlines():
            c.drawString(60, y, line)
            y -= 16
        if page_numbers:
            c.drawString(300, 30, str(number))
        if footer_fmt:
            c.drawString(60, 50, footer_fmt.format(n=number))
        c.showPage()
    c.save()


def make_corpus(root: Path) -> Path:
    """A small corpus: 3 documents of 2 pages, a sheet, one candidate row. Returns the sheet path."""
    raw = root / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    docs = [("doc01", "Scheduling guide", ["setback", "meter"]),
            ("doc02", "Metering guide", ["meter", "meter"]),
            ("doc03", "Power supply guide", ["outage", "setback"])]
    rows = []
    for doc_id, title, topics in docs:
        make_pdf(raw / f"{doc_id}.pdf", [topic_text(t) for t in topics])
        rows.append({"id": doc_id, "title": title, "publisher": "Test publisher", "url": f"https://example.org/{doc_id}",
                     "language": "en", "license_note": "free to reuse (test)", "topics": "test;demo",
                     "file_name": f"{doc_id}.pdf", "status": "downloaded"})
    rows.append({"id": "doc04", "title": "Not downloaded yet", "publisher": "x", "url": "https://example.org/4",
                 "language": "en", "license_note": "", "topics": "", "file_name": "", "status": "candidate"})
    sheet = root / "sources.csv"
    with sheet.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return sheet


def build_store(tmp_path: Path):
    """A store filled with the sample corpus (HashEmbedder, no network). Returns (store, sheet, corpus_dir)."""
    from backend.rag.ingest import ingest_corpus

    corpus_dir = tmp_path / "corpus"
    sheet = make_corpus(corpus_dir)
    store = VectorStore(tmp_path / "chroma", HashEmbedder())
    ingest_corpus(sheet, corpus_dir, store)
    return store, sheet, corpus_dir


class ScriptedLLM:
    """Returns prepared LLMResponse objects (one per call, the last one repeats), records every call."""

    def __init__(self, *texts, error=None, model="fake-model"):
        self.texts, self.error, self.model, self.calls = list(texts), error, model, []

    def generate(self, system: str, user: str):
        from backend.llm.LLMadapter import LLMResponse

        self.calls.append({"system": system, "user": user})
        if self.error is not None:
            raise self.error
        text = self.texts.pop(0) if len(self.texts) > 1 else self.texts[0]
        return LLMResponse(text=text, model=self.model, input_tokens=100, output_tokens=50,
                           total_tokens=150, latency_seconds=0.1)


def load_evidence():
    lines = (HERE / "evidence_sample.jsonl").read_text(encoding="utf-8").splitlines()
    return {r["event_id"]: r for r in map(json.loads, filter(str.strip, lines))}


def load_golden():
    items = json.loads((HERE / "golden_explanations.json").read_text(encoding="utf-8"))
    return {g["event_id"]: g for g in items}
