"""API service for the sample enterprise app.

This is a small, dependency-free stand-in for a real REST service. It models the
current synchronous baseline: an order is persisted and the worker is notified
through a direct call. The AI-SDLC review agent reasons about changes to this
file, for example introducing event publishing.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field


@dataclass
class Order:
    order_id: str
    customer_id: str
    amount_cents: int
    status: str = "created"


class OrderStore:
    """In-memory order store standing in for the primary datastore."""

    def __init__(self) -> None:
        self._orders: dict[str, Order] = {}

    def save(self, order: Order) -> None:
        self._orders[order.order_id] = order

    def get(self, order_id: str) -> Order | None:
        return self._orders.get(order_id)


@dataclass
class ApiService:
    store: OrderStore = field(default_factory=OrderStore)

    @property
    def worker_url(self) -> str:
        # Sourced from the shared config map in the cluster.
        return os.getenv("WORKER_URL", "http://worker.internal:8080/process")

    def create_order(self, customer_id: str, amount_cents: int) -> Order:
        order = Order(
            order_id=uuid.uuid4().hex,
            customer_id=customer_id,
            amount_cents=amount_cents,
        )
        self.store.save(order)
        # Current baseline: synchronous notification of the worker.
        self._notify_worker(order)
        return order

    def _notify_worker(self, order: Order) -> None:
        # Placeholder for a synchronous HTTP call to the worker service.
        # A future change may replace this with publishing an OrderCreated event.
        _ = (self.worker_url, order.order_id)


if __name__ == "__main__":
    service = ApiService()
    created = service.create_order(customer_id="cust-123", amount_cents=4999)
    print(f"Created order {created.order_id} with status {created.status}")
