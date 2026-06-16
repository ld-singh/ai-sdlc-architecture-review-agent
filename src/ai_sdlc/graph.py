"""Lightweight agent orchestrator.

This module wires the six agents into a small sequential graph. LangGraph could
slot in behind this interface later, but for the MVP a clear, explicit
orchestrator is easier to read, test and reason about than a framework.

Flow:

    context_retriever
        -> architecture_impact
        -> cicd_release_risk
        -> security_governance
        -> testing_strategy
        -> adr_pr_comment
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .agents import (
    adr_agent,
    architecture_agent,
    cicd_agent,
    context_agent,
    security_agent,
    testing_agent,
)
from .config import Settings
from .llm import LLMClient
from .models import AgentResult, DiffFile, ReviewState
from .observability.metrics import RunMetrics, StopWatch
from .orchestrator import Node, get_orchestrator
from .retrieval.retriever import build_retriever
from .tools import markdown as md
from .tools.diff_parser import parse_diff
from .tools.token_estimator import estimate_cost_usd

OUTPUT_FILES = [
    "architecture-impact-report.md",
    "adr-draft.md",
    "test-plan.md",
    "pr-review-comment.md",
    "decision-log.json",
    "run-metrics.json",
]

TIMING_KEYS = {
    "context_retriever": "context_retriever",
    "architecture_impact": "architecture_impact",
    "cicd_release_risk": "cicd_release_risk",
    "security_governance": "security_governance",
    "testing_strategy": "testing_strategy",
    "adr_pr_comment": "adr_pr_comment",
}


@dataclass
class ReviewResult:
    state: ReviewState
    metrics: RunMetrics
    documents: dict[str, str]
    decision_log: dict
    run_metrics_json: dict


def run_review(
    repo_path: str | Path,
    input_text: str,
    input_type: str,
    settings: Settings,
    diff_text: str | None = None,
) -> ReviewResult:
    run_id = uuid.uuid4().hex[:12]
    watch = StopWatch()

    diff_files: list[DiffFile] = parse_diff(diff_text) if diff_text else []
    state = ReviewState(
        run_id=run_id,
        input_type=input_type,
        input_text=input_text,
        repo_path=str(repo_path),
        provider=settings.provider,
        model_name=settings.model_name,
        diff_files=diff_files,
    )

    llm = LLMClient(settings)
    retriever = build_retriever(repo_path, settings.retriever)

    # The pipeline is a single ordered node list. The orchestrator backend runs
    # it (sequential loop or LangGraph), so swapping backends does not touch the
    # agents. Each node mutates and records onto the shared state.
    nodes = [
        Node("context_retriever", lambda s: _record(s, context_agent.run(s, llm, retriever))),
        Node("architecture_impact", lambda s: _record(s, architecture_agent.run(s, llm))),
        Node("cicd_release_risk", lambda s: _record(s, cicd_agent.run(s, llm))),
        Node("security_governance", lambda s: _record(s, security_agent.run(s, llm))),
        Node("testing_strategy", lambda s: _record(s, testing_agent.run(s, llm))),
        Node("adr_pr_comment", lambda s: _record(s, adr_agent.run(s, llm))),
    ]
    orchestrator = get_orchestrator(settings.orchestrator)
    orchestrator.run(state, nodes)

    total_latency_ms = watch.elapsed_ms()

    metrics = _build_metrics(state, llm, total_latency_ms, settings)
    metrics.orchestrator = orchestrator.name
    metrics.retriever = getattr(retriever, "backend", retriever.kind)
    documents = _build_documents(state)
    decision_log = _build_decision_log(state, metrics)

    return ReviewResult(
        state=state,
        metrics=metrics,
        documents=documents,
        decision_log=decision_log,
        run_metrics_json=metrics.to_dict(),
    )


def write_outputs(result: ReviewResult, output_dir: str | Path) -> list[Path]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    mapping = {
        "architecture-impact-report.md": result.documents["architecture_impact_report"],
        "adr-draft.md": result.documents["adr_draft"],
        "test-plan.md": result.documents["test_plan"],
        "pr-review-comment.md": result.documents["pr_review_comment"],
    }
    for filename, content in mapping.items():
        path = out / filename
        path.write_text(md.sanitize(content), encoding="utf-8")
        written.append(path)

    decision_path = out / "decision-log.json"
    decision_path.write_text(json.dumps(result.decision_log, indent=2), encoding="utf-8")
    written.append(decision_path)

    metrics_path = out / "run-metrics.json"
    metrics_path.write_text(json.dumps(result.run_metrics_json, indent=2), encoding="utf-8")
    written.append(metrics_path)

    return written


# ----------------------------------------------------------------------
# Internal helpers
# ----------------------------------------------------------------------
def _record(state: ReviewState, result: AgentResult) -> None:
    state.agent_results[result.name] = result


def _build_metrics(
    state: ReviewState, llm: LLMClient, total_latency_ms: int, settings: Settings
) -> RunMetrics:
    metrics = RunMetrics(
        run_id=state.run_id,
        input_type=state.input_type,
        model_provider=settings.provider,
    )
    metrics.agents_executed = len(state.agent_results)
    metrics.retrieved_chunks = len(state.retrieved)
    metrics.estimated_prompt_tokens = llm.total_prompt_tokens
    metrics.estimated_completion_tokens = llm.total_completion_tokens
    metrics.estimated_cost_usd = estimate_cost_usd(
        settings.provider,
        llm.total_prompt_tokens,
        llm.total_completion_tokens,
        model=settings.model_name,
    )
    metrics.total_latency_ms = total_latency_ms
    metrics.critical_risks = state.critical_count
    metrics.human_approval_required = state.human_approval_required
    metrics.model_name = settings.model_name
    metrics.structured_calls = llm.structured_calls
    metrics.guardrail_fallbacks = llm.guardrail_fallbacks
    for name, result in state.agent_results.items():
        key = TIMING_KEYS.get(name)
        if key:
            metrics.agent_timings_ms[key] = result.duration_ms
    return metrics


def _build_documents(state: ReviewState) -> dict[str, str]:
    arch = state.agent_results["architecture_impact"]
    cicd = state.agent_results["cicd_release_risk"]
    sec = state.agent_results["security_governance"]
    test = state.agent_results["testing_strategy"]
    adr = state.agent_results["adr_pr_comment"]
    ctx = state.agent_results["context_retriever"]

    report = _architecture_impact_report(state, ctx, arch, cicd, sec, test, adr)
    return {
        "architecture_impact_report": report,
        "adr_draft": adr.data["adr_markdown"],
        "test_plan": _test_plan(state, test),
        "pr_review_comment": adr.data["pr_comment_markdown"],
    }


def _architecture_impact_report(state, ctx, arch, cicd, sec, test, adr) -> str:
    approval_required = state.human_approval_required
    exec_summary = _executive_summary(state, adr)
    input_summary = _input_summary(state)
    retrieved = _retrieved_context_block(state)
    affected = md.bullet_list(arch.data.get("affected_components", []))
    observability = md.bullet_list(arch.data.get("observability_requirements", []))
    cost_latency = md.bullet_list(_cost_latency_notes(state))
    rollback = md.bullet_list(cicd.data.get("rollback_considerations", []))
    open_questions = md.numbered_list(adr.data.get("open_questions", []))
    recommendation = adr.data.get("recommendation", "")
    human_decision = _human_approval_decision(state, approval_required)

    sections = [
        md.heading("Architecture Impact Report", 1),
        f"Run id: {state.run_id}. Provider: {state.provider}. Model: {state.model_name}.",
        md.heading("Executive Summary", 2),
        exec_summary,
        md.heading("Input Summary", 2),
        input_summary,
        md.heading("Retrieved Context", 2),
        retrieved,
        md.heading("Affected Components", 2),
        affected,
        md.heading("Architecture Impact", 2),
        _section_body(arch),
        md.heading("CI/CD and Release Impact", 2),
        _section_body(cicd),
        md.heading("Security and Governance Impact", 2),
        _section_body(sec),
        md.heading("Testing Strategy", 2),
        _section_body(test),
        md.heading("Observability Requirements", 2),
        observability,
        md.heading("Cost and Latency Considerations", 2),
        cost_latency,
        md.heading("Rollback Considerations", 2),
        rollback,
        md.heading("Open Questions", 2),
        open_questions,
        md.heading("Recommendation", 2),
        recommendation,
        md.heading("Human Approval Decision", 2),
        human_decision,
    ]
    return md.join_sections(sections)


def _section_body(result: AgentResult) -> str:
    # Strip the agent level top heading so it nests cleanly under the report.
    lines = result.markdown.splitlines()
    if lines and lines[0].startswith("## "):
        lines = lines[1:]
    return "\n".join(lines).strip()


def _executive_summary(state: ReviewState, adr: AgentResult) -> str:
    high = sum(
        1 for f in state.findings if f.severity.value in ("high", "critical")
    )
    return (
        f"This review assessed a {state.input_type} against the sample enterprise platform. "
        f"{len(state.findings)} findings were raised, of which {high} are high or critical. "
        f"{adr.data.get('recommendation', '')}"
    )


def _input_summary(state: ReviewState) -> str:
    lines = [f"Input type: {state.input_type}."]
    if state.diff_files:
        lines.append(f"Diff touches {len(state.diff_files)} files:")
        for f in state.diff_files:
            lines.append(f"- {f.path} (+{f.added_lines} / -{f.removed_lines})")
    preview = state.input_text.strip().splitlines()[:6]
    lines.append("")
    lines.append("Input preview:")
    lines.append("")
    lines.append("```text")
    lines.extend(preview)
    lines.append("```")
    return "\n".join(lines)


def _retrieved_context_block(state: ReviewState) -> str:
    if not state.retrieved:
        return "_No repository context retrieved._"
    rows = [[c.path, f"{c.score:.3f}"] for c in state.retrieved]
    intro = (
        "The following repository files most influenced this assessment. "
        "They were ranked locally with TF-IDF over chunked content."
    )
    return intro + "\n\n" + md.table(["Source file", "Relevance score"], rows)


def _cost_latency_notes(state: ReviewState) -> list[str]:
    return [
        f"Provider: {state.provider}. Mock mode runs offline at zero API cost.",
        "Cost scales with retrieved context size: retrieval is capped at the top six chunks.",
        "Six agents run sequentially. They could run in parallel to cut latency if needed.",
        "Larger models raise quality, cost and latency. Select per risk tier of the change.",
        "Prompt caching of stable repository context reduces repeated prompt token cost.",
        "See docs/cost-latency.md for the full trade-off model.",
    ]


def _human_approval_decision(state: ReviewState, approval_required: bool) -> str:
    if approval_required:
        return (
            "Human approval required: yes. Critical or high severity risks are present. "
            "This decision pack is advisory. A named architecture reviewer must approve before "
            "any merge, deploy or external comment. The tool will not auto-post or modify a real "
            "pull request. See outputs/pr-review-comment.md for the draft comment awaiting approval."
        )
    return (
        "Human approval required: no (low risk). A reviewer should still glance at the pack "
        "before merge. The tool will not auto-post or modify a real pull request."
    )


def _test_plan(state: ReviewState, test: AgentResult) -> str:
    levels = test.data.get("test_levels", [])
    rows = [[lvl["level"], lvl["focus"]] for lvl in levels]
    finding_rows = [
        [f["id"], f["title"], f["severity"]] for f in test.data.get("findings", [])
    ]
    sections = [
        md.heading("Test Plan", 1),
        f"Run id: {state.run_id}. Input type: {state.input_type}.",
        md.heading("Test Levels", 2),
        md.table(["Level", "Focus"], rows),
        md.heading("Required Test Cases", 2),
        md.table(["ID", "Test focus", "Priority"], finding_rows),
        md.heading("Exit Criteria", 2),
        md.bullet_list([
            "All contract tests pass and block on incompatible schema changes.",
            "Idempotency and duplicate delivery tests pass.",
            "Retry and dead-letter behaviour verified under failure injection.",
            "Integration test exercises publish and consume end to end.",
        ] if state.signals.get("async_event") else [
            "Unit and regression tests pass for the changed paths.",
        ]),
    ]
    return md.join_sections(sections)


def _build_decision_log(state: ReviewState, metrics: RunMetrics) -> dict:
    return {
        "run_id": state.run_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "input_type": state.input_type,
        "repo_path": state.repo_path,
        "provider": state.provider,
        "model": state.model_name,
        "orchestrator": metrics.orchestrator,
        "retriever": metrics.retriever,
        "signals": state.signals,
        "human_approval_required": state.human_approval_required,
        "critical_risks": state.critical_count,
        "findings": [f.to_dict() for f in state.findings],
        "agent_results": {
            name: {"duration_ms": r.duration_ms, "finding_count": len(r.findings)}
            for name, r in state.agent_results.items()
        },
        "retrieved_context": [c.to_dict() for c in state.retrieved],
        "note": (
            "Advisory output. Human owns the decision. No external action is taken by the tool."
        ),
    }
