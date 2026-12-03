"""Retrieval service (milestone 4.5): a question in, a small set of relevant, referenced passages out.

It does five things, in this order:
1. receives a technical question;
2. asks the vector store for the closest passages;
3. keeps only those whose relevance score reaches `min_score`;
4. keeps the context small (at most `k` passages, `max_per_page` per page, `max_context_chars` in total);
5. keeps the references (document, page, link, score) of every passage it returns;
and it says clearly when nothing is relevant enough (`insufficient`), so the caller does not have to guess.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from backend.rag.store import Hit

EXCERPT_CHARS = 300


@dataclass(frozen=True)
class RetrievalConfig:
    k: int = 4                         # maximum number of passages returned
    min_score: float = 0.3             # relevance threshold, to be CHOSEN with scripts/evaluate_retrieval.py
    max_context_chars: int = 6000      # total size of the returned passages
    max_per_page: int = 2              # at most this many passages from one page of one document
    candidates: int = 12               # how many passages are fetched before filtering

    def __post_init__(self):
        if self.k < 1:
            raise ValueError("k must be at least 1")
        if not 0.0 <= self.min_score <= 1.0:
            raise ValueError("min_score must be between 0 and 1")
        if self.candidates < self.k:
            raise ValueError("candidates must be at least k")
        if self.max_context_chars < 500:
            raise ValueError("max_context_chars must be at least 500")
        if self.max_per_page < 1:
            raise ValueError("max_per_page must be at least 1")

    @classmethod
    def from_json(cls, path) -> "RetrievalConfig":
        """Read the retrieval keys of config/rag.json (the other keys are ignored)."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        keys = ("k", "min_score", "max_context_chars", "max_per_page", "candidates")
        return cls(**{key: data[key] for key in keys if key in data})


@dataclass(frozen=True)
class Passage:
    id: str            # "S1", "S2"...: the only name the LLM will be allowed to cite
    hit: Hit


@dataclass(frozen=True)
class SourceRef:
    passage_id: str
    doc_id: str
    title: str
    url: str
    page: int          # page of the PDF file (starting at 1)
    score: float
    excerpt: str


@dataclass
class RetrievalResult:
    query: str
    passages: list[Passage] = field(default_factory=list)
    insufficient: bool = False
    reason: str | None = None          # "no_results", "below_threshold" or "context_budget_too_small"
    best_score: float | None = None    # the best score found, even when it was too low
    rejected_below_threshold: int = 0
    rejected_by_limits: int = 0        # relevant passages left out by k, max_per_page or the size budget
    context_chars: int = 0

    @property
    def references(self) -> list[SourceRef]:
        return [SourceRef(passage_id=p.id, doc_id=p.hit.doc_id, title=p.hit.title, url=p.hit.url, page=p.hit.page,
                          score=p.hit.score,
                          excerpt=p.hit.text if len(p.hit.text) <= EXCERPT_CHARS else p.hit.text[:EXCERPT_CHARS].rstrip() + "...")
                for p in self.passages]


class RetrievalService:
    def __init__(self, store, config: RetrievalConfig | None = None):
        self._store = store
        self.config = config or RetrievalConfig()

    def retrieve(self, query: str) -> RetrievalResult:
        """`store` may be a VectorStore or a HybridSearcher: the order it returns is kept, the threshold
        is applied to each passage's cosine score."""
        query = (query or "").strip()
        if not query:
            raise ValueError("the question is empty")
        cfg = self.config

        hits = list(self._store.search(query, k=cfg.candidates))          # best first, in the order chosen by the store
        result = RetrievalResult(query=query, best_score=max((h.score for h in hits), default=None))
        if not hits:
            result.insufficient, result.reason = True, "no_results"
            return result

        relevant = [h for h in hits if h.score >= cfg.min_score]
        result.rejected_below_threshold = len(hits) - len(relevant)
        if not relevant:
            result.insufficient, result.reason = True, "below_threshold"
            return result

        per_page: dict[tuple[str, int], int] = {}
        chosen: list[Hit] = []
        for hit in relevant:
            key = (hit.doc_id, hit.page)
            too_many = len(chosen) >= cfg.k or per_page.get(key, 0) >= cfg.max_per_page
            too_big = result.context_chars + len(hit.text) > cfg.max_context_chars
            if too_many or too_big:
                result.rejected_by_limits += 1
                continue
            chosen.append(hit)
            per_page[key] = per_page.get(key, 0) + 1
            result.context_chars += len(hit.text)

        if not chosen:
            result.insufficient, result.reason = True, "context_budget_too_small"
            return result
        result.passages = [Passage(id=f"S{i}", hit=h) for i, h in enumerate(chosen, start=1)]
        return result
