from pathlib import Path

from ai_sdlc.retrieval.retriever import RepositoryRetriever

REPO = Path(__file__).resolve().parent.parent / "sample-enterprise-app"


def test_retriever_indexes_sample_repo():
    retriever = RepositoryRetriever(REPO)
    assert retriever.file_count > 0


def test_retriever_ranks_relevant_files_for_event_query():
    retriever = RepositoryRetriever(REPO)
    chunks = retriever.retrieve("publish OrderCreated event consume worker queue", top_k=6)
    assert chunks, "expected at least one retrieved chunk"
    # Scores should be sorted descending.
    scores = [c.score for c in chunks]
    assert scores == sorted(scores, reverse=True)
    # The retrieved set should reference real files from the repo.
    for chunk in chunks:
        assert (REPO / chunk.path).exists()


def test_retriever_surfaces_runbook_or_worker_for_event_terms():
    retriever = RepositoryRetriever(REPO)
    chunks = retriever.retrieve("idempotent consumer dead-letter queue lag", top_k=6)
    paths = {c.path for c in chunks}
    assert any("worker" in p or "runbook" in p for p in paths)
