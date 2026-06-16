# Cost and Latency

This document explains how model selection, context size, caching, retrieval
limits and the human approval gate affect cost, latency and risk. The tool tracks
estimated tokens, estimated cost and per-agent timing in
`outputs/run-metrics.json` so these trade-offs are visible per run.

## Levers

### Model selection

Larger models raise answer quality but also cost and latency. A practical pattern
is tiering: a smaller, cheaper model for low risk changes and a larger model for
changes that touch architecture, security or data. The provider and model are set
through environment variables, so this can be policy-driven.

Indicative planning prices, keyed by model, live in
`ai_sdlc/tools/token_estimator.py`. Mock mode is treated as free and runs offline.

The `compare-models` command makes the trade-off concrete:

```bash
ai-sdlc compare-models --repo ./sample-enterprise-app --issue ./examples/issue-event-workflow.md
```

It runs the same review across model tiers and writes
`outputs/model-comparison.md` and `outputs/model-comparison.json` with measured
tokens, estimated cost, latency and the risk outcome, plus a recommendation:

```text
| Tier      | Model                     | Est cost USD | Latency ms | Critical risks |
| ---       | ---                       | ---          | ---        | ---            |
| Low tier  | claude-haiku-4-5-20251001 | 0.007629     | 2          | 1              |
| Mid tier  | claude-sonnet-4-6         | 0.022887     | 1          | 1              |
| High tier | claude-opus-4-8           | 0.114435     | 2          | 1              |
```

The recommendation logic escalates to a higher tier when the review surfaces
critical risk, because the cost of a missed architectural risk is larger than the
extra inference cost. In mock mode the token counts are identical across rows, so
the comparison isolates the pricing tier. With real provider keys, set the
provider per tier to capture real token, latency and quality differences.

### Context size

Cost scales with prompt tokens, and prompt tokens scale with retrieved context.
The retriever caps results at the top six chunks and truncates snippets. Sending
the whole repository would be slower and more expensive without improving the
finding quality, because the findings come from signal detection rather than from
the model.

### Caching

Repository context is relatively stable between runs. Prompt caching of stable
context (for example a system prompt plus a fixed repository summary) reduces
repeated prompt token cost when the same repo is reviewed many times. This is an
extension point: the mock path does not need it, and real providers expose it
through their APIs.

### Retrieval limits

`top_k` and snippet length are the main retrieval levers. Lower limits cut cost
and latency at the risk of missing context. Higher limits add cost for
diminishing returns once the relevant files are already included.

### Concurrency

The six agents run sequentially today, which keeps the code simple and the
metrics easy to read. They are independent enough that several could run in
parallel to cut wall-clock latency if a run becomes slow. This is a deliberate
MVP trade-off, not a limitation of the design.

## The human approval gate as a cost control

The most expensive failures are architectural mistakes found late. The approval
gate spends a little reviewer time early to avoid large rework, incident and
rollback costs later. In cost terms, the gate trades a small, predictable review
cost for a large, uncertain downstream cost.

## Reading the metrics

```json
{
  "estimated_prompt_tokens": 0,
  "estimated_completion_tokens": 0,
  "estimated_cost_usd": 0.0,
  "total_latency_ms": 0,
  "agent_timings_ms": { "context_retriever": 0 }
}
```

Use `total_latency_ms` and `agent_timings_ms` to find slow agents, and the token
and cost fields to track spend as you move from mock to a real provider.
