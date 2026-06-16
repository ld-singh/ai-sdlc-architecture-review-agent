"""Shared data structures for the AI-SDLC review workflow.

These dataclasses define explicit input and output contracts between agents.
Everything is JSON-serialisable through `to_dict` helpers so decision logs and
metrics can be written deterministically.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    """Risk severity for a finding. Critical findings force a human approval gate."""

    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class Finding:
    """A single observation raised by an agent."""

    id: str
    title: str
    severity: Severity
    detail: str
    agent: str
    sources: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "severity": self.severity.value,
            "detail": self.detail,
            "agent": self.agent,
            "sources": list(self.sources),
        }


@dataclass
class RetrievedChunk:
    """A ranked snippet of repository context."""

    path: str
    score: float
    text: str

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "score": round(self.score, 4), "text": self.text}


@dataclass
class DiffFile:
    """A single file touched by a pull request diff."""

    path: str
    added_lines: int = 0
    removed_lines: int = 0
    added_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "added_lines": self.added_lines,
            "removed_lines": self.removed_lines,
        }


@dataclass
class AgentResult:
    """Output contract returned by every agent node."""

    name: str
    markdown: str
    data: dict[str, Any] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    duration_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "duration_ms": self.duration_ms,
            "data": self.data,
            "findings": [f.to_dict() for f in self.findings],
        }


@dataclass
class ReviewState:
    """Mutable shared state passed through the agent graph."""

    run_id: str
    input_type: str  # "issue" or "pr"
    input_text: str
    repo_path: str
    provider: str
    model_name: str
    diff_files: list[DiffFile] = field(default_factory=list)
    retrieved: list[RetrievedChunk] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    agent_results: dict[str, AgentResult] = field(default_factory=dict)
    signals: dict[str, bool] = field(default_factory=dict)

    @property
    def combined_text(self) -> str:
        """All analysed text: the input plus added diff lines."""

        diff_text = "\n".join(f.added_text for f in self.diff_files)
        return f"{self.input_text}\n{diff_text}"

    def add_findings(self, findings: list[Finding]) -> None:
        self.findings.extend(findings)

    @property
    def critical_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.CRITICAL)

    @property
    def human_approval_required(self) -> bool:
        return any(
            f.severity in (Severity.CRITICAL, Severity.HIGH) for f in self.findings
        )
