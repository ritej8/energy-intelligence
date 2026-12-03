import csv

import pytest

from backend.rag.corpus import CorpusError, load_sources, sheet_status_counts
from rag_helpers import make_corpus


def rewrite(sheet, mutate):
    with sheet.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    mutate(rows)
    with sheet.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_valid_sheet_loads_downloaded_documents_only(tmp_path):
    sheet = make_corpus(tmp_path)

    docs = load_sources(sheet, tmp_path)

    assert [d.id for d in docs] == ["doc01", "doc02", "doc03"]       # doc04 is only a candidate
    assert docs[0].title == "Scheduling guide"
    assert docs[0].topics == ("test", "demo")
    assert docs[0].path.is_file()


def test_duplicate_id_is_rejected(tmp_path):
    sheet = make_corpus(tmp_path)
    rewrite(sheet, lambda rows: rows[1].update(id="doc01"))

    with pytest.raises(CorpusError, match="duplicate id doc01"):
        load_sources(sheet, tmp_path)


def test_missing_file_is_rejected(tmp_path):
    sheet = make_corpus(tmp_path)
    (tmp_path / "raw" / "doc02.pdf").unlink()

    with pytest.raises(CorpusError, match="doc02"):
        load_sources(sheet, tmp_path)


@pytest.mark.parametrize("licence", ["", "   ", "unclear", "UNCLEAR"])
def test_empty_or_unclear_licence_is_rejected(tmp_path, licence):
    sheet = make_corpus(tmp_path)
    rewrite(sheet, lambda rows: rows[0].update(license_note=licence))

    with pytest.raises(CorpusError, match="licence"):
        load_sources(sheet, tmp_path)


def test_candidate_rows_are_not_checked(tmp_path):
    sheet = make_corpus(tmp_path)          # doc04 is a candidate with no file and no licence: that is fine

    assert "doc04" not in [d.id for d in load_sources(sheet, tmp_path)]


def test_all_problems_are_reported_together(tmp_path):
    sheet = make_corpus(tmp_path)
    (tmp_path / "raw" / "doc01.pdf").unlink()
    rewrite(sheet, lambda rows: rows[2].update(license_note="unclear"))

    with pytest.raises(CorpusError) as exc_info:
        load_sources(sheet, tmp_path)

    assert len(exc_info.value.problems) == 2


def test_missing_column_is_rejected(tmp_path):
    sheet = make_corpus(tmp_path)
    sheet.write_text("id,title\ndoc01,x\n", encoding="utf-8")

    with pytest.raises(CorpusError, match="missing columns"):
        load_sources(sheet, tmp_path)


def test_status_counts_explain_why_nothing_is_loaded(tmp_path):
    sheet = make_corpus(tmp_path)

    assert sheet_status_counts(sheet) == {"downloaded": 3, "candidate": 1}

    rewrite(sheet, lambda rows: [r.update(status="Candidate ") for r in rows])
    assert sheet_status_counts(sheet) == {"candidate": 4}
    assert load_sources(sheet, tmp_path) == []


def test_skip_pages_column_is_read(tmp_path):
    sheet = make_corpus(tmp_path)
    with sheet.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    rows[0]["skip_pages"] = "1-6; 250-260;9"
    with sheet.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]) + [c for c in ["skip_pages"] if c not in rows[0]])
        writer.writeheader()
        writer.writerows([{**r, "skip_pages": r.get("skip_pages", "")} for r in rows])

    docs = load_sources(sheet, tmp_path)

    assert docs[0].skip_pages == ((1, 6), (250, 260), (9, 9))
    assert docs[1].skip_pages == ()


@pytest.mark.parametrize("value", ["abc", "5-2", "0-3", "1-x"])
def test_invalid_skip_pages_is_rejected(tmp_path, value):
    sheet = make_corpus(tmp_path)
    with sheet.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    with sheet.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]) + ["skip_pages"])
        writer.writeheader()
        writer.writerows([{**r, "skip_pages": value if r["id"] == "doc01" else ""} for r in rows])

    with pytest.raises(CorpusError, match="skip_pages"):
        load_sources(sheet, tmp_path)
