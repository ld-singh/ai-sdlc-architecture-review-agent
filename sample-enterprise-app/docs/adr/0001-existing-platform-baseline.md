# ADR 0001: Existing platform baseline

## Status

Accepted.

## Context

The orders platform consists of an API service and a worker service backed by a
single primary datastore. The API persists orders and notifies the worker
through a synchronous internal call. There is no message broker. Deployment is
to a Kubernetes cluster, with infrastructure managed by Terraform.

## Decision

Keep the baseline synchronous design for the initial platform. It is simple,
easy to reason about and adequate for current order volumes.

## Consequences

- API availability is coupled to worker availability for downstream processing.
- There is no asynchronous buffering, so spikes are handled by scaling pods.
- Processing assumes single delivery, so the worker is not idempotent.

## Risks

- Tight coupling reduces resilience to worker outages.
- Scaling under load is limited by synchronous call patterns.

## Operational considerations

- Deployment and incident response runbooks cover the current design.
- Any move to asynchronous or event-driven processing requires a new ADR.
