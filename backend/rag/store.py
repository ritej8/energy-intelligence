"""Vector store on top of Chroma."""

from dataclasses import dataclass

import chromadb
import numpy as np

from backend.rag.chunker import Chunk
from backend.rag.corpus import SourceDoc
from backend.rag.embeddings import embedder_name


class VectorStoreError(Exception):
    """Problem with the vector store (for example, opened with another embedding model)."""


@dataclass(frozen=True)
class Hit:
    chunk_id: str
    doc_id: str
    title: str
    url: str
    page: int
    text: str
    score: float           # 1 - cosine distance: 1 means identical, 0 means unrelated


@dataclass(frozen=True)
class StoredChunk:
    chunk_id: str
    doc_id: str
    title: str
    url: str
    page: int
    text: str


class VectorStore:
    """Passages and their vectors. Two different embedding models must never share a store."""

    def __init__(self, path, embedding_function, collection: str = "energyguard"):
        self._name = embedder_name(embedding_function)
        self._embedding_function = embedding_function
        client = chromadb.PersistentClient(path=str(path))
        try:
            existing = {c if isinstance(c, str) else c.name for c in client.list_collections()}
            if collection in existing:
                self._collection = client.get_collection(collection, embedding_function=embedding_function)
                stored = (self._collection.metadata or {}).get("embedder")
                if stored != self._name:
                    raise VectorStoreError(
                        f"this store was built with the embedding model '{stored}', not '{self._name}'. "
                        "Delete the store folder and run the ingestion again.")
            else:
                self._collection = client.create_collection(
                    collection, embedding_function=embedding_function,
                    metadata={"hnsw:space": "cosine", "embedder": self._name})
        except VectorStoreError:
            raise
        except Exception as exc:                                   # Chroma raises its own errors on a mismatch
            if "embedding function" in str(exc).lower():
                raise VectorStoreError(
                    "this store was built with another embedding model. "
                    "Delete the store folder and run the ingestion again.") from None
            raise VectorStoreError(f"cannot open the vector store ({type(exc).__name__}): {exc}") from None

    def upsert_chunks(self, chunks: list[Chunk], docs_by_id: dict[str, SourceDoc]) -> None:
        """Add or replace chunks. Same chunk ids never create duplicates."""
        if not chunks:
            return
        self._collection.upsert(
            ids=[c.chunk_id for c in chunks],
            documents=[c.text for c in chunks],
            metadatas=[{"doc_id": c.doc_id, "title": docs_by_id[c.doc_id].title, "url": docs_by_id[c.doc_id].url,
                        "page": c.page, "chunk_index": c.index} for c in chunks])

    def delete_doc(self, doc_id: str) -> None:
        self._collection.delete(where={"doc_id": doc_id})

    def doc_ids(self) -> set[str]:
        data = self._collection.get(include=["metadatas"])
        return {m["doc_id"] for m in data["metadatas"]}

    def count(self) -> int:
        return self._collection.count()

    def search(self, query: str, k: int = 4, doc_ids: list[str] | None = None) -> list[Hit]:
        """The k passages closest to the query, best first."""
        total = self.count()
        if total == 0 or k <= 0:
            return []
        where = None
        if doc_ids:
            where = {"doc_id": doc_ids[0]} if len(doc_ids) == 1 else {"doc_id": {"$in": list(doc_ids)}}
        result = self._collection.query(query_texts=[query], n_results=min(k, total), where=where,
                                        include=["documents", "metadatas", "distances"])
        hits = []
        for chunk_id, text, meta, distance in zip(result["ids"][0], result["documents"][0],
                                                  result["metadatas"][0], result["distances"][0]):
            hits.append(Hit(chunk_id=chunk_id, doc_id=meta["doc_id"], title=meta["title"], url=meta["url"],
                            page=int(meta["page"]), text=text, score=round(1.0 - float(distance), 6)))
        return sorted(hits, key=lambda h: h.score, reverse=True)

    def all_chunks(self, page_size: int = 500):
        """Every stored chunk, a page at a time (used to build the keyword index of the hybrid search)."""
        offset = 0
        while True:
            data = self._collection.get(limit=page_size, offset=offset, include=["documents", "metadatas"])
            for chunk_id, text, meta in zip(data["ids"], data["documents"], data["metadatas"]):
                yield StoredChunk(chunk_id=chunk_id, doc_id=meta["doc_id"], title=meta["title"], url=meta["url"],
                                  page=int(meta["page"]), text=text)
            if len(data["ids"]) < page_size:
                return
            offset += page_size

    def score_chunks(self, query: str, chunk_ids: list[str]) -> dict[str, float]:
        """Cosine similarity between the query and the given chunks (same scale as `Hit.score`)."""
        if not chunk_ids:
            return {}
        q = np.asarray(self._embedding_function([query])[0], dtype=float)
        data = self._collection.get(ids=list(chunk_ids), include=["embeddings"])
        scores = {}
        for chunk_id, vector in zip(data["ids"], data["embeddings"]):
            v = np.asarray(vector, dtype=float)
            denominator = float(np.linalg.norm(q) * np.linalg.norm(v))
            scores[chunk_id] = round(float(q @ v) / denominator, 6) if denominator else 0.0
        return scores
