"""Embeddings for vector retrieval.

The default embedder is a deterministic local hashing embedder. It maps tokens
into a fixed-dimension vector with signed feature hashing and L2 normalisation.
This needs no model download and no API, so the vector retrieval path runs fully
offline and reproducibly.

Honest scope: a hashing embedder captures lexical overlap, not deep semantics.
It exists to demonstrate the vector retrieval pipeline (embed, index, cosine
search) behind a clean interface. To get true semantic search, implement the same
`Embedder` interface with sentence-transformers or a provider embedding API. The
`VectorRetriever` does not care which embedder it is given.
"""

from __future__ import annotations

import hashlib
import math
from typing import Protocol, runtime_checkable

from .indexer import tokenize


@runtime_checkable
class Embedder(Protocol):
    """Anything that turns text into a fixed-length float vector."""

    dim: int

    def embed(self, text: str) -> list[float]:
        ...


def _stable_hash(token: str) -> int:
    """A process-stable hash. Python's builtin hash is randomised per run."""

    return int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)


class HashingEmbedder:
    """Signed feature-hashing embedder. Deterministic and offline."""

    def __init__(self, dim: int = 512) -> None:
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in tokenize(text):
            h = _stable_hash(token)
            index = h % self.dim
            sign = 1.0 if (h >> 8) % 2 == 0 else -1.0
            vec[index] += sign
        return _l2_normalize(vec)


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]
