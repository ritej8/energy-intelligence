"""Read and check the corpus sheet (corpus/sources.csv)."""

import csv
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

REQUIRED_COLUMNS = ("id", "title", "publisher", "url", "language", "license_note", "topics", "file_name", "status")


class CorpusError(Exception):
    """The corpus sheet has problems. `.problems` lists ALL of them."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class SourceDoc:
    id: str
    title: str
    publisher: str
    url: str
    language: str
    license_note: str
    topics: tuple[str, ...]
    file_name: str
    path: Path
    skip_pages: tuple[tuple[int, int], ...] = ()


def parse_page_ranges(value: str) -> tuple[tuple[int, int], ...]:
    """'1-6; 250-260; 9' -> ((1, 6), (250, 260), (9, 9)). Raises ValueError on anything else."""
    ranges = []
    for part in (value or "").replace(",", ";").split(";"):
        part = part.strip()
        if not part:
            continue
        first, _, last = part.partition("-")
        low, high = int(first), int(last or first)
        if low < 1 or high < low:
            raise ValueError(part)
        ranges.append((low, high))
    return tuple(ranges)


def load_sources(csv_path, corpus_dir) -> list[SourceDoc]:
    """Return the documents whose status is 'downloaded', after checking them.

    Rows with another status (for example 'candidate') are ignored. Raises CorpusError
    listing every problem found: missing column, duplicate id, empty or 'unclear' licence
    note, missing file.
    """
    csv_path, raw_dir = Path(csv_path), Path(corpus_dir) / "raw"
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise CorpusError([f"missing columns: {', '.join(missing)}"])
        rows = list(reader)

    problems, docs, seen = [], [], set()
    for line, row in enumerate(rows, start=2):                      # line 1 is the header
        doc_id = (row["id"] or "").strip()
        if not doc_id:
            problems.append(f"line {line}: empty id")
            continue
        if doc_id in seen:
            problems.append(f"line {line}: duplicate id {doc_id}")
        seen.add(doc_id)
        if (row["status"] or "").strip().lower() != "downloaded":
            continue

        licence = (row["license_note"] or "").strip()
        if not licence or licence.lower() == "unclear":
            problems.append(f"{doc_id}: licence note is empty or 'unclear'")
        file_name = (row["file_name"] or "").strip()
        path = raw_dir / file_name
        if not file_name or not path.is_file():
            problems.append(f"{doc_id}: file not found in {raw_dir} ({file_name or 'no file name'})")
            continue
        try:
            skip = parse_page_ranges(row.get("skip_pages") or "")
        except ValueError as exc:
            problems.append(f"{doc_id}: invalid skip_pages value '{exc}' (write for example 1-6;250-260)")
            continue
        docs.append(SourceDoc(
            id=doc_id, title=(row["title"] or "").strip(), publisher=(row["publisher"] or "").strip(),
            url=(row["url"] or "").strip(), language=(row["language"] or "").strip(), license_note=licence,
            topics=tuple(t.strip() for t in (row["topics"] or "").split(";") if t.strip()),
            file_name=file_name, path=path, skip_pages=skip))

    if problems:
        raise CorpusError(problems)
    return docs


def sheet_status_counts(csv_path) -> dict[str, int]:
    """How many rows of the sheet have each status, for example {"candidate": 5, "downloaded": 2}.
    Useful to explain why nothing was loaded."""
    with Path(csv_path).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    return dict(Counter((r.get("status") or "").strip().lower() or "(empty)" for r in rows))
