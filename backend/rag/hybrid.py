"""Hybrid search: meaning (vectors) + exact words (BM25), merged by reciprocal rank fusion.

Why: a vector search can miss a passage that uses the right technical words but a different phrasing, and
a word search misses paraphrases. Using both, and merging the two rankings, is usually more robust.
The score of each returned passage stays its COSINE score, so the refusal threshold keeps the same meaning.
"""

import math
import re
from collections import Counter, defaultdict

from backend.rag.store import Hit

STOPWORDS = frozenset(
    "a an and are as at be been by for from has have how if in into is it its of on or that the this these those "
    "to was were what when where which who why will with would should could can may might not no do does did "
    "than then there their they them we you your about over under between during after before also such other "
    "more most any all each both either many much same".split())
SUFFIXES = ("ations", "ation", "ings", "ing", "edly", "ies", "ed", "es", "s")


def stem(word: str) -> str:
    """A very small stemmer: meters/meter, readings/reading, operations/operation end up equal."""
    for suffix in SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)] + ("y" if suffix == "ies" else "")
    return word


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [stem(w) for w in words if len(w) > 2 and w not in STOPWORDS and not w.isdigit()]


class Bm25Index:
    """BM25 over a set of texts: a word that is rare in the corpus weighs more than a common one."""

    def __init__(self, texts: dict[str, str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self._lengths: dict[str, int] = {}
        self._postings: dict[str, list[tuple[str, int]]] = defaultdict(list)
        for chunk_id, text in texts.items():
            tokens = tokenize(text)
            self._lengths[chunk_id] = len(tokens)
            for term, count in Counter(tokens).items():
                self._postings[term].append((chunk_id, count))
        self._n = len(texts)
        self._avg = (sum(self._lengths.values()) / self._n) if self._n else 0.0

    def search(self, query: str, n: int = 50) -> list[tuple[str, float]]:
        scores: dict[str, float] = defaultdict(float)
        for term in set(tokenize(query)):
            postings = self._postings.get(term)
            if not postings:
                continue
            idf = math.log(1 + (self._n - len(postings) + 0.5) / (len(postings) + 0.5))
            for chunk_id, tf in postings:
                norm = tf + self.k1 * (1 - self.b + self.b * self._lengths[chunk_id] / (self._avg or 1.0))
                scores[chunk_id] += idf * tf * (self.k1 + 1) / norm
        return sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:n]


def rrf_fuse(rankings: list[list[str]], weights: list[float] | None = None, k: int = 60) -> list[tuple[str, float]]:
    """Reciprocal rank fusion: an item scores the sum of weight / (k + rank) over the rankings that contain it."""
    weights = weights or [1.0] * len(rankings)
    fused: dict[str, float] = defaultdict(float)
    for ranking, weight in zip(rankings, weights):
        for rank, item in enumerate(ranking, start=1):
            fused[item] += weight / (k + rank)
    return sorted(fused.items(), key=lambda item: (-item[1], item[0]))


class HybridSearcher:
    """Same `search(query, k, doc_ids)` interface as VectorStore, so RetrievalService can use either."""

    def __init__(self, store, n_vector: int = 50, n_keyword: int = 50, rrf_k: int = 60,
                 vector_weight: float = 1.0, keyword_weight: float = 1.0):
        self._store = store
        self._chunks = {c.chunk_id: c for c in store.all_chunks()}
        self._bm25 = Bm25Index({cid: c.text for cid, c in self._chunks.items()})
        self.n_vector, self.n_keyword, self.rrf_k = n_vector, n_keyword, rrf_k
        self.weights = [vector_weight, keyword_weight]

    def search(self, query: str, k: int = 4, doc_ids: list[str] | None = None) -> list[Hit]:
        if k <= 0 or not self._chunks:
            return []
        vector_hits = self._store.search(query, k=self.n_vector, doc_ids=doc_ids)
        keyword = [cid for cid, _ in self._bm25.search(query, self.n_keyword * 4)
                   if doc_ids is None or self._chunks[cid].doc_id in doc_ids][:self.n_keyword]

        fused = rrf_fuse([[h.chunk_id for h in vector_hits], keyword], self.weights, self.rrf_k)
        top = [cid for cid, _ in fused[:k]]

        cosine = {h.chunk_id: h.score for h in vector_hits}
        cosine.update(self._store.score_chunks(query, [cid for cid in top if cid not in cosine]))
        return [Hit(chunk_id=cid, doc_id=self._chunks[cid].doc_id, title=self._chunks[cid].title, url=self._chunks[cid].url,
                    page=self._chunks[cid].page, text=self._chunks[cid].text, score=cosine.get(cid, 0.0)) for cid in top]
