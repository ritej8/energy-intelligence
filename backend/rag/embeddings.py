"""Embedding functions: the real one for use, a deterministic one for tests and offline demos."""

import hashlib
import re

import numpy as np
from chromadb import EmbeddingFunction


class HashEmbedder(EmbeddingFunction):
    """Bag-of-words vectors made by hashing words. No download, deterministic.

    It does not understand meaning (two texts are close only if they share words), but it is enough
    to test the whole retrieval machinery, and to run a demo offline.
    """

    DIM = 512

    def __init__(self):
        pass

    def __call__(self, input):
        vectors = []
        for text in input:
            v = np.zeros(self.DIM, dtype=np.float32)
            for word in re.findall(r"[a-zà-ÿ0-9]+", text.lower()):
                if len(word) > 2:
                    v[int(hashlib.md5(word.encode()).hexdigest(), 16) % self.DIM] += 1.0
            norm = np.linalg.norm(v)
            vectors.append(v / norm if norm else v)
        return vectors

    @staticmethod
    def name() -> str:
        return "hash-embedder-v1"

    def get_config(self) -> dict:
        return {}

    @staticmethod
    def build_from_config(config):
        return HashEmbedder()


def default_embedder():
    """Chroma's default small local model. It downloads the model the first time it is used."""
    from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

    return DefaultEmbeddingFunction()


def embedder_name(embedding_function) -> str:
    name = getattr(embedding_function, "name", None)
    return name() if callable(name) else type(embedding_function).__name__
