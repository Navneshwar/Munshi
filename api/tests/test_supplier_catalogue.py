from decimal import Decimal

import pytest
from sqlalchemy import select

from app import actions
from app.models import Item, Supplier
from app.modules.suppliers import service
from app.modules.suppliers.models import SupplierProductPriceHistory


def test_supplier_product_mapping_and_quote_history(db):
    supplier = db.scalar(select(Supplier).limit(1))
    item = db.scalar(select(Item).limit(1))
    mapping = service.create_mapping(db, supplier.id, {"product_id": item.id,
        "supplier_product_name": "Supplier label", "supplier_product_code": "SUP-01",
        "quoted_price": Decimal("11.25"), "currency_code": "INR", "moq": Decimal("2"),
        "lead_time_days": 3, "availability_status": "in_stock"})
    assert mapping["quoted_price"] == Decimal("11.25")
    quote = service.add_quote(db, mapping["id"], {"price": Decimal("12.00"), "unit": item.unit,
        "source_type": "manual", "source_ref": "phone call"})
    assert quote["price"] == Decimal("12.00")
    history = service.list_quotes(db, mapping["id"])
    assert [row["price"] for row in history] == [Decimal("12.00"), Decimal("11.25")]
    assert db.scalar(select(SupplierProductPriceHistory).where(
        SupplierProductPriceHistory.supplier_product_id == mapping["id"]))


def test_supplier_product_mapping_rejects_duplicate_and_unknown_references(db):
    supplier = db.scalar(select(Supplier).limit(1))
    item = db.scalar(select(Item).limit(1))
    data = {"product_id": item.id, "currency_code": "INR"}
    service.create_mapping(db, supplier.id, data)
    with pytest.raises(actions.Conflict, match="mapping already exists"):
        service.create_mapping(db, supplier.id, data)
