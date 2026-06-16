# API Service

The API service exposes the public order endpoints. It validates requests,
persists orders to the primary datastore and currently notifies the worker
through a synchronous internal call.

## Responsibilities

- Accept and validate order creation requests.
- Persist orders to the datastore.
- Trigger downstream order processing.

## Configuration

Configuration is supplied through environment variables sourced from the shared
config map and the secret manager. Database credentials are never committed.

## Observability

The service exports request rate, error rate and latency metrics. Health and
readiness probes are defined in the Kubernetes deployment.

## Known limitations

The synchronous downstream call couples API availability to worker
availability. A future change may move downstream processing to an event-driven
flow, which would require an ADR.
