"""Pure stock-batch allocation planning; persistence and locking belong to services."""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import os
from typing import Literal
from uuid import UUID


def stock_allocation_policy() -> Literal["fefo", "fifo", "lifo"]:
    policy = os.getenv("MUNSHI_STOCK_ALLOCATION_POLICY", "fefo").lower()
    if policy not in ("fefo", "fifo", "lifo"):
        raise ValueError("MUNSHI_STOCK_ALLOCATION_POLICY must be fefo, fifo, or lifo")
    return policy


@dataclass(frozen=True)
class Batch:
    id: UUID
    remaining_quantity: Decimal
    received_at: datetime
    expiry_date: date | None = None
    status: str = "active"


def plan_sale_allocation(
    batches: list[Batch], quantity: Decimal, on_date: date,
    policy: Literal["fefo", "fifo", "lifo"],
) -> list[tuple[UUID, Decimal]]:
    """Allocate by an explicit policy; expiry tracking never silently selects one."""
    if quantity <= 0:
        raise ValueError("quantity must be greater than zero")
    if policy not in ("fefo", "fifo", "lifo"):
        raise ValueError("allocation policy must be explicitly fefo, fifo, or lifo")

    eligible = [b for b in batches if b.status == "active" and b.remaining_quantity > 0
                and (b.expiry_date is None or b.expiry_date >= on_date)]
    eligible.sort(key=lambda b: (b.received_at, b.id), reverse=policy == "lifo")
    if policy == "fefo":
        eligible.sort(key=lambda b: (b.expiry_date is None, b.expiry_date or date.max))
    remaining = quantity
    result = []
    for batch in eligible:
        allocated = min(batch.remaining_quantity, remaining)
        result.append((batch.id, allocated))
        remaining -= allocated
        if remaining == 0:
            return result
    raise ValueError("insufficient unexpired stock")
