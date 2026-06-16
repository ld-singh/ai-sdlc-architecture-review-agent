# Integration: how this works in a real organization

This document is the practitioner view of running the tool for real. It covers the
RAG corpus (where context comes from), the CI/CD integration (where the tool
runs), and the controls that keep a human in charge.

## 1. The RAG corpus: where context comes from

The tool is a Retrieval Augmented Generation system. Its answer quality depends on
what it can retrieve. In the demo the corpus is the sample repository. In a real
org the corpus is wider, and the retriever interface (`src/ai_sdlc/retrieval/`) is
the single seam where sources plug in.

Typical sources and where they live:

| Knowledge | Common home | Why it matters to a review |
| --- | --- | --- |
| Code and config | The repository | The change itself and its blast radius |
| ADRs | Repo (docs-as-code), mirrored to the wiki | Prior decisions and constraints |
| Runbooks | Confluence, Notion, Backstage TechDocs | Deployment and rollback reality |
| CI/CD, Terraform, k8s | The repository | Release and infrastructure impact |
| Standards and policies | Confluence, Notion | Governance and security rules |

### Docs-as-code vs the wiki

A practical split that mature teams use:

- ADRs live in the repo as markdown. They are coupled to code, reviewed in the
  same pull request and versioned at the exact commit under review.
- Runbooks live in the wiki, because on-call people browse and edit them there.

The risk is dual storage drift: a page in Confluence and a copy in the repo slowly
disagree. Pick one source of truth per document and mirror the other read-only.

### Adding a wiki source

Confluence or Notion become additional source adapters, mirroring the read-only
GitHub adapter in `src/ai_sdlc/sources/`. Each adapter does three things and
returns the same shape the file loader already returns:

1. Fetch pages from a scoped space or database through the product API.
2. Normalize the page body to plain text, keeping its title, URL and last-updated.
3. Feed it into the existing chunker and retriever. No agent changes.

Production concerns to design for:

- Ingest on a schedule into an index, do not fetch live on every run. Use the page
  version or last-modified for incremental sync.
- Cite deep links. Store each page URL so the report links back to the source, not
  a file path. This is what makes the output trustworthy.
- Show freshness. Display each cited document's last-updated date so reviewers can
  judge stale context.
- Respect access control. Do not surface a page the requesting team cannot see.
  Either index only non-sensitive spaces, or filter results by the requester.
- Treat data egress as a decision. With a real model provider, retrieved content
  leaves your network. Classify it against policy first.

### Or reuse an existing index

At larger scale, many orgs do not want another crawler. Point the retriever at an
existing permission-aware index instead: Backstage and TechDocs, or an enterprise
search platform that already indexes Confluence, Notion and Slack. The tool then
queries that API and receives snippets with links.

## 2. The CI/CD integration: where the tool runs

The tool runs as an automated architecture reviewer on every pull request. It is a
pipeline step, not a person running a command.

Sequence on a pull request. Steps are numbered. A solid arrow is a request, a
dashed arrow is the response to it.

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer
    participant PR as Pull request
    participant CI as CI/CD pipeline
    participant Tool as ai-sdlc reviewer
    participant KB as RAG corpus
    actor Rev as Human reviewer

    Dev->>PR: Open or update a pull request
    PR->>CI: Trigger the pipeline
    CI->>Tool: Run review-pr on the diff
    Tool->>KB: Retrieve repo and docs context
    KB-->>Tool: Ranked context chunks
    Tool-->>CI: Decision pack, metrics and risk level
    CI->>PR: Post advisory draft comment and set a status check
    PR->>Rev: Notify reviewer (review requested)
    Rev->>PR: Read the advisory comment and decision pack

    alt Risk is HIGH or CRITICAL
        Note over PR,Rev: AI gate is BLOCKING: a named architecture reviewer must approve
        Rev->>PR: Review the architecture risks, approve or request changes
        Dev->>PR: Merge only after approval and green checks
    else Risk is LOW
        Note over PR,Rev: AI gate is ADVISORY: standard peer review still applies
        Rev->>PR: Normal code review, approve or request changes
        Dev->>PR: Merge after approval and green checks
    end
```

A human reviewer always reads the change. The risk level does not decide whether a
human reviews, it decides whether the AI adds a mandatory gate. High or critical
risk makes the status check blocking, so the merge waits for a named architecture
approval. Low risk leaves the check advisory, and standard peer review still
applies. The tool never merges or approves. It informs the gate; a human owns the
outcome.

### Example: GitHub Actions

This is illustrative. The review step is advisory and read-only. Posting a comment
and gating merge are pipeline responsibilities, kept separate from the tool.

```yaml
name: architecture-review
on:
  pull_request:
    types: [opened, synchronize, reopened]

jobs:
  ai-sdlc-review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install the reviewer
        run: pip install -e .

      - name: Run the architecture review
        env:
          AI_SDLC_LLM_PROVIDER: anthropic
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
          ANTHROPIC_MODEL: claude-haiku-4-5-20251001
        run: |
          ai-sdlc review-pr \
            --repo . \
            --pr ${{ github.event.pull_request.number }} \
            --github-repo ${{ github.repository }}

      - name: Publish the decision pack
        uses: actions/upload-artifact@v4
        with:
          name: architecture-decision-pack
          path: outputs/

      # A follow-on step (omitted) reads outputs/run-metrics.json and
      # outputs/pr-review-comment.md to post a draft comment and set a status
      # check. If human_approval_required is true, it requires a named reviewer
      # before merge. The tool never approves or merges on its own.
```

### Model tiering in the pipeline

Cost scales with how often the pipeline runs. A practical pattern is tiering: a
cheap model for every PR, escalated to a larger model when the review surfaces
critical risk. The `compare-models` command and `run-metrics.json` give the
numbers behind that policy. See [cost-latency.md](cost-latency.md).

### Beyond GitHub

The same shape works in GitLab CI, Jenkins, Azure DevOps or Buildkite. The tool is
a CLI that reads a diff and writes a decision pack, so any pipeline that can run a
Python command can host it.

## 3. The controls that keep a human in charge

- The tool is read-only. It fetches and analyses; it never merges, deploys or
  comments by itself.
- High or critical findings set `human_approval_required` and demand a named
  reviewer before merge.
- Every run writes `decision-log.json`, an audit record of inputs, retrieved
  sources, findings and the approval decision.
- Any future write action (auto-posting a comment after approval) must stay behind
  that gate and be added deliberately.

This is the line between a developer convenience and an engineering governance
control. The tool makes architecture review repeatable and auditable. A human
still owns the decision.
