"""Measure the quality of the search (milestone 4.5)."""

import csv
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class RetrievalQuestion:
    question: str
    expected_doc_id: str | None            # None: the corpus does not answer this question
    expected_pages: tuple[int, int] | None  # inclusive range, None: any page of the document
    kind: str = ""
    language: str = "en"
    also_accept: tuple[tuple[str, tuple[int, int] | None], ...] = ()      # other (doc, pages) that answer it as well

    @property
    def answerable(self) -> bool:
        return self.expected_doc_id is not None

    @property
    def accepted(self) -> list[tuple[str, tuple[int, int] | None]]:
        """Every (document, page range) that counts as a correct answer."""
        return [(self.expected_doc_id, self.expected_pages), *self.also_accept] if self.answerable else []


@dataclass
class Miss:
    question: str
    expected: str
    got: list[str]                          # "doc_id p.page" of the top results
    snippets: list[str] = field(default_factory=list)      # the beginning of those passages, to judge them by eye


@dataclass(frozen=True)
class QuestionResult:
    question: str
    answerable: bool
    rank: int | None                        # rank of the expected passage in the top k, None if absent
    top_score: float
    top_ref: str                            # "doc_id p.page" of the best passage


@dataclass
class RetrievalReport:
    k: int
    n_answerable: int = 0
    hit_at_1: float = 0.0
    hit_at_k: float = 0.0
    mrr: float = 0.0
    misses: list[Miss] = field(default_factory=list)
    answerable_top_scores: list[float] = field(default_factory=list)
    unanswerable_top_scores: list[float] = field(default_factory=list)
    rows: list[QuestionResult] = field(default_factory=list)


def _parse_pages(value: str) -> tuple[int, int] | None:
    value = (value or "").strip()
    if not value:
        return None
    first, _, last = value.partition("-")
    return int(first), int(last or first)


def _parse_also_accept(value: str):
    """'doc08:30-33|doc01:12|doc02' -> (('doc08', (30, 33)), ('doc01', (12, 12)), ('doc02', None))"""
    options = []
    for part in (value or "").split("|"):
        part = part.strip()
        if part:
            doc_id, _, pages = part.partition(":")
            options.append((doc_id.strip(), _parse_pages(pages)))
    return tuple(options)


def load_questions(csv_path) -> list[RetrievalQuestion]:
    """Columns: question, expected_doc_id, expected_pages, kind, language, and optionally also_accept
    ("doc08:30-33|doc01:12": other places that answer the question as well). An empty expected_doc_id
    means the question cannot be answered by the corpus."""
    with Path(csv_path).open(encoding="utf-8-sig", newline="") as f:
        return [RetrievalQuestion(question=r["question"].strip(), expected_doc_id=(r.get("expected_doc_id") or "").strip() or None,
                                  expected_pages=_parse_pages(r.get("expected_pages", "")), kind=(r.get("kind") or "").strip(),
                                  language=(r.get("language") or "en").strip(),
                                  also_accept=_parse_also_accept(r.get("also_accept", "")))
                for r in csv.DictReader(f) if (r.get("question") or "").strip()]


def _is_hit(hit, question: RetrievalQuestion) -> bool:
    return any(hit.doc_id == doc_id and (pages is None or pages[0] <= hit.page <= pages[1])
               for doc_id, pages in question.accepted)


def evaluate_retrieval(store, questions: list[RetrievalQuestion], k: int = 3) -> RetrievalReport:
    """hit@1, hit@k and MRR over the answerable questions. Unanswerable ones only feed the score lists,
    which help to choose the refusal threshold."""
    report = RetrievalReport(k=k)
    first_hits = at_k = reciprocal = 0.0

    for q in questions:
        hits = store.search(q.question, k=k)
        top = hits[0].score if hits else 0.0
        top_ref = f"{hits[0].doc_id} p.{hits[0].page}" if hits else "-"
        if not q.answerable:
            report.unanswerable_top_scores.append(top)
            report.rows.append(QuestionResult(q.question, False, None, top, top_ref))
            continue
        report.n_answerable += 1
        report.answerable_top_scores.append(top)
        rank = next((i for i, h in enumerate(hits, start=1) if _is_hit(h, q)), None)
        report.rows.append(QuestionResult(q.question, True, rank, top, top_ref))
        if rank is None:
            expected = " or ".join(f"{d} p.{pages[0]}-{pages[1]}" if pages else f"{d} (any page)" for d, pages in q.accepted)
            report.misses.append(Miss(q.question, expected, [f"{h.doc_id} p.{h.page}" for h in hits],
                                      [" ".join(h.text.split())[:220] for h in hits]))
            continue
        at_k += 1
        first_hits += rank == 1
        reciprocal += 1 / rank

    if report.n_answerable:
        report.hit_at_1 = first_hits / report.n_answerable
        report.hit_at_k = at_k / report.n_answerable
        report.mrr = reciprocal / report.n_answerable
    return report


def suggest_min_score(report: RetrievalReport) -> float | None:
    """A refusal threshold between the weakest answerable question and the strongest unanswerable one.
    Returns None when the two groups overlap (the threshold cannot separate them)."""
    if not report.answerable_top_scores or not report.unanswerable_top_scores:
        return None
    lowest_answerable, highest_unanswerable = min(report.answerable_top_scores), max(report.unanswerable_top_scores)
    if lowest_answerable <= highest_unanswerable:
        return None
    return round((lowest_answerable + highest_unanswerable) / 2, 3)


def threshold_sweep(report: RetrievalReport, thresholds) -> list[dict]:
    """For each candidate threshold: how many answerable questions would be refused wrongly (the best
    passage scores below the threshold) and how many unanswerable ones would wrongly get an answer."""
    rows = []
    for t in thresholds:
        rows.append({"min_score": round(t, 3),
                     "false_refusals": sum(1 for x in report.answerable_top_scores if x < t),
                     "false_answers": sum(1 for x in report.unanswerable_top_scores if x >= t),
                     "answerable": len(report.answerable_top_scores),
                     "unanswerable": len(report.unanswerable_top_scores)})
    return rows


def format_report(report: RetrievalReport, current_min_score: float | None = None, show_snippets: bool = False) -> str:
    """A readable text report: the three measures, the misses, and the evidence for the threshold."""
    lines = [f"Answerable questions: {report.n_answerable}   (k = {report.k})",
             f"hit@1 = {report.hit_at_1:.0%}   hit@{report.k} = {report.hit_at_k:.0%}   MRR = {report.mrr:.2f}", ""]
    if report.misses:
        lines.append("Questions where the expected passage was NOT found:")
        for m in report.misses:
            lines.append(f"  - {m.question}\n      expected {m.expected}; got {', '.join(m.got) or 'nothing'}")
            if show_snippets:
                for ref, snippet in zip(m.got, m.snippets):
                    lines.append(f"        {ref}: {snippet}")
        lines.append("")

    def spread(values):
        return "none" if not values else f"min {min(values):.2f}  median {sorted(values)[len(values) // 2]:.2f}  max {max(values):.2f}"

    lines += ["Best score per question:",
              f"  answerable   : {spread(report.answerable_top_scores)}",
              f"  unanswerable : {spread(report.unanswerable_top_scores)}", ""]
    lines.append("Threshold evidence (false refusal = a question the corpus answers but the service would refuse;")
    lines.append("false answer = a question the corpus cannot answer but the service would answer):")
    lines.append("  min_score | false refusals | false answers")
    for row in threshold_sweep(report, [x / 100 for x in range(10, 71, 5)]):
        marker = "  <- current" if current_min_score is not None and abs(row["min_score"] - current_min_score) < 1e-9 else ""
        lines.append(f"     {row['min_score']:.2f}   | {row['false_refusals']:>3} / {row['answerable']:<3}     | "
                     f"{row['false_answers']:>3} / {row['unanswerable']:<3}{marker}")
    suggestion = suggest_min_score(report)
    lines.append("")
    lines.append(f"Suggested min_score: {suggestion}" if suggestion is not None else
                 "No threshold separates the two groups cleanly: look at the questions in the misses and at the "
                 "unanswerable ones with a high score.")
    return "\n".join(lines)
