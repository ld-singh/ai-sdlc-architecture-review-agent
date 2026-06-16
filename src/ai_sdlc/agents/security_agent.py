"""Security and Governance Agent.

Input contract:  ReviewState with detected signals and parsed diff.
Output contract: AgentResult with security and governance findings and an
                 explicit human approval recommendation.
"""

from __future__ import annotations

from ..llm import LLMClient
from ..models import AgentResult, Finding, ReviewState, Severity
from ..observability.metrics import StopWatch
from ..tools import markdown as md

AGENT_NAME = "security_governance"


def run(state: ReviewState, llm: LLMClient) -> AgentResult:
    watch = StopWatch()
    findings: list[Finding] = []
    sources = sorted({c.path for c in state.retrieved})[:4]

    if state.signals.get("config_secret_change") or state.signals.get("async_event"):
        findings.append(Finding(
            id="SEC-001",
            title="Broker credentials and transport security",
            severity=Severity.HIGH,
            detail=(
                "A new broker connection means new credentials. Secrets must be sourced from the "
                "secret manager, never committed to the config map, and the connection should use "
                "TLS. Confirm least-privilege topic or queue permissions for producer and consumer."
            ),
            agent=AGENT_NAME,
            sources=sources,
        ))
    if state.signals.get("async_event") or state.signals.get("schema_change"):
        findings.append(Finding(
            id="SEC-002",
            title="Event payload data classification",
            severity=Severity.MEDIUM,
            detail=(
                "The OrderCreated payload may carry customer or order data. Classify the payload, "
                "avoid placing sensitive fields on the event, and confirm retention and access "
                "controls on the queue meet governance policy."
            ),
            agent=AGENT_NAME,
            sources=sources,
        ))
    findings.append(Finding(
        id="SEC-003",
        title="Architecture decision record required",
        severity=Severity.MEDIUM,
        detail=(
            "This is a cross-service architectural change. Governance requires an ADR documenting "
            "the decision, alternatives and consequences before merge. ADR required."
        ),
        agent=AGENT_NAME,
        sources=["docs/adr/0001-existing-platform-baseline.md"],
    ))

    # Governance gate: any high or critical finding forces human approval.
    high_or_critical = [
        f for f in state.findings + findings
        if f.severity in (Severity.HIGH, Severity.CRITICAL)
    ]
    approval_required = bool(high_or_critical)
    if approval_required:
        findings.append(Finding(
            id="GOV-001",
            title="Human approval required before delivery",
            severity=Severity.CRITICAL,
            detail=(
                "High severity architecture, release or security risks are present. Human approval "
                "required: a named architecture reviewer must approve this decision pack before any "
                "merge, deploy or external comment is posted."
            ),
            agent=AGENT_NAME,
            sources=sources,
        ))

    prompt = (
        "SUBJECT: security and governance\n"
        "KEYPOINTS: " + "; ".join(f.title.lower() for f in findings) + "\n"
    )
    narrative = llm.complete(
        system="You are a security and governance reviewer for delivery teams.",
        prompt=prompt,
    ).text

    governance_controls = [
        "ADR required and linked from the pull request.",
        "Human approval required from a named architecture reviewer.",
        "Secrets sourced from the secret manager, not the config map.",
        "Least-privilege broker permissions for producer and consumer.",
        "Audit log entry recorded in the decision log for this review.",
    ]

    sections = [
        md.heading("Security and Governance Agent", 2),
        narrative,
        md.heading("Security and Governance Findings", 3),
        _render_findings(findings),
        md.heading("Required Governance Controls", 3),
        md.bullet_list(governance_controls),
        md.heading("Human Approval Recommendation", 3),
        (
            "Human approval required: yes. A named reviewer must own the final decision."
            if approval_required
            else "Human approval recommended but not mandatory for this low risk change."
        ),
    ]

    state.add_findings(findings)
    data = {
        "human_approval_required": approval_required,
        "governance_controls": governance_controls,
        "findings": [f.to_dict() for f in findings],
    }
    return AgentResult(
        name=AGENT_NAME,
        markdown=md.join_sections(sections),
        data=data,
        findings=findings,
        duration_ms=watch.elapsed_ms(),
    )


def _render_findings(findings: list[Finding]) -> str:
    rows = [[f.id, f.title, f.severity.value] for f in findings]
    return md.table(["ID", "Finding", "Severity"], rows)
