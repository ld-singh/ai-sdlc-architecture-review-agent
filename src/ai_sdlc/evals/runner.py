"""Golden case eval runner.

Each case names an input (issue or PR diff), a repository and a list of expected
findings expressed as case-insensitive substrings. The runner executes a review
in the configured provider mode (mock by default), concatenates the generated
documents and checks which expected findings are present. It reports a simple
pass or fail per case.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ..config import Settings
from ..graph import run_review
from ..llm import LLMClient
from .judge import JudgeResult, judge_report


@dataclass
class CaseResult:
    case_id: str
    passed_findings: list[str] = field(default_factory=list)
    missing_findings: list[str] = field(default_factory=list)
    threshold: int = 0
    judge: JudgeResult | None = None

    @property
    def findings_passed(self) -> bool:
        return len(self.passed_findings) >= self.threshold

    @property
    def passed(self) -> bool:
        if self.judge is not None and self.judge.max_possible > 0:
            return self.findings_passed and self.judge.passed
        return self.findings_passed


@dataclass
class EvalSummary:
    results: list[CaseResult]

    @property
    def all_passed(self) -> bool:
        return all(r.passed for r in self.results)


def _read_input(case: dict, base_dir: Path) -> tuple[str, str, str | None]:
    """Return (input_type, input_text, diff_text)."""

    if case.get("issue"):
        path = (base_dir / case["issue"]).resolve()
        return "issue", path.read_text(encoding="utf-8"), None
    if case.get("diff"):
        path = (base_dir / case["diff"]).resolve()
        diff_text = path.read_text(encoding="utf-8")
        return "pr", diff_text, diff_text
    raise ValueError(f"Case {case.get('id')} must define an issue or diff input.")


def run_eval(
    cases_path: str | Path,
    settings: Settings | None = None,
    use_judge: bool = False,
) -> EvalSummary:
    cases_file = Path(cases_path).resolve()
    base_dir = cases_file.parent.parent  # cases live under evals/, paths are repo-relative
    settings = settings or Settings.from_env()

    data = yaml.safe_load(cases_file.read_text(encoding="utf-8")) or {}
    cases = data.get("cases", [])

    results: list[CaseResult] = []
    for case in cases:
        case_id = case.get("id", "unnamed-case")
        repo_path = (base_dir / case["repo"]).resolve()
        input_type, input_text, diff_text = _read_input(case, base_dir)

        review = run_review(
            repo_path=repo_path,
            input_text=input_text,
            input_type=input_type,
            settings=settings,
            diff_text=diff_text,
        )
        corpus = "\n".join(review.documents.values()).lower()

        expected = case.get("expected_findings", [])
        threshold = int(case.get("min_required", len(expected)))
        passed, missing = [], []
        for expectation in expected:
            label = expectation if isinstance(expectation, str) else expectation.get("label", "")
            needles = (
                [expectation] if isinstance(expectation, str) else expectation.get("any_of", [label])
            )
            if any(str(n).lower() in corpus for n in needles):
                passed.append(label)
            else:
                missing.append(label)

        judge_result = None
        if use_judge:
            rubric = case.get("rubric", [])
            report = review.documents.get("architecture_impact_report", "")
            judge_result = judge_report(report, rubric, LLMClient(settings))

        results.append(
            CaseResult(
                case_id=case_id,
                passed_findings=passed,
                missing_findings=missing,
                threshold=threshold,
                judge=judge_result,
            )
        )

    return EvalSummary(results=results)


def format_summary(summary: EvalSummary) -> str:
    lines = ["Evaluation summary"]
    for result in summary.results:
        lines.append(f"Case: {result.case_id}")
        lines.append(f"Passed findings: {len(result.passed_findings)}")
        lines.append(f"Missing findings: {len(result.missing_findings)}")
        if result.missing_findings:
            lines.append("Missing: " + ", ".join(result.missing_findings))
        if result.judge is not None and result.judge.max_possible > 0:
            judge = result.judge
            lines.append(
                f"Judge score: {judge.normalized}/100 "
                f"(threshold {judge.threshold}, {'pass' if judge.passed else 'fail'})"
            )
            for crit in judge.scores:
                lines.append(f"  - {crit.id}: {crit.score}/2 ({crit.rationale})")
        lines.append(f"Result: {'PASS' if result.passed else 'FAIL'}")
        lines.append("")
    overall = "PASS" if summary.all_passed else "FAIL"
    lines.append(f"Overall: {overall}")
    return "\n".join(lines).strip()
