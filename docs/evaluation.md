# Evaluation

The project ships a small golden case eval so output quality is measurable rather
than anecdotal. This matters for AI-assisted tooling: without evals, regressions
in prompts, retrieval or analysis go unnoticed.

## Approach

Each golden case in `evals/golden_cases.yaml` defines:

- a target repository
- an input (a markdown issue or a PR diff)
- a list of expected findings, each matched as a case-insensitive substring
- a `min_required` threshold for passing

The runner executes a full review in the configured provider mode (mock by
default), concatenates the generated documents and checks which expected findings
are present. It reports a simple pass or fail per case and overall.

## Expected findings for the event-driven case

- Async dependency
- Idempotency
- Contract tests
- Rollback complexity
- Queue lag monitoring
- ADR required
- Human approval required
- Retry handling
- Dead-letter handling
- Event schema versioning

## Running

```bash
ai-sdlc eval --cases ./evals/golden_cases.yaml
```

Example output:

```text
Evaluation summary
Case: event-driven-workflow-001
Passed findings: 10
Missing findings: 0
Result: PASS
```

The command exits non-zero if any case fails, so it can gate CI.

## Why substring matching

For an MVP, substring checks over deterministic output are simple, fast and
transparent. They make the intended findings explicit and easy to extend. They
catch coverage regressions but not quality, which is what the judge below adds.

## LLM-as-judge

Substring checks confirm that a finding is mentioned. They do not confirm that
the report addresses it well. The judge adds a qualitative score against a
rubric. Each case can define a `rubric` of criteria, for example risk coverage,
governance, actionability and observability. The judge scores each criterion from
0 to 2 and normalises to a 0 to 100 score with a pass threshold.

Run it with the `--judge` flag:

```bash
ai-sdlc eval --cases ./evals/golden_cases.yaml --judge
```

Example:

```text
Judge score: 100/100 (threshold 70, pass)
  - risk_coverage: 2/2 (Matched 3 of 4 rubric keywords.)
  - governance: 2/2 (Matched 2 of 2 rubric keywords.)
  - actionability: 2/2 (Matched 4 of 4 rubric keywords.)
  - observability: 2/2 (Matched 3 of 3 rubric keywords.)
```

The judge runs through the same provider abstraction. In mock mode it is a
deterministic rubric scorer keyed on per-criterion keywords, so it stays offline
and testable. With a real provider it asks the model to score each criterion and
validates the response through the same schema guardrail the agents use. When the
judge runs, a case passes only if both the substring coverage and the judge
threshold are met.

## Adding cases

Add a new entry under `cases` with a repo, an input and the findings you expect.
Keep findings phrased as stable substrings, and use `any_of` to accept more than
one wording.
