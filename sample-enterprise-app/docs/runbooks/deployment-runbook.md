# Deployment Runbook

This runbook covers deploying the orders platform to a Kubernetes environment.

## Pre-deployment checklist

- CI is green on the target commit.
- Terraform plan reviewed for infrastructure changes.
- Config map changes reviewed and free of secrets.
- Rollback plan confirmed.

## Standard deployment

1. Apply Terraform changes and confirm resources are healthy.
2. Apply the config map.
3. Roll out the worker deployment and wait for readiness.
4. Roll out the API deployment and wait for readiness.
5. Verify service level indicators: request rate, error rate and latency.

## Deployment sequencing for event-driven changes

When a change introduces asynchronous event processing:

1. Provision the broker, queue or topic first and verify connectivity.
2. Deploy the consumer that tolerates the new event before any producer change.
3. Apply config map and environment updates for broker connection details.
4. Deploy the producer with publishing behind a feature flag.
5. Enable publishing only after consumer readiness and queue lag are verified.

## Rollback

For standard changes, roll back to the previous image using the deploy workflow.

For event-driven changes, rollback is more complex because in-flight messages
may remain on the queue. Disable publishing first, drain or quarantine in-flight
messages, then roll back producer and consumer in reverse order.
