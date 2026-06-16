"""Architecture Impact Agent.

Input contract:  ReviewState with detected signals and retrieved context.
Output contract: AgentResult with architecture findings, affected components and
                 observability requirements.

This agent is the one node wired to genuine LLM reasoning. It builds a real
prompt from the retrieved context and asks the model for structured findings
through `llm.complete_json`. A schema guardrail validates the response and
retries on failure. The deterministic baseline below doubles as the guardrail
fallback, so the agent always returns a complete, schema-valid result and mock
mode stays offline and reproducible.
"""

from __future__ import annotations

from ..guardrails import FINDINGS_SCHEMA
from ..llm import LLMClient
from ..models import AgentResult, Finding, ReviewState, Severity
from ..observability.metrics import StopWatch
from ..tools import markdown as md

AGENT_NAME = "architecture_impact"

_SYSTEM = (
    "You are a senior solutions architect reviewing a proposed change to an "
    "enterprise service platform. Identify architecture impact findings with a "
    "severity, the affected components and the observability requirements. Be "
    "specific and conservative. Do not invent infrastructure that is not implied "
    "by the change or the repository context."
)


def run(state: ReviewState, llm: LLMClient) -> AgentResult:
    watch = StopWatch()

    baseline = _baseline_payload(state)
    prompt = _build_prompt(state)

    result = llm.complete_json(
        system=_SYSTEM,
        prompt=prompt,
        schema=FINDINGS_SCHEMA,
        fallback=baseline,
    )
    payload = result.payload

    findings = _findings_from_payload(payload)
    affected = payload.get("affected_components") or baseline["affected_components"]
    observability = (
        payload.get("observability_requirements") or baseline["observability_requirements"]
    )

    provenance = (
        "Findings produced by the deterministic baseline."
        if llm.provider == "mock"
        else (
            "Findings produced by the language model, validated against the findings "
            "schema."
            if not result.used_fallback
            else "Model output failed the schema guardrail. Deterministic baseline used."
        )
    )

    narrative = llm.complete(
        system="You are a solutions architect assessing architecture impact.",
        prompt=(
            "SUBJECT: the architecture impact of the change\n"
            "KEYPOINTS: " + "; ".join(f.title.lower() for f in findings) + "\n"
        ),
    ).text

    sections = [
        md.heading("Architecture Impact Agent", 2),
        narrative,
        f"_Source: {provenance}_",
        md.heading("Affected Components", 3),
        md.bullet_list(affected),
        md.heading("Architecture Findings", 3),
        _render_findings(findings),
        md.heading("Observability Requirements", 3),
        md.bullet_list(observability),
    ]

    state.add_findings(findings)
    data = {
        "affected_components": affected,
        "observability_requirements": observability,
        "findings": [f.to_dict() for f in findings],
        "structured_output": {
            "used_fallback": result.used_fallback,
            "attempts": result.attempts,
            "provider": llm.provider,
        },
    }
    return AgentResult(
        name=AGENT_NAME,
        markdown=md.join_sections(sections),
        data=data,
        findings=findings,
        duration_ms=watch.elapsed_ms(),
    )


def _build_prompt(state: ReviewState) -> str:
    context_lines = []
    for chunk in state.retrieved[:5]:
        snippet = chunk.text.strip().replace("\n", " ")
        if len(snippet) > 300:
            snippet = snippet[:300] + " ..."
        context_lines.append(f"- {chunk.path}: {snippet}")
    signals = [name for name, present in state.signals.items() if present]
    changed = [f.path for f in state.diff_files]
    return (
        f"Change input type: {state.input_type}.\n"
        f"Detected signals: {', '.join(signals) or 'none'}.\n"
        f"Changed files: {', '.join(changed) or 'not provided'}.\n\n"
        "Repository context (ranked):\n"
        + ("\n".join(context_lines) or "- none retrieved")
        + "\n\nInput under review:\n"
        + state.input_text[:2000]
        + "\n\nReturn findings, affected_components and observability_requirements."
    )


def _findings_from_payload(payload: dict) -> list[Finding]:
    findings: list[Finding] = []
    for item in payload.get("findings", []):
        findings.append(
            Finding(
                id=str(item.get("id", "ARCH-000")),
                title=str(item.get("title", "Architecture finding")),
                severity=Severity(str(item.get("severity", "medium"))),
                detail=str(item.get("detail", "")),
                agent=AGENT_NAME,
                sources=[str(s) for s in item.get("sources", [])],
            )
        )
    return findings


def _baseline_payload(state: ReviewState) -> dict:
    """Deterministic analysis. Used directly in mock mode and as the guardrail fallback."""

    sources = _context_sources(state)
    findings: list[dict] = []
    if state.signals.get("async_event"):
        findings = [
            {
                "id": "ARCH-001",
                "title": "New asynchronous dependency introduced",
                "severity": "high",
                "detail": (
                    "The change introduces an async dependency between the API producer and "
                    "the worker consumer through a message broker. This adds an eventual "
                    "consistency boundary and a new failure mode that did not exist in the "
                    "synchronous baseline."
                ),
                "sources": sources,
            },
            {
                "id": "ARCH-002",
                "title": "Consumer idempotency required",
                "severity": "high",
                "detail": (
                    "At-least-once delivery means the worker can receive duplicate events. "
                    "Idempotency is required on the consumer, for example a processed-event "
                    "table keyed by event id, so re-delivery does not corrupt order status."
                ),
                "sources": sources,
            },
            {
                "id": "ARCH-003",
                "title": "Event schema versioning and contract ownership",
                "severity": "high",
                "detail": (
                    "The OrderCreated event becomes a shared contract. Event schema versioning "
                    "(for example a schema_version field and additive-only evolution) is needed "
                    "so producer and consumer can deploy independently without breaking parsing."
                ),
                "sources": sources,
            },
            {
                "id": "ARCH-004",
                "title": "Retry handling and dead-letter handling",
                "severity": "high",
                "detail": (
                    "Failed event processing needs explicit retry handling with bounded attempts "
                    "and backoff, plus dead-letter handling so poison messages are isolated for "
                    "inspection rather than blocking the queue."
                ),
                "sources": sources,
            },
            {
                "id": "ARCH-005",
                "title": "Queue lag monitoring required",
                "severity": "medium",
                "detail": (
                    "Asynchronous processing hides backpressure. Queue lag monitoring (consumer "
                    "lag, queue depth and oldest-message age) is required to detect when the "
                    "worker falls behind producer throughput."
                ),
                "sources": sources,
            },
        ]
    else:
        findings = [
            {
                "id": "ARCH-010",
                "title": "Localised change with limited architecture impact",
                "severity": "low",
                "detail": (
                    "No async, schema or cross-service signals were detected. Architecture impact "
                    "appears localised. Confirm there is no hidden coupling before sign-off."
                ),
                "sources": sources,
            }
        ]

    observability = (
        [
            "Queue lag monitoring: consumer lag, queue depth and oldest-message age.",
            "Producer publish success and failure rates with alerting on error spikes.",
            "Consumer processing latency and dead-letter queue size.",
            "End-to-end order status reconciliation metric for eventual consistency drift.",
        ]
        if state.signals.get("async_event")
        else ["Standard service level indicators: request rate, error rate and latency."]
    )

    return {
        "findings": findings,
        "affected_components": _affected_components(state),
        "observability_requirements": observability,
    }


def _affected_components(state: ReviewState) -> list[str]:
    components = []
    if state.signals.get("async_event"):
        components.append("API service (event producer).")
        components.append("Worker service (event consumer).")
        components.append("Message broker or queue (new infrastructure dependency).")
    if state.signals.get("k8s_change"):
        components.append("Kubernetes deployments and config map.")
    if state.signals.get("infra_change"):
        components.append("Terraform-managed infrastructure.")
    if state.signals.get("cicd_change"):
        components.append("CI and deployment workflows.")
    changed = [f.path for f in state.diff_files]
    if changed:
        components.append("Files touched by the diff: " + ", ".join(changed) + ".")
    return components or ["No clearly affected components detected."]


def _context_sources(state: ReviewState) -> list[str]:
    return sorted({c.path for c in state.retrieved})[:4]


def _render_findings(findings: list[Finding]) -> str:
    rows = [[f.id, f.title, f.severity.value] for f in findings]
    return md.table(["ID", "Finding", "Severity"], rows)
