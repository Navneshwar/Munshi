from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.actions import NotFound
from app.db import SessionLocal
from app.modules.product_intelligence.service import product_information
from app.postgres_api import catalogue_products


@pytest.fixture
def product_db():
    db = SessionLocal()
    shop, product, showcase, supplier, bill, line, batch = (uuid4() for _ in range(7))
    now = datetime.now(timezone.utc)
    with db.begin():
        db.execute(text("INSERT INTO shops(id,name) VALUES(:shop,'Product info test shop')"), {"shop": shop})
        db.execute(text("INSERT INTO suppliers(id,shop_id,name) VALUES(:id,:shop,'Test supplier')"),
                   {"id": supplier, "shop": shop})
        db.execute(text("INSERT INTO stock_locations(id,shop_id,name,location_type) VALUES(:id,:shop,'Showcase','showcase')"),
                   {"id": showcase, "shop": shop})
        db.execute(text("""INSERT INTO products(id,shop_id,name,base_unit,current_selling_price)
            VALUES(:id,:shop,'CPVC elbow','pcs',10)"""), {"id": product, "shop": shop})
        db.execute(text("""INSERT INTO product_aliases(shop_id,product_id,alias,normalized_alias,source)
            VALUES(:shop,:product,'CPVC bend','cpvc bend','owner')"""), {"shop": shop, "product": product})
        db.execute(text("""INSERT INTO product_price_history(shop_id,product_id,old_price,new_price,effective_at,source)
            VALUES(:shop,:product,8,10,:at,'owner')"""),
            {"shop": shop, "product": product, "at": now - timedelta(days=10)})
        db.execute(text("INSERT INTO inventory_balances(shop_id,product_id,location_id,quantity) VALUES(:shop,:product,:loc,8)"),
                   {"shop": shop, "product": product, "loc": showcase})
        db.execute(text("""INSERT INTO stock_batches(id,shop_id,product_id,supplier_id,received_quantity,
            remaining_quantity,unit,unit_cost_snapshot,location_id) VALUES(:id,:shop,:product,:supplier,10,8,'pcs',2,:loc)"""),
            {"id": batch, "shop": shop, "product": product, "supplier": supplier, "loc": showcase})
        db.execute(text("""INSERT INTO sales_bills(id,shop_id,bill_number,bill_date,subtotal,discount_total,tax_total,grand_total,bill_status)
            VALUES(:id,:shop,'TEST-001',:date,20,0,0,20,'posted')"""),
            {"id": bill, "shop": shop, "date": now - timedelta(days=5)})
        db.execute(text("""INSERT INTO sales_bill_lines(id,shop_id,sales_bill_id,product_id,product_name_snapshot,
            quantity,unit,selling_price_snapshot,line_total) VALUES(:id,:shop,:bill,:product,'CPVC elbow',2,'pcs',10,20)"""),
            {"id": line, "shop": shop, "bill": bill, "product": product})
        db.execute(text("""INSERT INTO stock_batch_allocations(shop_id,batch_id,sales_bill_line_id,quantity,unit_cost_snapshot)
            VALUES(:shop,:batch,:line,2,2)"""), {"shop": shop, "batch": batch, "line": line})
    db.info["shop_id"] = shop
    try:
        yield db, product
    finally:
        db.close()


def test_product_information_calculates_known_cost_and_stock_value(product_db):
    db, product = product_db
    info = product_information(db, product, days=30)
    assert info["aliases"][0]["alias"] == "CPVC bend"
    assert info["locations"][0]["quantity"] == Decimal("8.000")
    assert info["sales"]["units_sold"] == Decimal("2.000")
    assert info["sales"]["revenue"] == Decimal("20.00")
    assert info["sales"]["known_cogs"] == Decimal("4.0000")
    assert info["sales"]["unknown_cost_units"] == Decimal("0.000")
    assert info["sales"]["gross_profit_on_known_cost"] == Decimal("16.0000")
    assert info["stock_investment"]["known_cost_inr"] == Decimal("16.0000")


def test_multiple_lots_include_rotation_and_earliest_expiry_guidance(product_db):
    db, product = product_db
    db.execute(text("UPDATE stock_batches SET expiry_date='2027-06-01' WHERE product_id=:product"),
               {"product": product})
    earlier = uuid4()
    location = db.execute(text("SELECT id FROM stock_locations WHERE shop_id=:shop LIMIT 1"),
                          {"shop": db.info["shop_id"]}).scalar_one()
    db.execute(text("""INSERT INTO stock_batches(id,shop_id,product_id,received_quantity,remaining_quantity,
        unit,location_id,expiry_date) VALUES(:id,:shop,:product,4,3,'pcs',:location,'2027-04-01')"""),
        {"id": earlier, "shop": db.info["shop_id"], "product": product, "location": location})

    guidance = product_information(db, product)["lot_guidance"]

    assert guidance["stock_rotation"] is True
    assert guidance["expiry"] is True
    assert guidance["available_lot_count"] == 2
    assert guidance["recommendation_reason"] == "expiry"
    assert guidance["recommended_lot"]["id"] == earlier
    assert guidance["recommended_lot"]["expiry_date"].isoformat() == "2027-04-01"


def test_showcase_guidance_uses_oldest_arrival_when_no_lots_expire(product_db):
    db, product = product_db
    db.execute(text("UPDATE stock_batches SET expiry_date=NULL,received_at='2026-01-01' WHERE product_id=:product"),
               {"product": product})
    older = uuid4()
    location = db.execute(text("SELECT id FROM stock_locations WHERE shop_id=:shop LIMIT 1"),
                          {"shop": db.info["shop_id"]}).scalar_one()
    db.execute(text("""INSERT INTO stock_batches(id,shop_id,product_id,received_quantity,remaining_quantity,
        unit,location_id,received_at) VALUES(:id,:shop,:product,4,3,'pcs',:location,'2025-01-01')"""),
        {"id": older, "shop": db.info["shop_id"], "product": product, "location": location})

    guidance = product_information(db, product)["lot_guidance"]

    assert guidance["recommendation_reason"] == "arrival_date"
    assert guidance["recommended_lot"]["id"] == older
    assert guidance["recommended_lot"]["received_at"].date().isoformat() == "2025-01-01"


def test_product_information_is_shop_scoped(product_db):
    db, product = product_db
    db.info["shop_id"] = uuid4()
    with pytest.raises(NotFound, match="product not found"):
        product_information(db, product)


def test_product_stock_investment_includes_batches_beyond_display_limit(product_db):
    db, product = product_db
    location = db.execute(text("SELECT id FROM stock_locations WHERE shop_id=:shop LIMIT 1"),
                          {"shop": db.info["shop_id"]}).scalar_one()
    db.execute(text("""INSERT INTO stock_batches(id,shop_id,product_id,received_quantity,remaining_quantity,
        unit,unit_cost_snapshot,location_id)
        SELECT gen_random_uuid(),:shop,:product,1,1,'pcs',1,:location FROM generate_series(1,101)"""),
        {"shop": db.info["shop_id"], "product": product, "location": location})

    info = product_information(db, product)
    assert len(info["batches"]) == 100
    assert info["stock_investment"]["known_cost_inr"] == Decimal("117.0000")


def test_catalogue_list_returns_saved_reorder_threshold(product_db):
    db, product = product_db
    db.execute(text("""INSERT INTO inventory_reorder_thresholds(shop_id,product_id,minimum_quantity)
        VALUES(:shop,:product,5) ON CONFLICT(shop_id,product_id)
        DO UPDATE SET minimum_quantity=EXCLUDED.minimum_quantity"""),
        {"shop": db.info["shop_id"], "product": product})
    row = next(row for row in catalogue_products(db=db) if row["id"] == product)
    assert row["reorder_level"] == Decimal("5")
