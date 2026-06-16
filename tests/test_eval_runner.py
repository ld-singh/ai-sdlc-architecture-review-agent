from pathlib import Path

from ai_sdlc.config import Settings
from ai_sdlc.evals.runner import format_summary, run_eval

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "evals" / "golden_cases.yaml"


def test_golden_cases_pass_in_mock_mode():
    summary = run_eval(CASES, settings=Settings(provider="mock"))
    assert summary.results, "expected at least one case"
    assert summary.all_passed, format_summary(summary)


def test_event_case_finds_core_findings():
    summary = run_eval(CASES, settings=Settings(provider="mock"))
    issue_case = next(r for r in summary.results if r.case_id == "event-driven-workflow-001")
    # At least nine of the ten expected findings should be present.
    assert len(issue_case.passed_findings) >= 9


def test_summary_renders_pass_or_fail():
    summary = run_eval(CASES, settings=Settings(provider="mock"))
    text = format_summary(summary)
    assert "Evaluation summary" in text
    assert "Result:" in text
    assert "—" not in text
