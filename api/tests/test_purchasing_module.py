from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from app import actions
from app.models import Inventory, Item, StockMovement, Supplier
from app.modules.purchasing import service
from app.modules.purchasing.models import PurchaseBill, PurchaseBillLine


def _payload(db, quantity="3"):
    supplier = db.scalar(select(Supplier).limit(1))
    item = db.scalar(select(Item).limit(1))
    return supplier, item, {
        "supplier_id": supplier.id,
        "bill_number": "SUP-2026-001",
        "bill_date": date(2026, 12, 9),
        "lines": [{"product_id": item.id, "quantity": Decimal(quantity), "unit_cost": Decimal("12.50"),
                   "unit": item.unit, "discount": Decimal("2.00"), "tax": Decimal("1.00")}],
    }


def test_purchase_draft_snapshots_then_post_receives_once_in_godown(db):
    supplier, item, payload = _payload(db)
    starting = db.get(Inventory, (item.id, "godown")).qty
    showcase_starting = db.get(Inventory, (item.id, "showcase")).qty
    draft = service.create(db, payload)

    assert draft["status"] == "draft"
    assert draft["grand_total"] == Decimal("36.50")
    assert draft["lines"][0]["description"] == item.label
    assert db.get(Inventory, (item.id, "godown")).qty == starting

    posted = service.post(db, draft["id"])
    assert posted["status"] == "posted"
    assert posted["lines"][0]["received_quantity"] == Decimal("3.000")
    assert db.get(Inventory, (item.id, "godown")).qty == starting + 3
    assert db.get(Inventory, (item.id, "showcase")).qty == showcase_starting
    movements = db.scalars(select(StockMovement).where(
        StockMovement.item_id == item.id, StockMovement.reason == "receive")).all()
    assert any(move.to_location == "godown" and move.qty == 3 for move in movements)

    service.post(db, draft["id"])
    assert db.get(Inventory, (item.id, "godown")).qty == starting + 3
    assert db.scalar(select(PurchaseBill).where(PurchaseBill.id == draft["id"])).status == "posted"


def test_purchase_post_rejects_fractional_inventory_quantity_without_partial_writes(db):
    supplier, item, payload = _payload(db, "1.500")
    draft = service.create(db, payload)
    starting = db.get(Inventory, (item.id, "godown")).qty

    with pytest.raises(ValueError, match="fractional receipts are unsupported"):
        service.post(db, draft["id"])

    db.rollback()
    assert db.get(Inventory, (item.id, "godown")).qty == starting
    assert db.scalar(select(PurchaseBill).where(PurchaseBill.id == draft["id"])).status == "draft"
    assert db.scalar(select(PurchaseBillLine).where(PurchaseBillLine.purchase_bill_id == draft["id"]).limit(1))


def test_purchase_duplicate_supplier_bill_number_conflicts(db):
    _, _, payload = _payload(db)
    service.create(db, payload)
    with pytest.raises(actions.Conflict, match="supplier bill number already exists"):
        service.create(db, payload)

def test_purchase_percentage_tax_is_calculated_and_rate_is_snapshotted(db):
    supplier, item, payload = _payload(db)
    payload["lines"][0].pop("tax")
    payload["lines"][0]["tax_percent"] = Decimal("18.00")

    draft = service.create(db, payload)

    assert draft["lines"][0]["tax"] == Decimal("6.39")
    assert draft["lines"][0]["tax_rate_snapshot"] == Decimal("18.00")
