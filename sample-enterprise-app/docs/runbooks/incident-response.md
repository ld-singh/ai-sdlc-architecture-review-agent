# Incident Response Runbook

This runbook covers common incidents for the orders platform.

## Severity levels

- SEV1: customer-facing outage or data loss risk.
- SEV2: degraded service, elevated error rates.
- SEV3: minor issue, no customer impact.

## API service errors

1. Check request error rate and latency dashboards.
2. Confirm database connectivity and connection pool saturation.
3. Roll back the most recent deployment if errors correlate with rollout.

## Worker processing failures

1. Check worker processing rate and error rate.
2. Confirm downstream dependencies are healthy.
3. Restart unhealthy pods and watch for recovery.

## Event-driven incident scenarios

If the platform uses asynchronous event processing, also handle:

- Consumer lag growth: scale the consumer, check for slow downstream calls.
- Dead-letter queue growth: inspect poison messages, fix or replay safely.
- Duplicate processing: confirm idempotency keys are working as designed.
- Schema mismatch: confirm producer and consumer schema versions are compatible.

## Communication

Open an incident channel, assign an incident commander, and record a timeline
for the post-incident review.
