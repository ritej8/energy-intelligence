"""Access to the vector store. Optional: if it is missing or broken, explanations are still produced without sources."""

import json
from dataclasses import dataclass
from pathlib import Path

from backend.app.core.config import ROOT, Settings
from backend.llm.prompts_rag import LABELS, ReferencePassage


class RagUnavailable(Exception):
    """The vector store cannot be used right now. `code` is a stable public reason; the message is for the logs."""

    def __init__(self, message: str, code: str = "unavailable"):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Passage:
    label: str
    chunk_id: str
    doc_id: str
    title: str
    url: str | None
    page: int            # page number in the PDF file, from 1
    score: float         # 1 - cosine distance; not a probability
    text: str

    def for_prompt(self) -> ReferencePassage:
        return ReferencePassage(label=self.label, title=self.title, page=self.page, text=self.text)


@dataclass(frozen=True)
class Retrieval:
    passages: list[Passage]
    note: str | None = None       # why there is nothing to cite, when that is the case


class RagGateway:
    def __init__(self, settings: Settings, store_factory=None):
        self._settings = settings
        self._store_factory = store_factory      # tests inject a fake store here
        self._store = None
        self._config: dict | None = None

    # -- configuration and store, opened on first use ---------------------------------------------
    def _load_config(self) -> dict:
        if self._config is None:
            path = Path(self._settings.rag_config_path)
            if not path.exists():
                raise RagUnavailable(f"configuration file not found ({path.name})", "config_missing")
            self._config = json.loads(path.read_text(encoding="utf-8"))
        return self._config

    def _open(self):
        if self._store is not None:
            return self._store
        if not self._settings.rag_enabled:
            raise RagUnavailable("disabled (RAG_ENABLED=false)", "disabled")
        config = self._load_config()
        if self._store_factory is not None:
            self._store = self._store_factory(config)
            return self._store
        store_path = ROOT / config["store_path"]
        if not store_path.exists():
            raise RagUnavailable("vector store folder not found", "store_missing")
        try:
            from backend.rag.embeddings import HashEmbedder, default_embedder
            from backend.rag.store import VectorStore
            embedder = HashEmbedder() if config.get("embedder") == "hash" else default_embedder()
            self._store = VectorStore(store_path, embedder, config["collection"])
        except ImportError:
            raise RagUnavailable("chromadb is not installed", "chromadb_missing") from None
        except Exception as exc:
            raise RagUnavailable(f"cannot open the vector store ({type(exc).__name__})", "open_failed") from None
        return self._store

    def status(self) -> tuple[str, str | None]:
        """('ok' | 'error' | 'not_configured', public code, or the number of chunks when ok)"""
        if not self._settings.rag_enabled:
            return "not_configured", "disabled"
        try:
            store = self._open()
            return "ok", f"{store.count()} chunks"
        except RagUnavailable as exc:
            not_configured = exc.code in ("disabled", "config_missing", "store_missing", "chromadb_missing")
            return ("not_configured" if not_configured else "error"), exc.code
        except Exception:
            return "error", "unexpected_error"

    # -- search -----------------------------------------------------------------------------------
    def retrieve(self, query: str) -> Retrieval:
        """Passages above the relevance threshold, within the context budget, labelled A, B, C..."""
        store = self._open()
        config = self._load_config()
        try:
            hits = store.search(query, k=int(config.get("k", 4)))
        except Exception as exc:
            raise RagUnavailable(f"search failed ({type(exc).__name__})", "search_failed") from None
        min_score = float(config.get("min_score", 0.0))
        budget = int(config.get("max_context_chars", 6000))
        passages: list[Passage] = []
        for hit in hits:
            if hit.score < min_score or len(passages) >= len(LABELS) or budget <= 0:
                continue
            text = hit.text[:budget]
            budget -= len(text)
            passages.append(Passage(label=LABELS[len(passages)], chunk_id=hit.chunk_id, doc_id=hit.doc_id,
                                    title=hit.title, url=hit.url or None, page=int(hit.page), score=float(hit.score),
                                    text=text))
        if not passages:
            return Retrieval([], f"No passage reached the relevance threshold (min_score = {min_score}).")
        return Retrieval(passages)
