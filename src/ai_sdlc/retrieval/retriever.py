"""Retrievers that tie file loading and indexing together.

Two interchangeable retrievers implement the same `Retriever` interface:

- RepositoryRetriever: pure-Python TF-IDF lexical ranking. Offline, no extra deps.
- VectorRetriever: embeds chunks and ranks by cosine similarity, with an optional
  FAISS backend. Offline by default through the local hashing embedder.

`build_retriever` selects one from settings. The agents depend only on the
`retrieve` and `file_count` surface, so the choice is transparent to them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from ..models import RetrievedChunk
from .embeddings import Embedder, HashingEmbedder
from .file_loader import load_repo_files
from .indexer import TfidfIndex, chunk_text
from .vector_store import VectorStore


@runtime_checkable
class Retriever(Protocol):
    kind: str

    @property
    def file_count(self) -> int:
        ...

    def retrieve(self, query: str, top_k: int = 6, snippet_chars: int = 600) -> list[RetrievedChunk]:
        ...


class RepositoryRetriever:
    """Builds a local TF-IDF index over a repo and answers context queries."""

    kind = "tfidf"

    def __init__(self, repo_path: str | Path) -> None:
        self.repo_path = Path(repo_path)
        self.files = load_repo_files(repo_path)
        self.index = TfidfIndex.build(self.files)
        self.backend = "tfidf"

    @property
    def file_count(self) -> int:
        return len(self.files)

    def retrieve(self, query: str, top_k: int = 6, snippet_chars: int = 600) -> list[RetrievedChunk]:
        results = self.index.search(query, top_k=top_k)
        chunks: list[RetrievedChunk] = []
        for chunk, score in results:
            chunks.append(RetrievedChunk(path=chunk.path, score=score, text=_snippet(chunk.text, snippet_chars)))
        return chunks


class VectorRetriever:
    """Embeds repo chunks and ranks by cosine similarity (optional FAISS backend)."""

    kind = "vector"

    def __init__(self, repo_path: str | Path, embedder: Embedder | None = None) -> None:
        self.repo_path = Path(repo_path)
        self.files = load_repo_files(repo_path)
        self.embedder = embedder or HashingEmbedder()

        self._chunks: list[tuple[str, str]] = []  # (path, text)
        vectors: list[list[float]] = []
        for repo_file in self.files:
            for piece in chunk_text(repo_file.text):
                self._chunks.append((repo_file.path, piece))
                vectors.append(self.embedder.embed(piece))
        self.store = VectorStore.build(vectors)
        self.backend = f"vector:{self.store.backend}"

    @property
    def file_count(self) -> int:
        return len(self.files)

    def retrieve(self, query: str, top_k: int = 6, snippet_chars: int = 600) -> list[RetrievedChunk]:
        query_vec = self.embedder.embed(query)
        results = self.store.search(query_vec, top_k=top_k)
        chunks: list[RetrievedChunk] = []
        for idx, score in results:
            path, text = self._chunks[idx]
            chunks.append(RetrievedChunk(path=path, score=float(score), text=_snippet(text, snippet_chars)))
        return chunks


def build_retriever(repo_path: str | Path, kind: str = "tfidf") -> Retriever:
    if (kind or "tfidf").lower() == "vector":
        return VectorRetriever(repo_path)
    return RepositoryRetriever(repo_path)


def _snippet(text: str, snippet_chars: int) -> str:
    snippet = text.strip()
    if len(snippet) > snippet_chars:
        snippet = snippet[:snippet_chars].rstrip() + " ..."
    return snippet
