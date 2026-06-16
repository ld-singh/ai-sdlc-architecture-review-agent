"""Orchestration backends for the agent graph.

The agents are defined as an ordered list of nodes that mutate a shared
`ReviewState`. Two backends run that list:

- SequentialOrchestrator: a plain loop. No dependency, always available.
- LangGraphOrchestrator: builds an equivalent LangGraph StateGraph when the
  optional `langgraph` package is installed.

The node list is the single source of truth, so swapping backends does not touch
the agents. `get_orchestrator("auto")` prefers LangGraph when present and falls
back to the sequential loop, which keeps offline runs working with no extra
install. The backend that actually ran is recorded in the run metrics.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypedDict

from .models import ReviewState


class GraphState(TypedDict):
    """Single-channel state carried through the LangGraph graph.

    Defined at module scope so its annotations resolve against module globals.
    The module uses `from __future__ import annotations`, so LangGraph resolves
    the `Any` hint through `get_type_hints`, which needs `Any` importable here.
    """

    state: Any


@dataclass
class Node:
    """A named pipeline step that mutates the shared review state in place."""

    name: str
    run: Callable[[ReviewState], None]


class SequentialOrchestrator:
    """Runs the nodes in order with a simple loop."""

    name = "sequential"

    def run(self, state: ReviewState, nodes: list[Node]) -> ReviewState:
        for node in nodes:
            node.run(state)
        return state


class LangGraphOrchestrator:
    """Runs the same nodes through a LangGraph StateGraph.

    The graph is a linear chain that mirrors the sequential pipeline. The shared
    `ReviewState` is carried as a single channel and mutated in place by each
    node, so the result is identical to the sequential backend. Building the
    graph proves the orchestration can move to LangGraph without changing agents.
    """

    name = "langgraph"

    def __init__(self) -> None:
        # Import here so the dependency stays optional. Raises if not installed.
        from langgraph.graph import StateGraph  # type: ignore  # noqa: F401

    def run(self, state: ReviewState, nodes: list[Node]) -> ReviewState:
        from langgraph.graph import END, START, StateGraph  # type: ignore

        def make_node(node: Node) -> Callable[[GraphState], GraphState]:
            def _invoke(payload: GraphState) -> GraphState:
                node.run(payload["state"])
                return {"state": payload["state"]}

            return _invoke

        builder = StateGraph(GraphState)
        for node in nodes:
            builder.add_node(node.name, make_node(node))
        builder.add_edge(START, nodes[0].name)
        for current, nxt in zip(nodes, nodes[1:]):
            builder.add_edge(current.name, nxt.name)
        builder.add_edge(nodes[-1].name, END)

        compiled = builder.compile()
        # Nodes mutate the shared object in place; we return our own reference so
        # the result does not depend on how LangGraph threads channel values.
        compiled.invoke({"state": state})
        return state


def get_orchestrator(name: str = "auto"):
    """Return an orchestrator instance for the requested backend.

    "auto" prefers LangGraph when installed and falls back to sequential.
    "langgraph" forces LangGraph and surfaces an error if it is missing.
    Anything else uses the sequential backend.
    """

    requested = (name or "auto").lower()
    if requested in ("auto", "langgraph"):
        try:
            return LangGraphOrchestrator()
        except Exception:
            if requested == "langgraph":
                raise RuntimeError(
                    "AI_SDLC_ORCHESTRATOR=langgraph but the langgraph package is not "
                    "installed. Install with: pip install '.[langgraph]'"
                )
    return SequentialOrchestrator()
