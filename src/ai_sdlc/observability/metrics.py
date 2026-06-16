"""Run metrics collection and a small timing helper.

`RunMetrics` matches the documented JSON shape so downstream tooling and the
eval harness can rely on a stable schema.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

AGENT_KEYS = [
    "context_retriever",
    "architecture_impact",
    "cicd_release_risk",
    "security_governance",
    "testing_strategy",
    "adr_pr_comment",
]


@contextmanager
def timed():
    """Context manager yielding a callable that returns elapsed milliseconds."""

    start = time.perf_counter()
    elapsed = {"ms": 0}

    def read() -> int:
        return elapsed["ms"]

    try:
        yield read
    finally:
        elapsed["ms"] = int((time.perf_counter() - start) * 1000)


class StopWatch:
    """Explicit stopwatch for measuring a code block."""

    def __init__(self) -> None:
        self._start = time.perf_counter()

    def elapsed_ms(self) -> int:
        return int((time.perf_counter() - self._start) * 1000)


@dataclass
class RunMetrics:
    run_id: str
    input_type: str
    model_provider: str
    agents_executed: int = 0
    retrieved_chunks: int = 0
    estimated_prompt_tokens: int = 0
    estimated_completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    total_latency_ms: int = 0
    critical_risks: int = 0
    human_approval_required: bool = True
    model_name: str = ""
    orchestrator: str = ""
    retriever: str = ""
    structured_calls: int = 0
    guardrail_fallbacks: int = 0
    agent_timings_ms: dict[str, int] = field(
        default_factory=lambda: {key: 0 for key in AGENT_KEYS}
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "input_type": self.input_type,
            "model_provider": self.model_provider,
            "model_name": self.model_name,
            "orchestrator": self.orchestrator,
            "retriever": self.retriever,
            "agents_executed": self.agents_executed,
            "retrieved_chunks": self.retrieved_chunks,
            "estimated_prompt_tokens": self.estimated_prompt_tokens,
            "estimated_completion_tokens": self.estimated_completion_tokens,
            "estimated_cost_usd": self.estimated_cost_usd,
            "total_latency_ms": self.total_latency_ms,
            "critical_risks": self.critical_risks,
            "human_approval_required": self.human_approval_required,
            "structured_calls": self.structured_calls,
            "guardrail_fallbacks": self.guardrail_fallbacks,
            "agent_timings_ms": dict(self.agent_timings_ms),
        }
