from pathlib import Path

from ai_sdlc.config import Settings
from ai_sdlc.graph import run_review
from ai_sdlc.retrieval.embeddings import HashingEmbedder
from ai_sdlc.retrieval.retriever import VectorRetriever, build_retriever

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT / "sample-enterprise-app"
ISSUE = ROOT / "examples" / "issue-event-workflow.md"


def test_hashing_embedder_is_deterministic_and_normalised():
    embedder = HashingEmbedder(dim=128)
    a = embedder.embed("publish OrderCreated event")
    b = embedder.embed("publish OrderCreated event")
    assert a == b  # deterministic across calls
    norm = sum(v * v for v in a) ** 0.5
    assert abs(norm - 1.0) < 1e-6  # L2 normalised


def test_build_retriever_selects_vector_backend():
    retriever = build_retriever(REPO, "vector")
    assert isinstance(retriever, VectorRetriever)
    assert retriever.file_count > 0
    assert retriever.backend.startswith("vector:")


def test_vector_retriever_ranks_relevant_files():
    retriever = VectorRetriever(REPO)
    chunks = retriever.retrieve("publish OrderCreated event consume worker queue", top_k=6)
    assert chunks
    scores = [c.score for c in chunks]
    assert scores == sorted(scores, reverse=True)
    for chunk in chunks:
        assert (REPO / chunk.path).exists()


def test_review_runs_with_vector_retriever():
    result = run_review(
        repo_path=REPO,
        input_text=ISSUE.read_text(encoding="utf-8"),
        input_type="issue",
        settings=Settings(provider="mock", retriever="vector"),
    )
    assert result.run_metrics_json["retrieved_chunks"] > 0
    assert result.run_metrics_json["retriever"].startswith("vector:")
