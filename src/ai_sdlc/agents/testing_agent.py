"""Testing Strategy Agent.

Input contract:  ReviewState with detected signals.
Output contract: AgentResult with a testing strategy and test plan content.
"""

from __future__ import annotations

from ..llm import LLMClient
from ..models import AgentResult, Finding, ReviewState, Severity
from ..observability.metrics import StopWatch
from ..tools import markdown as md

AGENT_NAME = "testing_strategy"


def run(state: ReviewState, llm: LLMClient) -> AgentResult:
    watch = StopWatch()
    findings: list[Finding] = []
    sources = sorted({c.path for c in state.retrieved})[:3]

    if state.signals.get("async_event"):
        findings.append(Finding(
            id="TEST-001",
            title="Contract tests for the event schema",
            severity=Severity.HIGH,
            detail=(
                "Add contract tests that pin the OrderCreated schema so producer and consumer "
                "cannot drift. Contract tests should fail the build on incompatible changes."
            ),
            agent=AGENT_NAME,
            sources=sources,
        ))
        findings.append(Finding(
            id="TEST-002",
            title="Idempotency and duplicate delivery tests",
            severity=Severity.HIGH,
            detail=(
                "Test that processing the same event twice yields one state change. Cover "
                "duplicate delivery, out-of-order delivery and replay from the dead-letter queue."
            ),
            agent=AGENT_NAME,
            sources=sources,
        ))
        findings.append(Finding(
            id="TEST-003",
            title="Retry and dead-letter behaviour tests",
            severity=Severity.MEDIUM,
            detail=(
                "Verify retry handling with bounded attempts and that poison messages land in the "
                "dead-letter queue rather than blocking the consumer."
            ),
            agent=AGENT_NAME,
            sources=sources,
        ))
    else:
        findings.append(Finding(
            id="TEST-010",
            title="Unit and regression coverage",
            severity=Severity.LOW,
            detail="Add unit tests for the changed logic and confirm regression coverage holds.",
            agent=AGENT_NAME,
            sources=sources,
        ))

    test_levels = _test_levels(state)
    prompt = (
        "SUBJECT: the testing strategy\n"
        "KEYPOINTS: " + "; ".join(f.title.lower() for f in findings) + "\n"
    )
    narrative = llm.complete(
        system="You design pragmatic test strategies for delivery teams.",
        prompt=prompt,
    ).text

    sections = [
        md.heading("Testing Strategy Agent", 2),
        narrative,
        md.heading("Test Levels", 3),
        md.table(["Level", "Focus"], test_levels),
        md.heading("Testing Findings", 3),
        _render_findings(findings),
    ]

    state.add_findings(findings)
    data = {
        "test_levels": [{"level": row[0], "focus": row[1]} for row in test_levels],
        "findings": [f.to_dict() for f in findings],
    }
    return AgentResult(
        name=AGENT_NAME,
        markdown=md.join_sections(sections),
        data=data,
        findings=findings,
        duration_ms=watch.elapsed_ms(),
    )


def _test_levels(state: ReviewState) -> list[list[str]]:
    if state.signals.get("async_event"):
        return [
            ["Unit", "Producer serialisation and consumer handler logic."],
            ["Contract", "OrderCreated schema compatibility between services."],
            ["Integration", "Publish and consume against an ephemeral broker."],
            ["Resilience", "Retry, dead-letter and idempotency under failure injection."],
            ["End to end", "Order status updates after event processing."],
        ]
    return [
        ["Unit", "Changed functions and edge cases."],
        ["Regression", "Existing behaviour remains correct."],
    ]


def _render_findings(findings: list[Finding]) -> str:
    rows = [[f.id, f.title, f.severity.value] for f in findings]
    return md.table(["ID", "Finding", "Severity"], rows)
