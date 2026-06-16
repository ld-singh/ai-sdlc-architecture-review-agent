from pathlib import Path

from ai_sdlc.config import Settings
from ai_sdlc.graph import run_review
from ai_sdlc.observability.metrics import AGENT_KEYS, RunMetrics

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT / "sample-enterprise-app"
ISSUE = ROOT / "examples" / "issue-event-workflow.md"


def test_run_metrics_shape():
    metrics = RunMetrics(run_id="abc", input_type="issue", model_provider="mock")
    data = metrics.to_dict()
    expected_keys = {
        "run_id", "input_type", "model_provider", "model_name", "orchestrator",
        "retriever", "agents_executed", "retrieved_chunks", "estimated_prompt_tokens",
        "estimated_completion_tokens", "estimated_cost_usd", "total_latency_ms",
        "critical_risks", "human_approval_required", "structured_calls",
        "guardrail_fallbacks", "agent_timings_ms",
    }
    assert expected_keys == set(data.keys())
    assert set(data["agent_timings_ms"].keys()) == set(AGENT_KEYS)


def test_review_populates_metrics_and_gate():
    settings = Settings(provider="mock")
    result = run_review(
        repo_path=REPO,
        input_text=ISSUE.read_text(encoding="utf-8"),
        input_type="issue",
        settings=settings,
    )
    metrics = result.run_metrics_json
    assert metrics["agents_executed"] == 6
    assert metrics["retrieved_chunks"] > 0
    # The event-driven scenario carries critical risk and forces the approval gate.
    assert metrics["human_approval_required"] is True
    assert metrics["critical_risks"] >= 1
    # Mock mode is free.
    assert metrics["estimated_cost_usd"] == 0.0
    # The architecture agent runs through the guarded structured-output path.
    assert metrics["structured_calls"] >= 1
    # Default backends are recorded for observability.
    assert metrics["orchestrator"] in ("sequential", "langgraph")
    assert metrics["retriever"] == "tfidf"
    # Mock mode never trips the guardrail fallback.
    assert metrics["guardrail_fallbacks"] == 0
    # Every agent has a timing entry.
    for key in AGENT_KEYS:
        assert key in metrics["agent_timings_ms"]
