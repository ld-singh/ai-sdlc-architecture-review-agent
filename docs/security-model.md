# Security and Governance Model

This tool assists review. It does not take action. The security model is built
around that boundary.

## Human in the loop

- The tool never auto-posts comments or modifies a real pull request.
- For every run it generates `outputs/pr-review-comment.md` as a draft only.
- Any high or critical finding sets `human_approval_required: true` in the
  decision log and metrics.
- The architecture impact report contains a `Human Approval Decision` section.
- A named architecture reviewer owns the final decision.

## Governance gate

The Security and Governance Agent enforces the gate. If any finding is high or
critical, it adds a critical governance finding (`GOV-001`) that states human
approval is required. This keeps the gate visible in the report, the PR comment
and the decision log.

## Secrets handling

- No secrets are committed. `.env` is git-ignored and only `.env.example` ships.
- The default provider is mock, so no API key is needed to run the demo.
- The sample repo models good practice: database and broker credentials come
  from the secret manager, never the config map.
- The agents flag credential and transport concerns for any broker change.

## Data handling

- All processing is local for the MVP. Inputs are local files.
- In mock mode no data leaves the machine.
- In openai or anthropic mode, the input text and retrieved context are sent to
  the configured provider. Treat that as a data egress decision and review it
  against your data classification policy before enabling.

## Audit trail

Every run writes `outputs/decision-log.json` with the run id, timestamp, signals,
findings, retrieved context and the approval decision. This is the record a
reviewer signs off against.

## What this tool deliberately does not do

- It does not merge, deploy or comment on real pull requests.
- It does not generate or apply code changes.
- It does not make production claims it has not tested.
