from pathlib import Path

from ai_sdlc.config import Settings
from ai_sdlc.evals.judge import judge_report
from ai_sdlc.evals.runner import run_eval
from ai_sdlc.llm import LLMClient

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "evals" / "golden_cases.yaml"

RUBRIC = [
    {"id": "risk", "description": "covers risk", "keywords": ["idempotency", "rollback"]},
    {"id": "gov", "description": "governance", "keywords": ["human approval required"]},
]


def test_mock_judge_scores_present_criteria_high():
    report = "The consumer needs idempotency and a rollback plan. Human approval required."
    result = judge_report(report, RUBRIC, LLMClient(Settings(provider="mock")))
    assert result.max_possible == 4
    assert result.raw_total == 4
    assert result.normalized == 100
    assert result.passed


def test_mock_judge_penalises_missing_criteria():
    report = "This change looks fine."
    result = judge_report(report, RUBRIC, LLMClient(Settings(provider="mock")))
    assert result.raw_total == 0
    assert not result.passed


def test_eval_with_judge_runs_and_passes_in_mock_mode():
    summary = run_eval(CASES, settings=Settings(provider="mock"), use_judge=True)
    assert summary.results
    for result in summary.results:
        assert result.judge is not None
        assert result.judge.normalized >= result.judge.threshold
    assert summary.all_passed
