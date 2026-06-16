"""CI/CD and Release Risk Agent.

Input contract:  ReviewState with detected signals and parsed diff.
Output contract: AgentResult with release risk findings, deployment sequencing
                 and rollback considerations.
"""

from __future__ import annotations

from ..llm import LLMClient
from ..models import AgentResult, Finding, ReviewState, Severity
from ..observability.metrics import StopWatch
from ..tools import markdown as md

AGENT_NAME = "cicd_release_risk"


def run(state: ReviewState, llm: LLMClient) -> AgentResult:
    watch = StopWatch()
    findings: list[Finding] = []
    sources = sorted({c.path for c in state.retrieved if "workflow" in c.path or "runbook" in c.path})

    if state.signals.get("async_event"):
        findings.append(Finding(
            id="CICD-001",
            title="Deployment sequencing required",
            severity=Severity.HIGH,
            detail=(
                "Producer and consumer must be deployed in a safe order. Deploy the consumer "
                "that tolerates the new event first, then enable producer publishing, so no "
                "events are emitted before the worker can process them."
            ),
            agent=AGENT_NAME,
            sources=sources,
        ))
        findings.append(Finding(
            id="CICD-002",
            title="Rollback complexity increased",
            severity=Severity.HIGH,
            detail=(
                "Rollback complexity rises because in-flight events may already sit on the queue "
                "during a revert. A simple image rollback is not enough. The runbook needs a "
                "drain or quarantine step and a documented order of rollback."
            ),
            agent=AGENT_NAME,
            sources=sources,
        ))
        findings.append(Finding(
            id="CICD-003",
            title="Pipeline must run contract and integration tests",
            severity=Severity.MEDIUM,
            detail=(
                "CI must add contract tests for the event schema and an integration job that "
                "exercises publish and consume against a broker in ephemeral mode before deploy."
            ),
            agent=AGENT_NAME,
            sources=sources,
        ))
        findings.append(Finding(
            id="CICD-004",
            title="Broker provisioning gates the release",
            severity=Severity.MEDIUM,
            detail=(
                "The queue or topic must exist before the services start. Terraform apply and "
                "config map updates must land and be verified ahead of the application rollout."
            ),
            agent=AGENT_NAME,
            sources=sources,
        ))
    else:
        findings.append(Finding(
            id="CICD-010",
            title="Standard release path applies",
            severity=Severity.LOW,
            detail=(
                "No cross-service or infrastructure signals detected. The existing CI and deploy "
                "workflows should cover this change. Confirm test coverage before merge."
            ),
            agent=AGENT_NAME,
            sources=sources,
        ))

    deployment_sequence = [
        "Apply Terraform to provision the broker and verify it is reachable.",
        "Roll out the worker consumer that tolerates the new event.",
        "Apply the config map and environment changes.",
        "Roll out the API producer and enable publishing behind a feature flag.",
        "Verify queue lag and dead-letter metrics before removing the flag.",
    ] if state.signals.get("async_event") else [
        "Run CI, then roll out the standard deployment workflow.",
    ]

    rollback = [
        "Disable the producer feature flag first to stop new events.",
        "Drain or quarantine in-flight messages on the queue.",
        "Roll back producer, then consumer, in the reverse of deploy order.",
        "Reconcile order status for any events processed during the window.",
    ] if state.signals.get("async_event") else [
        "Roll back to the previous image using the standard deployment workflow.",
    ]

    prompt = (
        "SUBJECT: CI/CD and release risk\n"
        "KEYPOINTS: " + "; ".join(f.title.lower() for f in findings) + "\n"
    )
    narrative = llm.complete(
        system="You assess CI/CD and release risk for delivery teams.",
        prompt=prompt,
    ).text

    sections = [
        md.heading("CI/CD and Release Risk Agent", 2),
        narrative,
        md.heading("Release Risk Findings", 3),
        _render_findings(findings),
        md.heading("Deployment Sequencing", 3),
        md.numbered_list(deployment_sequence),
        md.heading("Rollback Considerations", 3),
        md.bullet_list(rollback),
    ]

    state.add_findings(findings)
    data = {
        "deployment_sequence": deployment_sequence,
        "rollback_considerations": rollback,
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
