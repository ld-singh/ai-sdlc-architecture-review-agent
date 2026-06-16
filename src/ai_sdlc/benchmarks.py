"""Model cost and latency comparison.

Runs the same review workload across a set of model tiers and reports measured
tokens, estimated cost, latency and the risk outcome. This makes the model
selection trade-off concrete: a cheaper tier for low risk changes, a larger tier
when the review surfaces critical risk.

Offline note: the default specs run in mock mode, so the token counts and latency
are identical across rows by construction and the comparison isolates the pricing
tier. With real provider keys, set the provider per spec to capture real token,
latency and quality differences. The cost model is the same in both cases.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .config import Settings
from .graph import run_review
from .tools import markdown as md
from .tools.token_estimator import MODEL_TIER, estimate_cost_usd


@dataclass
class BenchSpec:
    label: str
    provider: str
    model: str


@dataclass
class BenchRow:
    label: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    latency_ms: int
    critical_risks: int
    human_approval_required: bool


@dataclass
class BenchReport:
    rows: list[BenchRow] = field(default_factory=list)
    recommendation: str = ""


DEFAULT_SPECS = [
    BenchSpec("Low tier", "mock", "claude-haiku-4-5-20251001"),
    BenchSpec("Mid tier", "mock", "claude-sonnet-4-6"),
    BenchSpec("High tier", "mock", "claude-opus-4-8"),
]


def _settings_for(spec: BenchSpec) -> Settings:
    return Settings(
        provider=spec.provider,
        openai_model=spec.model,
        anthropic_model=spec.model,
    )


def run_comparison(
    repo_path: str | Path,
    input_text: str,
    input_type: str,
    specs: list[BenchSpec] | None = None,
    diff_text: str | None = None,
) -> BenchReport:
    specs = specs or DEFAULT_SPECS
    rows: list[BenchRow] = []
    any_critical = False

    for spec in specs:
        result = run_review(
            repo_path=repo_path,
            input_text=input_text,
            input_type=input_type,
            settings=_settings_for(spec),
            diff_text=diff_text,
        )
        metrics = result.run_metrics_json
        cost = estimate_cost_usd(
            spec.provider,
            metrics["estimated_prompt_tokens"],
            metrics["estimated_completion_tokens"],
            model=spec.model,
        )
        any_critical = any_critical or metrics["critical_risks"] > 0
        rows.append(
            BenchRow(
                label=spec.label,
                model=spec.model,
                prompt_tokens=metrics["estimated_prompt_tokens"],
                completion_tokens=metrics["estimated_completion_tokens"],
                estimated_cost_usd=cost,
                latency_ms=metrics["total_latency_ms"],
                critical_risks=metrics["critical_risks"],
                human_approval_required=metrics["human_approval_required"],
            )
        )

    return BenchReport(rows=rows, recommendation=_recommend(rows, specs, any_critical))


def _recommend(rows: list[BenchRow], specs: list[BenchSpec], any_critical: bool) -> str:
    if not rows:
        return "No models compared."
    ordered = sorted(specs, key=lambda s: MODEL_TIER.get(s.model, 1))
    cheapest = ordered[0]
    if any_critical:
        escalated = next(
            (s for s in ordered if MODEL_TIER.get(s.model, 1) >= 2), ordered[-1]
        )
        return (
            "The review surfaced critical risk. Escalate to a higher capability tier for the "
            f"final assessment, for example {escalated.model}, and accept the higher cost and "
            "latency because the cost of a missed architectural risk is larger. Use the cheaper "
            f"tier ({cheapest.model}) for triage and low risk changes."
        )
    return (
        f"No critical risk detected. The cheaper tier ({cheapest.model}) is sufficient for this "
        "change. Reserve higher tiers for changes that touch architecture, security or data."
    )


def render_markdown(report: BenchReport, input_type: str) -> str:
    rows = [
        [
            r.label,
            r.model,
            str(r.prompt_tokens),
            str(r.completion_tokens),
            f"{r.estimated_cost_usd:.6f}",
            str(r.latency_ms),
            str(r.critical_risks),
            "yes" if r.human_approval_required else "no",
        ]
        for r in report.rows
    ]
    sections = [
        md.heading("Model Comparison", 1),
        f"Workload: a single {input_type} review run against the sample enterprise app.",
        md.table(
            [
                "Tier",
                "Model",
                "Prompt tokens",
                "Completion tokens",
                "Est cost USD",
                "Latency ms",
                "Critical risks",
                "Approval",
            ],
            rows,
        ),
        md.heading("Recommendation", 2),
        report.recommendation,
        md.heading("How to read this", 2),
        md.bullet_list(
            [
                "Token counts come from the measured run. In mock mode they are identical "
                "across rows, so the cost column isolates the pricing tier.",
                "With real provider keys, set the provider per tier to capture real token, "
                "latency and quality differences.",
                "Pricing figures are indicative planning numbers, not billing data.",
            ]
        ),
    ]
    return md.join_sections(sections)


def write_comparison(report: BenchReport, input_type: str, output_dir: str | Path) -> list[Path]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    md_path = out / "model-comparison.md"
    md_path.write_text(md.sanitize(render_markdown(report, input_type)), encoding="utf-8")
    json_path = out / "model-comparison.json"
    json_path.write_text(
        json.dumps(
            {
                "input_type": input_type,
                "recommendation": report.recommendation,
                "rows": [row.__dict__ for row in report.rows],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return [md_path, json_path]
