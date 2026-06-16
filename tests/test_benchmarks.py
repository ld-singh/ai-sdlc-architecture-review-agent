from pathlib import Path

from ai_sdlc.benchmarks import DEFAULT_SPECS, render_markdown, run_comparison

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT / "sample-enterprise-app"
ISSUE = ROOT / "examples" / "issue-event-workflow.md"


def test_comparison_produces_a_row_per_model_with_tiered_cost():
    report = run_comparison(
        repo_path=REPO,
        input_text=ISSUE.read_text(encoding="utf-8"),
        input_type="issue",
    )
    assert len(report.rows) == len(DEFAULT_SPECS)
    # Token counts are identical across mock rows, so cost is strictly increasing by tier.
    costs = [r.estimated_cost_usd for r in report.rows]
    assert costs == sorted(costs)
    assert costs[0] < costs[-1]


def test_comparison_recommends_escalation_when_critical_risk_present():
    report = run_comparison(
        repo_path=REPO,
        input_text=ISSUE.read_text(encoding="utf-8"),
        input_type="issue",
    )
    assert any(r.critical_risks > 0 for r in report.rows)
    assert "escalate" in report.recommendation.lower()


def test_render_markdown_has_no_em_dash():
    report = run_comparison(
        repo_path=REPO,
        input_text=ISSUE.read_text(encoding="utf-8"),
        input_type="issue",
    )
    text = render_markdown(report, "issue")
    assert "—" not in text
    assert "Model Comparison" in text
