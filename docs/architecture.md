# Architecture

This document describes how the AI-SDLC architecture review agent is built and
how data flows through it.

It is an agentic multi-agent system that uses Retrieval Augmented Generation (RAG)
for grounding. The flow below shows the agent graph with the RAG stages inside it:
retrieve relevant context, augment the agent prompts with it, then have the agents
reason and generate the decision pack. Retrieval is the grounding step; the agents
are where the reasoning happens.

## High level flow

```mermaid
flowchart TB
    A[Input: issue, PR diff, or live PR] --> R3

    subgraph RETRIEVE[Retrieve - the R in RAG]
        K[Knowledge: code, ADRs, runbooks, CI/CD, infra] --> R1[Load and chunk]
        R1 --> R2[Index: TF-IDF or vector + FAISS]
        R2 --> R3[Rank top context chunks]
    end

    subgraph GENERATE[Augment and generate - multi-agent reasoning]
        D[Context Retriever Agent] --> E[Architecture Impact Agent]
        E --> F[CI/CD and Release Risk Agent]
        F --> G[Security and Governance Agent]
        G --> H[Testing Strategy Agent]
        H --> I[ADR and PR Comment Agent]
    end

    R3 -->|context injected into prompts| D
    I --> J[Decision pack in outputs/]
    J --> KK[Human approval gate]
```

The orchestrator that runs the agent chain is pluggable (sequential loop or
LangGraph). See the orchestrator section below.

## Components

- CLI (`ai_sdlc/main.py`): parses commands, loads settings, runs the workflow
  and writes outputs. The default provider is mock so it runs offline.
- Configuration (`ai_sdlc/config.py`): reads environment variables and an
  optional local .env file with no external dependency.
- Retrieval (`ai_sdlc/retrieval`): loads a fixed set of repository globs and
  chunks text. Two interchangeable retrievers implement one interface: a
  pure-Python TF-IDF ranker (default) and a vector retriever that embeds chunks
  and ranks by cosine similarity, with an optional FAISS backend. The vector path
  is offline by default through a local hashing embedder.
- Input sources (`ai_sdlc/sources`): local files first, plus a read-only GitHub
  adapter that fetches a PR diff through `gh pr diff`. It never writes.
- LLM abstraction (`ai_sdlc/llm.py`): mock, openai and anthropic modes behind a
  `complete` method for narrative and a `complete_json` method for structured
  output. Both report estimated token usage. `complete_json` applies a schema
  guardrail with retries and a deterministic fallback.
- Guardrails (`ai_sdlc/guardrails.py`): a small JSON-Schema subset validator and
  lenient JSON parsing, plus the agent and judge schemas. No extra dependency.
- Agents (`ai_sdlc/agents`): six nodes, each with explicit input and output
  contracts. The Architecture Impact Agent calls a real model through the schema
  guardrail. The other five use deterministic analysis. Each agent has a
  deterministic baseline, which keeps mock mode reproducible.
- Benchmarks (`ai_sdlc/benchmarks.py`): runs the same review across model tiers
  and reports cost, latency and a tier recommendation.
- Orchestrator (`ai_sdlc/orchestrator.py`): the agents are an ordered node list.
  A sequential loop runs it by default. A LangGraph backend runs the same nodes
  through a StateGraph when LangGraph is installed. `ai_sdlc/graph.py` builds the
  node list, runs the chosen backend, assembles the decision pack and computes
  run metrics. The backend that ran is recorded in the metrics.
- Observability (`ai_sdlc/observability/metrics.py`): per-agent timing and a
  stable run metrics schema.
- Evals (`ai_sdlc/evals/runner.py`): runs golden cases and checks that generated
  documents contain the expected findings.

## Orchestrator backends

The agents are defined once as an ordered node list. Two backends execute it:

- Sequential: a plain loop. No dependency, the default offline path, and the
  clearest thing to read and test.
- LangGraph: builds an equivalent StateGraph and runs the same nodes. This proves
  the orchestration can move to a named framework without changing the agents.

`get_orchestrator("auto")` prefers LangGraph when installed and otherwise falls
back to the loop, so installing LangGraph is never required to run the project.
This is the deliberate position on framework lock-in: adopt the framework behind
a small interface, keep a dependency-free fallback. See
[agent-design.md](agent-design.md) for the agent contracts.

## Determinism

Each agent has a deterministic baseline derived from signal detection over the
input and retrieved context. In mock mode the baseline is the output and the
narrative is deterministic too, which makes the output stable enough to evaluate
with golden cases. With a real provider, the Architecture Impact Agent can enrich
its baseline through the guarded structured-output path, and the baseline remains
the safe fallback. See [evaluation.md](evaluation.md).

## Extension points

- GitHub integration: the read-only `sources/github.py` adapter fetches a PR diff
  with `gh`. A future write adapter (posting a comment) would sit behind the human
  approval gate. The agents do not care where the text came from.
- Semantic retrieval: the vector retriever takes any `Embedder`. Replace the local
  hashing embedder with sentence-transformers or a provider embedding API for true
  semantic search, with no change to the agents.
- Orchestration: `AI_SDLC_ORCHESTRATOR=langgraph` runs the LangGraph backend.
- Real providers: set `AI_SDLC_LLM_PROVIDER` to openai or anthropic and supply a
  key. The mock path remains the default for offline runs.
