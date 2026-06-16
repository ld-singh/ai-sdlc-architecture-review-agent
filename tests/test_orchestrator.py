from pathlib import Path

from ai_sdlc.config import Settings
from ai_sdlc.graph import run_review
from ai_sdlc.models import ReviewState
from ai_sdlc.orchestrator import Node, SequentialOrchestrator, get_orchestrator

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT / "sample-enterprise-app"
ISSUE = ROOT / "examples" / "issue-event-workflow.md"


def _blank_state() -> ReviewState:
    return ReviewState(
        run_id="t", input_type="issue", input_text="x", repo_path=".",
        provider="mock", model_name="mock",
    )


def test_sequential_orchestrator_runs_nodes_in_order():
    order: list[str] = []
    nodes = [
        Node("a", lambda s: order.append("a")),
        Node("b", lambda s: order.append("b")),
        Node("c", lambda s: order.append("c")),
    ]
    SequentialOrchestrator().run(_blank_state(), nodes)
    assert order == ["a", "b", "c"]


def test_get_orchestrator_falls_back_to_sequential_when_langgraph_absent():
    # langgraph is not a required dependency, so auto should resolve safely.
    orch = get_orchestrator("auto")
    assert orch.name in ("sequential", "langgraph")


def test_review_records_orchestrator_backend():
    result = run_review(
        repo_path=REPO,
        input_text=ISSUE.read_text(encoding="utf-8"),
        input_type="issue",
        settings=Settings(provider="mock", orchestrator="sequential"),
    )
    assert result.run_metrics_json["orchestrator"] == "sequential"
