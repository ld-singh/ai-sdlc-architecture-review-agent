"""LLM-as-judge evaluation.

Substring golden cases check that expected findings are present. The judge adds a
qualitative score against a rubric: does the report cover risk, governance,
actionability and observability well, not just mention the keywords.

The judge runs through the same provider abstraction. In mock mode it is a
deterministic rubric scorer keyed on per-criterion keywords, so the demo and the
test suite stay offline and reproducible. With a real provider it asks the model
to score each criterion from 0 to 2 with a rationale, validated by the schema
guardrail.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..guardrails import JUDGE_SCHEMA
from ..llm import LLMClient

MAX_PER_CRITERION = 2
DEFAULT_PASS_THRESHOLD = 70  # out of 100

_SYSTEM = (
    "You are a strict reviewer scoring an architecture review report against a "
    "rubric. For each criterion give an integer score from 0 (absent) to 2 "
    "(fully addressed) and a one sentence rationale. Score only what the report "
    "actually contains."
)


@dataclass
class CriterionScore:
    id: str
    score: int
    rationale: str = ""


@dataclass
class JudgeResult:
    scores: list[CriterionScore] = field(default_factory=list)
    max_possible: int = 0
    threshold: int = DEFAULT_PASS_THRESHOLD

    @property
    def raw_total(self) -> int:
        return sum(s.score for s in self.scores)

    @property
    def normalized(self) -> int:
        if self.max_possible == 0:
            return 0
        return round(100 * self.raw_total / self.max_possible)

    @property
    def passed(self) -> bool:
        return self.normalized >= self.threshold


def judge_report(
    report_text: str,
    rubric: list[dict],
    llm: LLMClient,
    threshold: int = DEFAULT_PASS_THRESHOLD,
) -> JudgeResult:
    if not rubric:
        return JudgeResult(scores=[], max_possible=0, threshold=threshold)

    if llm.provider == "mock":
        scores = _mock_scores(report_text, rubric)
    else:
        scores = _model_scores(report_text, rubric, llm)

    return JudgeResult(
        scores=scores,
        max_possible=len(rubric) * MAX_PER_CRITERION,
        threshold=threshold,
    )


def _mock_scores(report_text: str, rubric: list[dict]) -> list[CriterionScore]:
    lowered = report_text.lower()
    scores: list[CriterionScore] = []
    for criterion in rubric:
        keywords = [k.lower() for k in criterion.get("keywords", [])]
        if not keywords:
            scores.append(CriterionScore(criterion["id"], 0, "No keywords configured."))
            continue
        hits = sum(1 for k in keywords if k in lowered)
        ratio = hits / len(keywords)
        score = 2 if ratio >= 0.66 else 1 if ratio >= 0.33 else 0
        scores.append(
            CriterionScore(
                id=criterion["id"],
                score=score,
                rationale=f"Matched {hits} of {len(keywords)} rubric keywords.",
            )
        )
    return scores


def _model_scores(report_text: str, rubric: list[dict], llm: LLMClient) -> list[CriterionScore]:
    criteria_lines = "\n".join(
        f"- {c['id']}: {c.get('description', '')}" for c in rubric
    )
    prompt = (
        "Rubric criteria:\n"
        + criteria_lines
        + "\n\nReport to score:\n"
        + report_text[:6000]
        + "\n\nReturn an object with a 'scores' array of {id, score, rationale}."
    )
    fallback = {"scores": [{"id": c["id"], "score": 0, "rationale": "fallback"} for c in rubric]}
    result = llm.complete_json(_SYSTEM, prompt, JUDGE_SCHEMA, fallback)
    by_id = {s.get("id"): s for s in result.payload.get("scores", [])}
    scores: list[CriterionScore] = []
    for criterion in rubric:
        entry = by_id.get(criterion["id"], {})
        raw = int(entry.get("score", 0))
        clamped = max(0, min(MAX_PER_CRITERION, raw))
        scores.append(
            CriterionScore(criterion["id"], clamped, str(entry.get("rationale", "")))
        )
    return scores
