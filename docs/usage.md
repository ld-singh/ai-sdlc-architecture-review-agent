# Running on your own repository

The demo uses bundled fixtures so it works with zero setup:

- `sample-enterprise-app/` is a stand in target repository.
- `examples/issue-event-workflow.md` is a sample issue.
- `examples/pr-event-workflow.diff` is a sample pull request diff.

This page shows how to point the tool at your own code instead. Everything here
runs in the default offline mock mode. To use a real model, see the
[Configuration and backends](../README.md#configuration-and-backends) section.

## Commands at a glance

| Command | Input | Use it for | Output |
| --- | --- | --- | --- |
| `review-issue` | a markdown issue or design note (`--issue`) | reviewing a proposed change before code exists | decision pack in `outputs/` |
| `review-pr` | a code change: a `--diff` file or a live `--pr` | reviewing actual code changes | decision pack in `outputs/` |
| `eval` | golden cases YAML (`--cases`) | checking the tool's own output quality, not your code | a pass or fail report |

`review-issue` and `review-pr` review something. `eval` tests the reviewer itself
against golden cases, so you run it after changing the tool, not to review a repo.
See [evaluation.md](evaluation.md).

## The key idea: what `--repo` does

`--repo` is the retrieval corpus. The agents retrieve context (README, ADRs,
runbooks, CI/CD workflows, Terraform, Kubernetes manifests) from this path and
ground the review in it. So `--repo` should point at a local checkout of the
repository whose context you want considered, even when the change itself comes
from a separate diff file or a live pull request.

Important: `--repo` is a **local directory path, not a URL**. Clone the repository
first, then point `--repo` at the checkout. The URL-like value is the separate
`--github-repo` option (used only with `--pr`), which is the slug `owner/name`, or
`host/owner/name` for a self-hosted server.

The change under review comes from one of three inputs: a live PR, a diff file, or
an issue file.

## Option 1: review a live GitHub pull request (read only)

This fetches the PR diff through the GitHub CLI. It never writes, comments or
merges. It only reads.

Prerequisites:

```bash
# Install the GitHub CLI and authenticate once.
gh auth login
```

Run the review:

```bash
ai-sdlc review-pr \
  --repo /path/to/your/checkout \
  --pr 42 \
  --github-repo your-org/your-repo
```

What happens:

1. The tool runs `gh pr diff 42 --repo your-org/your-repo` to get the diff.
2. It retrieves context from your local checkout at `--repo`.
3. It writes the decision pack to `outputs/`.

Tip: check out the PR branch locally first so the retrieved context matches the
change under review.

```bash
gh pr checkout 42        # inside your local clone
```

### Private repositories and GitHub Enterprise Server

The live PR fetch uses the `gh` CLI, so it works wherever `gh` is authenticated:

- Private repo on github.com: works once `gh auth login` has access. Read only.
- Self-hosted GitHub Enterprise Server: authenticate to that host once with
  `gh auth login --hostname ghe.company.com`, then include the host in the slug:

  ```bash
  ai-sdlc review-pr \
    --repo /path/to/your/checkout \
    --pr 42 \
    --github-repo ghe.company.com/your-org/your-repo
  ```

- No `gh` access at all (locked-down environment): skip the live fetch and use the
  local diff path in Option 2. It needs only a local clone and `git diff`, with no
  GitHub access.

Retrieval itself never contacts GitHub. `--repo` reads local files, so the repo's
hosting (github.com, an enterprise server, or anywhere else) does not matter for
the context part. You only need access to clone it once.

## Option 2: review a local change as a diff

Useful before you open a PR, or in a pipeline. Produce a unified diff with git and
feed it in.

```bash
# Diff your feature branch against the base branch.
git -C /path/to/your/repo diff main...HEAD > /tmp/change.diff

ai-sdlc review-pr \
  --repo /path/to/your/repo \
  --diff /tmp/change.diff
```

Any unified diff works, for example staged changes:

```bash
git -C /path/to/your/repo diff --cached > /tmp/change.diff
```

## Option 3: review an issue or a design note

Save the issue or proposal as a markdown file and point the tool at it.

```bash
# Paste the issue text into a file.
ai-sdlc review-issue \
  --repo /path/to/your/repo \
  --issue /tmp/issue.md
```

For a GitHub issue, you can export it with the CLI first:

```bash
gh issue view 17 --repo your-org/your-repo > /tmp/issue.md
ai-sdlc review-issue --repo /path/to/your/repo --issue /tmp/issue.md
```

## Reading the output

Every run writes a decision pack to `outputs/`:

```text
outputs/
  architecture-impact-report.md   the full assessment
  adr-draft.md                    a draft architecture decision record
  test-plan.md                    test levels and required cases
  pr-review-comment.md            a concise comment, draft only
  decision-log.json               audit record: inputs, sources, findings, gate
  run-metrics.json                tokens, cost, latency, backends used
```

The console prints a short metrics line and a banner that says whether human
approval is required. The tool never posts or merges. It produces advice for a
human to act on.

## Tuning retrieval for your repository layout

Retrieval loads a fixed set of file globs. If your repository keeps ADRs or
runbooks in different paths, adjust the globs in
`src/ai_sdlc/retrieval/file_loader.py` (the `TARGET_GLOBS` list) so the right
files are indexed. For a large repository, consider the vector retriever:

```bash
pip install -e ".[vector]"
AI_SDLC_RETRIEVER=vector ai-sdlc review-pr --repo /path/to/your/repo --diff /tmp/change.diff
```

## Using a real model

By default the tool uses mock mode and calls no external model. To use Claude or
GPT, set the provider and key as described in
[Configuration and backends](../README.md#configuration-and-backends), then run
the same commands. The banner will show the provider, and `run-metrics.json` will
show a non-zero `estimated_cost_usd`.

## Automating it in CI/CD

To run this on every pull request as an automated reviewer, see
[integration.md](integration.md), which includes a GitHub Actions example and the
human approval gating pattern.
