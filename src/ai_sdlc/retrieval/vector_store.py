"""Vector store with an optional FAISS backend.

If `faiss` and `numpy` are installed, search runs on a FAISS inner-product index.
Otherwise it falls back to a pure-Python cosine search. Vectors are L2 normalised
by the embedder, so inner product equals cosine similarity in both backends.

This keeps FAISS genuinely integrated behind the interface while never making it
a hard dependency: the offline default works with no extra install.
"""

from __future__ import annotations


def _faiss_available() -> bool:
    try:
        import faiss  # type: ignore  # noqa: F401
        import numpy  # type: ignore  # noqa: F401

        return True
    except ImportError:
        return False


class VectorStore:
    """An index over normalised vectors. Backend is FAISS when available."""

    def __init__(self, backend: str) -> None:
        self.backend = backend
        self._vectors: list[list[float]] = []
        self._faiss_index = None

    @classmethod
    def build(cls, vectors: list[list[float]]) -> "VectorStore":
        if _faiss_available() and vectors:
            return cls._build_faiss(vectors)
        store = cls(backend="python")
        store._vectors = vectors
        return store

    @classmethod
    def _build_faiss(cls, vectors: list[list[float]]) -> "VectorStore":
        import faiss  # type: ignore
        import numpy as np  # type: ignore

        store = cls(backend="faiss")
        matrix = np.array(vectors, dtype="float32")
        index = faiss.IndexFlatIP(matrix.shape[1])
        index.add(matrix)
        store._faiss_index = index
        store._vectors = vectors
        return store

    def search(self, query_vec: list[float], top_k: int) -> list[tuple[int, float]]:
        if not self._vectors:
            return []
        if self.backend == "faiss":
            return self._search_faiss(query_vec, top_k)
        return self._search_python(query_vec, top_k)

    def _search_faiss(self, query_vec: list[float], top_k: int) -> list[tuple[int, float]]:
        import numpy as np  # type: ignore

        query = np.array([query_vec], dtype="float32")
        scores, indices = self._faiss_index.search(query, min(top_k, len(self._vectors)))
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx >= 0:
                results.append((int(idx), float(score)))
        return results

    def _search_python(self, query_vec: list[float], top_k: int) -> list[tuple[int, float]]:
        scored = []
        for idx, vec in enumerate(self._vectors):
            # Vectors are normalised, so the dot product is the cosine similarity.
            score = sum(a * b for a, b in zip(query_vec, vec))
            if score > 0:
                scored.append((idx, score))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:top_k]
