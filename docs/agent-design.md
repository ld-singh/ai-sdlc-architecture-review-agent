# Agent Design

The workflow is a small multi-agent graph. Each agent is a plain function with an
explicit input contract (the shared `ReviewState` plus an `LLMClient`) and an
explicit output contract (`AgentResult`). Agents append findings to the shared
state and return structured Markdown plus JSON-friendly data and a timing.

## Shared state

`ReviewState` (`ai_sdlc/models.py`) carries:

- input type, input text and parsed diff files
- retrieved repository chunks
- detected change signals
- accumulated findings
- per-agent results

## Agents

### 1. Context Retriever Agent

- Input: the review state and a repository retriever.
- Work: retrieves the top repository chunks for the input and detects change
  signals (async, infra, k8s, ci/cd, config or secret, schema, data).
- Output: a context summary, a ranked source table and the detected signals.

### 2. Architecture Impact Agent

- Input: state with signals and retrieved context.
- Work: this is the one node wired to genuine LLM reasoning. It builds a prompt
  from the retrieved context and the input, then requests structured findings
  through `llm.complete_json` with the `FINDINGS_SCHEMA` guardrail. It raises
  architecture findings such as new async dependency, idempotency, event schema
  versioning, retry and dead-letter handling and queue lag monitoring, and lists
  affected components and observability requirements.
- Output: findings, affected components, observability requirements, plus a
  structured-output provenance record (provider, attempts, fallback used).

#### Structured output and the schema guardrail

The agent computes a deterministic baseline first. That baseline is passed to
`complete_json` as the fallback. In mock mode the baseline is returned directly,
which keeps the demo offline and the evals reproducible. With a real provider,
the model is asked for JSON, the response is parsed leniently (code fences and
surrounding prose are tolerated), and the payload is validated against the
schema. On a validation failure the prompt is retried with the specific errors,
up to a bounded number of attempts. If every attempt fails, the deterministic
baseline is used and `guardrail_fallbacks` is incremented in the run metrics. The
report records which path produced the findings. The validator lives in
`ai_sdlc/guardrails.py` and supports a small JSON-Schema subset with no extra
dependency.

### 3. CI/CD and Release Risk Agent

- Input: state with signals.
- Work: raises deployment sequencing, rollback complexity, pipeline test gates
  and broker provisioning findings. Produces a deployment sequence and rollback
  steps.
- Output: findings, deployment sequence, rollback considerations.

### 4. Security and Governance Agent

- Input: state with prior findings.
- Work: raises credential, transport, data classification and ADR findings.
  Enforces the governance gate: any high or critical finding sets human approval
  required and adds a critical governance finding.
- Output: findings, governance controls and the approval recommendation.

### 5. Testing Strategy Agent

- Input: state with signals.
- Work: defines test levels and required test cases such as contract tests,
  idempotency tests and retry or dead-letter tests.
- Output: test levels and testing findings.

### 6. ADR and PR Comment Agent

- Input: state with all findings populated.
- Work: drafts an ADR, a concise PR review comment, open questions and a
  recommendation. Reflects the human approval gate.
- Output: ADR markdown, PR comment markdown, open questions and recommendation.

## Finding severity and the approval gate

Findings carry a severity. Any finding at high or critical severity sets
`human_approval_required` on the state. Critical findings are also counted in run
metrics. This is how the tool keeps a human in the loop. See
[security-model.md](security-model.md).

## Why a deterministic baseline exists

Every agent has a deterministic baseline derived from signal detection. For the
five deterministic agents the baseline is the output. For the Architecture Impact
Agent the baseline is the guardrail fallback, and a real model can enrich it when
configured. The baseline guarantees stable risk coverage for the same input,
which is what makes the golden case evals meaningful, while the structured-output
path demonstrates that real model reasoning can be added safely. See
[evaluation.md](evaluation.md).
