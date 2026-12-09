from decimal import Decimal

import pytest
from sqlalchemy import select

from app import actions
from app.modules.catalogue import service
from app.modules.catalogue.models import ProductPriceHistory


def product_payload(**overrides):
    payload = {
        "name": "Brake Shoe",
        "brand": "Munshi Motors",
        "manufacturer_name": "Example Components Ltd",
        "variant": "Front",
        "product_code": "BRK-100",
        "size_value": Decimal("0.75"),
        "size_unit": "inch",
        "base_unit": "pair",
        "current_selling_price": Decimal("20.50"),
        "aliases": [{"alias": "பிரேக் ஷூ", "language": "ta"}],
    }
    payload.update(overrides)
    return payload


def test_catalogue_product_category_alias_and_price_history(db):
    category = service.create_category(db, "Brake parts")
    created = service.create_product(db, product_payload(category_id=category["id"]))

    assert created["category_id"] == category["id"]
    assert created["product_code"] == "BRK-100"
    assert created["current_selling_price"] == Decimal("20.50")
    assert service.resolve_product(db, "பிரேக் ஷூ")["product"]["id"] == created["id"]

    updated = service.change_selling_price(db, created["id"], Decimal("21.25"))
    assert updated["current_selling_price"] == Decimal("21.25")
    history = service.get_price_history(db, created["id"])
    assert [entry["new_price"] for entry in history] == [Decimal("21.25"), Decimal("20.50")]
    assert history[0]["old_price"] == Decimal("20.50")
    assert db.scalar(select(ProductPriceHistory).where(ProductPriceHistory.product_id == created["id"]))


def test_catalogue_rejects_duplicate_codes_and_returns_ambiguous_alias_candidates(db):
    service.create_product(db, product_payload())
    with pytest.raises(actions.Conflict, match="product code already exists"):
        service.create_product(db, product_payload(name="Brake Shoe Rear", product_code="brk-100", variant="Rear"))
    service.create_product(db, product_payload(name="Brake Shoe Rear", product_code="BRK-101", variant="Rear",
                                                aliases=[{"alias": "  பிரேக்   ஷூ ", "language": "ta"}]))
    resolution = service.resolve_product(db, "பிரேக் ஷூ")
    assert resolution["status"] == "ambiguous" and len(resolution["candidates"]) == 2


def test_catalogue_distinguishes_variants_and_filters_archived_products(db):
    front = service.create_product(db, product_payload())
    rear = service.create_product(db, product_payload(name="Brake Shoe", product_code="BRK-200", variant="Rear",
                                                       aliases=[]))
    assert front["id"] != rear["id"]
    service.set_product_status(db, front["id"], "archived")
    assert all(row["id"] != front["id"] for row in service.search_products(db))
    assert any(row["id"] == front["id"] for row in service.search_products(db, status="all"))


def test_catalogue_routes_are_registered_and_keep_integer_ids(db):
    from app.main import app

    product = service.create_product(db, product_payload(name="Air Filter", product_code="AF-01"))
    assert isinstance(product["id"], int)
    paths = set(app.openapi()["paths"])
    assert "/api/catalogue/products" in paths
    assert "/api/catalogue/products/{product_id}/price-history" in paths
