"""Tests of scripts/eval_retrieval.py (no Chroma, no network)."""

import csv
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import eval_retrieval as script  # noqa: E402


class FakeStore:
    def __init__(self):
        self.calls = []

    def search(self, query, k):
        self.calls.append((query, k))
        return [SimpleNamespace(chunk_id=f"c{i}", doc_id=f"doc{i}", title=f"Titre accentué {i}", url="", page=10 + i,
                                text="Ligne un\nligne deux " + "x" * 600, score=0.9 - 0.3 * i) for i in range(3)]


def test_builtin_queries_come_first_then_the_variants_of_the_file(tmp_path):
    path = tmp_path / "q.json"
    path.write_text(json.dumps({"site_wide_drop": {"v2": "other text"}}), encoding="utf-8")
    queries = script.load_queries(path)
    assert [q[:2] for q in queries if q[0] == "site_wide_drop"] == [("site_wide_drop", "v1_actuelle"),
                                                                     ("site_wide_drop", "v2")]
    assert len(queries) == len(script.SCENARIOS) + 1
    assert script.load_queries(tmp_path / "missing.json") == script.load_queries(None)


def test_an_unknown_scenario_in_the_file_is_refused(tmp_path):
    path = tmp_path / "q.json"
    path.write_text(json.dumps({"no_such_scenario": {"v": "t"}}), encoding="utf-8")
    with pytest.raises(SystemExit, match="Unknown scenario"):
        script.load_queries(path)


def test_the_table_has_one_row_per_passage_and_opens_correctly_in_excel(tmp_path):
    store = FakeStore()
    rows = script.run_queries(store, [("flat_reading", "v1_actuelle", "query text")], k=3, min_score=0.5)
    assert store.calls == [("query text", 3)]
    assert [(r["rang"], r["score"], r["au_dessus_seuil"]) for r in rows] == [
        (1, "0,900", "oui"), (2, "0,600", "oui"), (3, "0,300", "non")]
    assert "\n" not in rows[0]["extrait"] and len(rows[0]["extrait"]) == 400
    out = tmp_path / "docs" / "r.csv"
    script.write_csv(rows, out)
    raw = out.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")                                   # BOM: Excel shows the accents
    with open(out, encoding="utf-8-sig", newline="") as f:
        table = list(csv.DictReader(f, delimiter=";"))
    assert list(table[0]) == script.COLUMNS and table[0]["document"] == "Titre accentué 0"
    assert table[0]["pertinent"] == ""                                      # left empty for the user


def test_the_summary_computes_the_precision_of_the_marked_rows(tmp_path):
    out = tmp_path / "r.csv"
    rows = script.run_queries(FakeStore(), [("site_wide_drop", "v1_actuelle", "a"), ("site_wide_drop", "v2", "b")],
                              k=3, min_score=0.3)
    for row, mark in zip(rows, ["o", "n", "n", "O", "oui", ""]):
        row["pertinent"] = mark
    script.write_csv(rows, out)
    summary = {r["variante"]: r for r in script.summarize(out)}
    assert (summary["v1_actuelle"]["marked"], summary["v1_actuelle"]["relevant"]) == (3, 1)
    assert summary["v1_actuelle"]["precision"] == pytest.approx(1 / 3)
    assert (summary["v2"]["marked"], summary["v2"]["total"], summary["v2"]["precision"]) == (2, 3, 1.0)


def test_nothing_marked_gives_no_precision(tmp_path):
    out = tmp_path / "r.csv"
    script.write_csv(script.run_queries(FakeStore(), [("flat_reading", "v1_actuelle", "a")], 3, 0.3), out)
    assert script.summarize(out)[0]["precision"] is None
