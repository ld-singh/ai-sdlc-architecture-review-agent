"""Chunking and a pure-Python TF-IDF index.

This keeps installation simple: no numpy, no FAISS required. FAISS can be added
later behind the same interface if vector search becomes worthwhile. For the MVP
corpus size, lexical TF-IDF scoring is fast and good enough to surface the files
that influenced a decision.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

from .file_loader import RepoFile

_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text)]


@dataclass
class Chunk:
    path: str
    text: str
    tokens: list[str] = field(default_factory=list)
    tf: Counter = field(default_factory=Counter)


def chunk_text(text: str, max_lines: int = 40) -> list[str]:
    """Split text into line-based chunks to keep snippets readable."""

    lines = text.splitlines()
    if not lines:
        return []
    chunks: list[str] = []
    for start in range(0, len(lines), max_lines):
        chunk = "\n".join(lines[start:start + max_lines]).strip()
        if chunk:
            chunks.append(chunk)
    return chunks


class TfidfIndex:
    """A small TF-IDF index over repository chunks."""

    def __init__(self) -> None:
        self.chunks: list[Chunk] = []
        self.idf: dict[str, float] = {}

    @classmethod
    def build(cls, files: list[RepoFile]) -> "TfidfIndex":
        index = cls()
        for repo_file in files:
            for piece in chunk_text(repo_file.text):
                tokens = tokenize(piece)
                if not tokens:
                    continue
                index.chunks.append(
                    Chunk(path=repo_file.path, text=piece, tokens=tokens, tf=Counter(tokens))
                )
        index._compute_idf()
        return index

    def _compute_idf(self) -> None:
        doc_count = len(self.chunks)
        df: Counter = Counter()
        for chunk in self.chunks:
            for term in set(chunk.tokens):
                df[term] += 1
        self.idf = {
            term: math.log((1 + doc_count) / (1 + freq)) + 1.0
            for term, freq in df.items()
        }

    def _vector(self, tf: Counter) -> dict[str, float]:
        total = sum(tf.values()) or 1
        return {
            term: (count / total) * self.idf.get(term, 0.0)
            for term, count in tf.items()
        }

    def search(self, query: str, top_k: int = 6) -> list[tuple[Chunk, float]]:
        if not self.chunks:
            return []
        query_tf = Counter(tokenize(query))
        query_vec = self._vector(query_tf)
        query_norm = math.sqrt(sum(v * v for v in query_vec.values())) or 1.0

        scored: list[tuple[Chunk, float]] = []
        for chunk in self.chunks:
            chunk_vec = self._vector(chunk.tf)
            dot = sum(query_vec.get(term, 0.0) * weight for term, weight in chunk_vec.items())
            chunk_norm = math.sqrt(sum(v * v for v in chunk_vec.values())) or 1.0
            score = dot / (query_norm * chunk_norm)
            if score > 0:
                scored.append((chunk, score))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:top_k]
