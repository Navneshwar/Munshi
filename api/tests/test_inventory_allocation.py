from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.modules.inventory.allocation import Batch, plan_sale_allocation


def _batch(id: int, qty: str, received: int, expiry: date | None, status="active"):
    return Batch(UUID(int=id), Decimal(qty), datetime(2026, 1, received, tzinfo=timezone.utc), expiry, status)


def test_fefo_then_fifo_and_unknown_expiry_last():
    batches = [
        _batch(3, "2.5", 1, None),
        _batch(2, "2", 2, date(2026, 12, 20)),
        _batch(1, "1", 1, date(2026, 12, 20)),
        _batch(4, "9", 1, date(2026, 12, 8)),
    ]
    assert plan_sale_allocation(batches, Decimal("4.5"), date(2026, 12, 9), "fefo") == [
        (UUID(int=1), Decimal("1")), (UUID(int=2), Decimal("2")), (UUID(int=3), Decimal("1.5")),
    ]


def test_rejects_partial_allocation_for_insufficient_or_expired_stock():
    batches = [_batch(1, "3", 1, date(2026, 12, 8))]
    with pytest.raises(ValueError, match="insufficient"):
        plan_sale_allocation(batches, Decimal("1"), date(2026, 12, 9), "fefo")
    with pytest.raises(ValueError, match="greater than zero"):
        plan_sale_allocation([], Decimal("0"), date(2026, 12, 9), "fefo")
