# Demo Script

A short, repeatable walkthrough for showing the tool in a review or interview
setting. Total time is about five minutes. Everything runs offline in mock mode.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## 1. Frame the problem (30 seconds)

Explain the positioning: this is not a chatbot and not an autonomous coding
agent. The goal is safer AI-assisted delivery: earlier architecture risk
detection, clearer trade-offs and stronger governance, with a human owning the
decision.

## 2. Review a GitHub issue (90 seconds)

```bash
ai-sdlc review-issue --repo ./sample-enterprise-app --issue ./examples/issue-event-workflow.md
```

Point out the console summary: six agents executed, retrieved chunks, critical
risk count, latency and the human approval banner.

Open `outputs/architecture-impact-report.md` and walk the sections: executive
summary, retrieved context (the files that influenced the decision), architecture
impact, CI/CD and release impact, security and governance, testing, observability,
cost and latency, rollback, open questions, recommendation and the human approval
decision.

## 3. Review a pull request diff (60 seconds)

```bash
ai-sdlc review-pr --repo ./sample-enterprise-app --diff ./examples/pr-event-workflow.diff
```

Show that a diff input reaches the same risk coverage as the issue input. Open
`outputs/pr-review-comment.md` and note that it is a draft awaiting human
approval, not something the tool posts.

## 4. Show the artifacts (60 seconds)

- `outputs/adr-draft.md`: a proper ADR with status, context, decision,
  consequences, risks, alternatives and operational considerations.
- `outputs/test-plan.md`: test levels and required test cases.
- `outputs/decision-log.json`: the audit record with findings and the approval
  decision.
- `outputs/run-metrics.json`: tokens, cost and per-agent timing.

## 5. Show the evals (50 seconds)

```bash
ai-sdlc eval --cases ./evals/golden_cases.yaml
ai-sdlc eval --cases ./evals/golden_cases.yaml --judge
```

Explain the two layers: substring golden cases catch coverage regressions, and
the LLM-as-judge scores each report against a rubric for quality. Both run
offline in mock mode and exit non-zero on failure, so they can gate CI.

## 6. Show the cost and latency trade-off (40 seconds)

```bash
ai-sdlc compare-models --repo ./sample-enterprise-app --issue ./examples/issue-event-workflow.md
```

Walk the table in `outputs/model-comparison.md`: same workload, three model
tiers, and a recommendation that escalates to a larger model when the review
surfaces critical risk. This is the model selection judgment, shown with numbers.

Then open `outputs/architecture-impact-report.md` and point at the provenance
line under the architecture section: it states whether the findings came from the
model (validated by the schema guardrail) or the deterministic baseline.

## 7. Close (20 seconds)

Restate the value: earlier risk detection, clearer trade-offs, an audit trail and
a human-owned decision. Then point at the roadmap in the README for what comes
next.
