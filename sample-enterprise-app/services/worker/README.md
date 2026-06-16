# Worker Service

The worker service processes order tasks. Today it receives work through a
synchronous internal endpoint called by the API service. It updates downstream
order status after processing.

## Responsibilities

- Receive order processing requests.
- Apply downstream business logic.
- Update order status.

## Configuration

Configuration is supplied through environment variables from the shared config
map and the secret manager.

## Observability

The worker exports processing rate, error rate and processing latency. If the
service moves to event-driven consumption, it must also export consumer lag and
dead-letter queue size.

## Known limitations

Processing is not currently idempotent because the synchronous caller sends each
request once. Moving to at-least-once event delivery would require idempotent
processing keyed by event id.
