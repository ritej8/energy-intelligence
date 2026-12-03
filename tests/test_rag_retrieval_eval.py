import csv
import pytest

from backend.rag.retrieval_eval import (RetrievalQuestion, evaluate_retrieval, format_report, load_questions,
                                        suggest_min_score, threshold_sweep)
from rag_helpers import build_store


# ------------------------------------------------------------------ evaluation of the search

def test_expected_document_at_rank_one_counts_for_hit_at_1(tmp_path):
    store, _, _ = build_store(tmp_path)
    questions = [RetrievalQuestion("Check the electrical supply logs for power cuts at the site", "doc03", None)]

    report = evaluate_retrieval(store, questions, k=3)

    assert (report.n_answerable, report.hit_at_1, report.hit_at_k, report.mrr) == (1, 1.0, 1.0, 1.0)
    assert report.misses == []


def test_expected_page_range_is_checked(tmp_path):
    store, _, _ = build_store(tmp_path)
    right = RetrievalQuestion("heating and ventilation schedule night setback", "doc01", (1, 1))
    wrong = RetrievalQuestion("heating and ventilation schedule night setback", "doc01", (2, 2))

    assert evaluate_retrieval(store, [right], k=3).hit_at_k == 1.0
    assert evaluate_retrieval(store, [wrong], k=1).hit_at_k == 0.0


def test_a_document_found_below_rank_one_gives_hit_at_k_but_not_hit_at_1(tmp_path):
    store, _, _ = build_store(tmp_path)
    # doc02 and doc01 both talk about meters: the question is built so that doc01 is second at best
    question = RetrievalQuestion("verify that the meter communicates and readings are not frozen", "doc01", None)

    report = evaluate_retrieval(store, [question], k=3)

    assert report.hit_at_k == 1.0
    assert report.mrr <= 1.0


def test_a_miss_is_listed_with_what_came_back(tmp_path):
    store, _, _ = build_store(tmp_path)
    # the best passages for this question are about meters (doc01, doc02), not about the power supply (doc03)
    question = RetrievalQuestion("verify that the meter communicates and readings are not frozen", "doc03", None)

    report = evaluate_retrieval(store, [question], k=1)

    assert report.hit_at_k == 0.0
    assert len(report.misses) == 1
    assert report.misses[0].expected.startswith("doc03")
    assert report.misses[0].got and not report.misses[0].got[0].startswith("doc03")


def test_unanswerable_questions_are_not_counted_in_hit_rates(tmp_path):
    store, _, _ = build_store(tmp_path)
    questions = [RetrievalQuestion("Check the electrical supply logs for power cuts", "doc03", None),
                 RetrievalQuestion("recipe for chocolate cake", None, None)]

    report = evaluate_retrieval(store, questions, k=3)

    assert report.n_answerable == 1 and report.hit_at_k == 1.0
    assert len(report.unanswerable_top_scores) == 1


def test_mrr_is_computed_by_hand_on_a_fake_store():
    class Hit:
        def __init__(self, doc_id, page=1, score=0.5):
            self.doc_id, self.page, self.score, self.text = doc_id, page, score, f"text of {doc_id}"

    class FakeStore:
        ranking = {"q1": ["a", "b", "c"], "q2": ["x", "a", "b"], "q3": ["x", "y", "z"]}

        def search(self, question, k=3):
            return [Hit(d) for d in self.ranking[question][:k]]

    questions = [RetrievalQuestion("q1", "a", None), RetrievalQuestion("q2", "a", None), RetrievalQuestion("q3", "a", None)]

    report = evaluate_retrieval(FakeStore(), questions, k=3)

    assert report.hit_at_1 == pytest.approx(1 / 3)
    assert report.hit_at_k == pytest.approx(2 / 3)
    assert report.mrr == pytest.approx((1 + 1 / 2 + 0) / 3)


def test_suggested_threshold_separates_the_two_groups():
    from backend.rag.retrieval_eval import RetrievalReport

    separable = RetrievalReport(k=3, answerable_top_scores=[0.6, 0.7, 0.9], unanswerable_top_scores=[0.1, 0.3])
    overlapping = RetrievalReport(k=3, answerable_top_scores=[0.2, 0.7], unanswerable_top_scores=[0.3])

    assert suggest_min_score(separable) == pytest.approx(0.45)
    assert suggest_min_score(overlapping) is None
    assert suggest_min_score(RetrievalReport(k=3)) is None


def test_questions_are_loaded_from_csv(tmp_path):
    path = tmp_path / "q.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["question", "expected_doc_id", "expected_pages", "kind", "language"])
        writer.writerow(["What to check at night?", "doc01", "3-5", "knowledge", "en"])
        writer.writerow(["Single page?", "doc02", "7", "knowledge", "en"])
        writer.writerow(["Not in the corpus", "", "", "unanswerable", "en"])

    questions = load_questions(path)

    assert [q.expected_pages for q in questions] == [(3, 5), (7, 7), None]
    assert [q.answerable for q in questions] == [True, True, False]



def test_each_question_gets_a_row_with_its_rank_and_best_passage(tmp_path):
    store, _, _ = build_store(tmp_path)
    questions = [RetrievalQuestion("Check the electrical supply logs for power cuts", "doc03", None),
                 RetrievalQuestion("recipe for chocolate cake", None, None)]

    report = evaluate_retrieval(store, questions, k=3)

    answerable, unanswerable = report.rows
    assert answerable.answerable and answerable.rank == 1 and answerable.top_ref.startswith("doc03")
    assert not unanswerable.answerable and unanswerable.rank is None and unanswerable.top_score < 0.2


def test_threshold_sweep_counts_false_refusals_and_false_answers():
    from backend.rag.retrieval_eval import RetrievalReport

    report = RetrievalReport(k=3, answerable_top_scores=[0.3, 0.5, 0.7, 0.9], unanswerable_top_scores=[0.1, 0.35])

    rows = {r["min_score"]: r for r in threshold_sweep(report, [0.2, 0.4, 0.8])}

    assert (rows[0.2]["false_refusals"], rows[0.2]["false_answers"]) == (0, 1)
    assert (rows[0.4]["false_refusals"], rows[0.4]["false_answers"]) == (1, 0)
    assert (rows[0.8]["false_refusals"], rows[0.8]["false_answers"]) == (3, 0)
    assert rows[0.4]["answerable"] == 4 and rows[0.4]["unanswerable"] == 2


def test_the_printable_report_shows_measures_misses_and_the_threshold_table(tmp_path):
    store, _, _ = build_store(tmp_path)
    questions = [RetrievalQuestion("Check the electrical supply logs for power cuts", "doc03", None),
                 RetrievalQuestion("verify that the meter communicates and readings are not frozen", "doc03", None),
                 RetrievalQuestion("recipe for chocolate cake", None, None)]

    text = format_report(evaluate_retrieval(store, questions, k=1), current_min_score=0.3)

    for expected in ("hit@1", "MRR", "NOT found", "false refusals", "false answers", "<- current", "Suggested min_score"):
        assert expected in text


def test_other_accepted_places_count_as_correct():
    class Hit:
        def __init__(self, doc_id, page):
            self.doc_id, self.page, self.score, self.text = doc_id, page, 0.5, "text"

    class FakeStore:
        def search(self, question, k=3):
            return [Hit("doc08", 31), Hit("doc03", 1)][:k]

    strict = RetrievalQuestion("q", "doc01", (12, 12))
    lenient = RetrievalQuestion("q", "doc01", (12, 12), also_accept=(("doc08", (30, 33)),))
    any_page = RetrievalQuestion("q", "doc01", (12, 12), also_accept=(("doc03", None),))

    assert evaluate_retrieval(FakeStore(), [strict], k=2).hit_at_k == 0.0
    assert evaluate_retrieval(FakeStore(), [lenient], k=2).hit_at_1 == 1.0
    assert evaluate_retrieval(FakeStore(), [any_page], k=2).hit_at_k == 1.0
    assert evaluate_retrieval(FakeStore(), [any_page], k=2).hit_at_1 == 0.0


def test_also_accept_is_read_from_the_csv(tmp_path):
    path = tmp_path / "q.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["question", "expected_doc_id", "expected_pages", "kind", "language", "also_accept"])
        writer.writerow(["Frozen meter?", "doc01", "12", "knowledge", "en", "doc08:30-33|doc02"])
        writer.writerow(["No alternatives", "doc03", "1", "knowledge", "en", ""])

    first, second = load_questions(path)

    assert first.also_accept == (("doc08", (30, 33)), ("doc02", None))
    assert first.accepted == [("doc01", (12, 12)), ("doc08", (30, 33)), ("doc02", None)]
    assert second.also_accept == ()


def test_misses_keep_the_start_of_what_was_found_instead(tmp_path):
    store, _, _ = build_store(tmp_path)
    question = RetrievalQuestion("verify that the meter communicates and readings are not frozen", "doc03", None)

    report = evaluate_retrieval(store, [question], k=2)
    detailed = format_report(report, show_snippets=True)
    plain = format_report(report)

    assert len(report.misses[0].snippets) == 2 and all(report.misses[0].snippets)
    assert report.misses[0].snippets[0][:40] in detailed
    assert report.misses[0].snippets[0][:40] not in plain
