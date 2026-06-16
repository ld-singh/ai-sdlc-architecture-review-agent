# Issue: Publish and consume an OrderCreated event

## Summary

The API service must publish an `OrderCreated` event when an order is created.
The worker service must consume the event and update downstream order status.
This replaces the current synchronous internal call with asynchronous,
event-driven processing.

## Motivation

The synchronous call couples API availability to worker availability. Moving to
an event-driven flow improves resilience and lets the services scale and deploy
more independently.

## Proposed change

- API service publishes an `OrderCreated` event to a message broker (queue or topic).
- Worker service consumes the event and updates order status.
- Infrastructure adds the broker, queue or topic.
- Config map and environment variables carry the broker connection details.
- CI adds contract and integration tests for the event flow.
- Deployment sequencing ensures the consumer is ready before publishing starts.

## Acceptance criteria

- An order creation publishes a well-formed `OrderCreated` event.
- The worker consumes the event and updates order status correctly.
- Duplicate delivery does not corrupt order status.
- Failures are retried and poison messages are isolated.
- Queue lag is monitored and alerted.

## Notes

This is a cross-service architectural change. It will need an architecture
decision record and human approval before delivery.
