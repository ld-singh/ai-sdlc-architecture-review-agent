"""Context Retriever Agent.

Input contract:  ReviewState with input_text, repo_path and parsed diff files.
Output contract: AgentResult summarising retrieved repository context and the
                 detected change signals that downstream agents reason about.
"""

from __future__ import annotations

from ..llm import LLMClient
from ..models import AgentResult, ReviewState
from ..observability.metrics import StopWatch
from ..retrieval.retriever import RepositoryRetriever
from ..tools import markdown as md
from . import detect_signals

AGENT_NAME = "context_retriever"


def run(state: ReviewState, llm: LLMClient, retriever: RepositoryRetriever) -> AgentResult:
    watch = StopWatch()

    query = state.combined_text
    state.retrieved = retriever.retrieve(query, top_k=6)
    state.signals = detect_signals(state.combined_text)

    changed_files = [f.path for f in state.diff_files]
    active_signals = [name for name, present in state.signals.items() if present]

    prompt = (
        f"SUBJECT: the {state.input_type} under review\n"
        f"KEYPOINTS: retrieved {len(state.retrieved)} repository context chunks; "
        f"detected signals {', '.join(active_signals) or 'none'}\n"
    )
    narrative = llm.complete(
        system="You summarise repository context for an architecture review.",
        prompt=prompt,
    ).text

    sections = [
        md.heading("Context Retriever Agent", 2),
        narrative,
        md.heading("Retrieved Context", 3),
        _render_context(state),
        md.heading("Detected Change Signals", 3),
        md.bullet_list(_render_signals(state.signals)) if active_signals else "- No notable change signals detected.",
    ]
    if changed_files:
        sections.append(md.heading("Files Changed In Diff", 3))
        sections.append(md.bullet_list(changed_files))

    data = {
        "indexed_files": retriever.file_count,
        "retrieved_chunks": len(state.retrieved),
        "signals": state.signals,
        "changed_files": changed_files,
        "context_sources": sorted({c.path for c in state.retrieved}),
    }

    return AgentResult(
        name=AGENT_NAME,
        markdown=md.join_sections(sections),
        data=data,
        findings=[],
        duration_ms=watch.elapsed_ms(),
    )


def _render_context(state: ReviewState) -> str:
    if not state.retrieved:
        return "_No repository context retrieved._"
    rows = [[c.path, f"{c.score:.3f}"] for c in state.retrieved]
    return md.table(["Source file", "Relevance score"], rows)


def _render_signals(signals: dict[str, bool]) -> list[str]:
    labels = {
        "async_event": "Asynchronous or event-driven change detected.",
        "infra_change": "Infrastructure (Terraform) change detected.",
        "k8s_change": "Kubernetes manifest or configuration change detected.",
        "cicd_change": "CI/CD workflow change detected.",
        "config_secret_change": "Configuration or secret change detected.",
        "schema_change": "Schema, payload or contract change detected.",
        "data_change": "Data or database migration change detected.",
    }
    return [labels[name] for name, present in signals.items() if present and name in labels]
