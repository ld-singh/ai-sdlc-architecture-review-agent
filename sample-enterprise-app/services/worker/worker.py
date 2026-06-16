"""Worker service for the sample enterprise app.

The worker updates downstream order status. In the current baseline it is
invoked synchronously by the API service. A future change may have it consume an
OrderCreated event from a broker, which would require idempotent processing,
retry handling and dead-letter handling.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class OrderStatusUpdater:
    """Applies downstream status changes for orders."""

    processed: dict[str, str] = field(default_factory=dict)

    def process_order(self, order_id: str) -> str:
        # Current baseline assumes a single delivery, so there is no dedupe.
        status = "fulfilled"
        self.processed[order_id] = status
        return status


@dataclass
class Worker:
    updater: OrderStatusUpdater = field(default_factory=OrderStatusUpdater)

    @property
    def queue_url(self) -> str:
        # Reserved for a future event-driven flow. Empty in the baseline.
        return os.getenv("ORDER_QUEUE_URL", "")

    def handle(self, order_id: str) -> str:
        return self.updater.process_order(order_id)


if __name__ == "__main__":
    worker = Worker()
    result = worker.handle("order-123")
    print(f"Processed order-123 with status {result}")
