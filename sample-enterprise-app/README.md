# Sample Enterprise App

A small enterprise service platform used as the target repository for the
AI-SDLC architecture review agent. It is intentionally realistic enough to
demonstrate architecture, CI/CD, security, deployment, rollback and
observability analysis, while staying small enough to read in a few minutes.

## Components

- API service (`services/api`): synchronous REST API for orders.
- Worker service (`services/worker`): background processor for order tasks.
- Kubernetes manifests (`infra/k8s`): deployments and shared config map.
- Terraform (`infra/terraform`): cloud infrastructure for the platform.
- CI workflow (`.github/workflows/ci.yaml`): build, lint and test.
- Deploy workflow (`.github/workflows/deploy.yaml`): rollout to the cluster.
- Architecture decision records (`docs/adr`): recorded platform decisions.
- Runbooks (`docs/runbooks`): deployment and incident response procedures.

## Current architecture baseline

Today the API service writes orders to the primary datastore and calls the
worker over a synchronous internal endpoint. There is no message broker. See
`docs/adr/0001-existing-platform-baseline.md` for the recorded baseline.

## Operational ownership

The platform team owns deployment, monitoring and incident response. All
cross-service or infrastructure changes require an ADR and a named reviewer.

## Environments

The platform runs three environments: dev, staging and prod. They are created
from the same Terraform and Kubernetes definitions, parameterised by the
`environment` value, and promoted in order. See
`docs/runbooks/environments.md` for how each environment is provisioned, how
secrets and GitHub Environments are configured, and the promotion flow.
