"""Agent nodes for the AI-SDLC review workflow.

Each agent has an explicit input contract (the shared `ReviewState` plus an
`LLMClient`) and an explicit output contract (`AgentResult`). Agents derive
findings from deterministic analysis so the workflow is reproducible. The LLM is
used for narrative summarisation only, which keeps mock mode testable.
"""

from __future__ import annotations

SIGNAL_KEYWORDS: dict[str, list[str]] = {
    "async_event": [
        "event", "publish", "consume", "async", "asynchronous", "queue",
        "topic", "message", "broker", "kafka", "sqs", "sns", "rabbitmq",
        "pubsub", "ordercreated",
    ],
    "infra_change": ["terraform", ".tf", "infra/", "aws_", "resource \""],
    "k8s_change": ["k8s", "kubernetes", "deployment.yaml", "configmap", "replicas"],
    "cicd_change": [".github/workflows", "ci.yaml", "deploy.yaml", "workflow", "pipeline"],
    "config_secret_change": [
        "secret", "credential", "api_key", "env:", "environment", "configmap", "config map",
    ],
    "schema_change": ["schema", "payload", "version", "contract", "ordercreated"],
    "data_change": ["migration", "database", "table", "ddl", "schema change"],
}


def detect_signals(text: str) -> dict[str, bool]:
    lowered = text.lower()
    return {
        signal: any(keyword in lowered for keyword in keywords)
        for signal, keywords in SIGNAL_KEYWORDS.items()
    }
