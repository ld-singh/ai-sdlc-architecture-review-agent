"""ADR and PR Comment Agent.

Input contract:  ReviewState with all prior findings populated.
Output contract: AgentResult whose data carries the ADR draft and the PR review
                 comment markdown, plus open questions and a recommendation.
"""

from __future__ import annotations

from datetime import date

from ..llm import LLMClient
from ..models import AgentResult, ReviewState, Severity
from ..observability.metrics import StopWatch
from ..tools import markdown as md

AGENT_NAME = "adr_pr_comment"


def run(state: ReviewState, llm: LLMClient) -> AgentResult:
    watch = StopWatch()

    approval_required = state.human_approval_required
    recommendation = _recommendation(state)
    open_questions = _open_questions(state)

    adr_markdown = _build_adr(state, recommendation)
    pr_comment = _build_pr_comment(state, recommendation, approval_required)

    prompt = (
        "SUBJECT: the architecture decision and recommendation\n"
        f"KEYPOINTS: recommendation is {recommendation.lower()}; "
        f"human approval required {str(approval_required).lower()}\n"
    )
    narrative = llm.complete(
        system="You draft ADR and pull request summaries for architecture reviewers.",
        prompt=prompt,
    ).text

    sections = [
        md.heading("ADR and PR Comment Agent", 2),
        narrative,
        md.heading("Open Questions", 3),
        md.numbered_list(open_questions),
        md.heading("Recommendation", 3),
        recommendation,
    ]

    data = {
        "adr_markdown": adr_markdown,
        "pr_comment_markdown": pr_comment,
        "open_questions": open_questions,
        "recommendation": recommendation,
        "human_approval_required": approval_required,
    }
    return AgentResult(
        name=AGENT_NAME,
        markdown=md.join_sections(sections),
        data=data,
        findings=[],
        duration_ms=watch.elapsed_ms(),
    )


def _recommendation(state: ReviewState) -> str:
    if state.critical_count or state.human_approval_required:
        return (
            "Proceed with conditions. The change is reasonable but carries high severity "
            "delivery and architecture risks. Require an approved ADR, contract tests, "
            "idempotent consumption, retry and dead-letter handling, queue lag monitoring "
            "and a sequenced deployment plan before merge. Human approval required."
        )
    return (
        "Proceed. Risk is low. Confirm test coverage and merge through the standard path."
    )


def _open_questions(state: ReviewState) -> list[str]:
    if state.signals.get("async_event"):
        return [
            "Which broker technology is the platform standard for this team?",
            "What is the expected event volume and peak throughput?",
            "What is the target end-to-end processing latency budget?",
            "Who owns the OrderCreated schema and its versioning policy?",
            "What is the retention and replay policy for the dead-letter queue?",
        ]
    return [
        "Are there downstream consumers affected by this change?",
        "Is existing test coverage sufficient for the changed paths?",
    ]


def _build_adr(state: ReviewState, recommendation: str) -> str:
    today = date.today().isoformat()
    consequences = [
        "Producer and consumer can scale and deploy more independently.",
        "A new operational surface is added: broker, queue lag and dead-letter handling.",
        "Eventual consistency is introduced between order creation and downstream status.",
    ]
    risks = [
        "Duplicate or out-of-order delivery without idempotency.",
        "Event schema drift without versioning and contract tests.",
        "Higher rollback complexity due to in-flight messages.",
        "Hidden backpressure without queue lag monitoring.",
    ]
    alternatives = [
        "Keep synchronous calls: simpler, but tighter coupling and lower resilience.",
        "Use an outbox plus polling instead of a broker: fewer moving parts, more latency.",
        "Adopt a managed event bus: less operational burden, more vendor coupling.",
    ]
    operational = [
        "Add queue lag, dead-letter size and processing latency dashboards and alerts.",
        "Update the deployment runbook with sequencing and drain steps.",
        "Update the incident response runbook for stuck consumers and dead-letter growth.",
    ]
    sections = [
        md.heading("ADR 0002: Introduce asynchronous OrderCreated event flow", 1),
        f"**Status:** Proposed (pending human approval). Date: {today}",
        md.heading("Context", 2),
        (
            "The API service must publish an OrderCreated event and the worker service must "
            "consume it to update downstream order status. This replaces a synchronous "
            "dependency with asynchronous, event-driven processing and requires infrastructure, "
            "CI/CD, configuration, observability and testing changes. Baseline is recorded in "
            "docs/adr/0001-existing-platform-baseline.md."
        ),
        md.heading("Decision", 2),
        (
            "Adopt an asynchronous event flow using a message broker. The API publishes "
            "OrderCreated and the worker consumes it idempotently. Apply event schema "
            "versioning, retry handling and dead-letter handling, and a sequenced deployment."
        ),
        md.heading("Consequences", 2),
        md.bullet_list(consequences),
        md.heading("Risks", 2),
        md.bullet_list(risks),
        md.heading("Alternatives Considered", 2),
        md.bullet_list(alternatives),
        md.heading("Operational Considerations", 2),
        md.bullet_list(operational),
        md.heading("Recommendation", 2),
        recommendation,
    ]
    if not state.signals.get("async_event"):
        sections = [
            md.heading("ADR 0002: Change under review", 1),
            f"**Status:** Proposed (pending human approval). Date: {today}",
            md.heading("Context", 2),
            "The change under review did not trigger async or cross-service signals. "
            "An ADR is drafted for traceability and human confirmation.",
            md.heading("Decision", 2),
            "Proceed through the standard delivery path once tests are confirmed.",
            md.heading("Consequences", 2),
            md.bullet_list(["Limited architecture impact expected."]),
            md.heading("Risks", 2),
            md.bullet_list(["Hidden coupling not captured by signal detection."]),
            md.heading("Alternatives Considered", 2),
            md.bullet_list(["No change.", "Defer pending more context."]),
            md.heading("Operational Considerations", 2),
            md.bullet_list(["Confirm monitoring and runbooks remain accurate."]),
            md.heading("Recommendation", 2),
            recommendation,
        ]
    return md.join_sections(sections)


def _build_pr_comment(state: ReviewState, recommendation: str, approval_required: bool) -> str:
    high = [f for f in state.findings if f.severity in (Severity.HIGH, Severity.CRITICAL)]
    top_risks = [f"{f.title} ({f.severity.value})." for f in high[:6]] or [
        "No high severity risks detected."
    ]
    checklist = [
        "ADR added and linked.",
        "Consumer is idempotent (event id dedupe).",
        "Event schema versioned with contract tests.",
        "Retry and dead-letter handling configured.",
        "Queue lag monitoring and alerts in place.",
        "Deployment sequencing and rollback steps in the runbook.",
        "Broker credentials sourced from the secret manager.",
    ] if state.signals.get("async_event") else [
        "Tests cover the changed paths.",
        "No hidden cross-service coupling.",
    ]
    approval_line = (
        "Human approval required before merge or deploy. This automated review assists the "
        "reviewer and does not approve the change."
        if approval_required
        else "Human approval recommended. Risk is low."
    )
    sections = [
        md.heading("Architecture Review Summary", 2),
        "Automated AI-SDLC review. A human reviewer owns the final decision.",
        md.heading("Top Risks", 3),
        md.bullet_list(top_risks),
        md.heading("Reviewer Checklist", 3),
        md.bullet_list([f"[ ] {item}" for item in checklist]),
        md.heading("Recommendation", 3),
        recommendation,
        md.heading("Approval", 3),
        approval_line,
    ]
    return md.join_sections(sections)
