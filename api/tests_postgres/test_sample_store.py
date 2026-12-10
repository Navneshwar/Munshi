"""Sample Store history must keep stock equal to the shelf and give every report data."""
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.db import SessionLocal
from app.modules.analytics.service import sales_insights
from app.modules.product_intelligence.service import product_information
from app.postgres_api import load_sample_store


@pytest.fixture
def empty_shop():
    db = SessionLocal()
    shop = uuid4()
    with db.begin():
        db.execute(text("INSERT INTO shops(id,name) VALUES(:id,'Munshi Shop')"), {"id": shop})
    db.info["shop_id"] = shop
    try:
        yield db, shop
    finally:
        db.close()


def test_sample_store_history_keeps_stock_consistent(empty_shop):
    db, shop = empty_shop
    result = load_sample_store(db)
    assert result["status"] == "loaded" and result["counts"]["sales"] > 150 and result["counts"]["purchases"] > 0

    # Balance = batches remaining = stock in minus stock out, for every product and location.
    mismatches = db.execute(text("""
        SELECT ib.product_id, ib.location_id, ib.quantity,
          (SELECT COALESCE(sum(remaining_quantity),0) FROM stock_batches b
             WHERE b.shop_id=ib.shop_id AND b.product_id=ib.product_id AND b.location_id=ib.location_id) AS batches,
          (SELECT COALESCE(sum(CASE WHEN m.to_location_id=ib.location_id THEN m.quantity ELSE -m.quantity END),0)
             FROM stock_movements m WHERE m.shop_id=ib.shop_id AND m.product_id=ib.product_id
             AND ib.location_id IN (m.to_location_id, m.from_location_id)) AS moved
        FROM inventory_balances ib WHERE ib.shop_id=:shop"""), {"shop": shop}).mappings().all()
    bad = [dict(r) for r in mismatches if not (r["quantity"] == r["batches"] == r["moved"])]
    assert not bad

    sales = sales_insights(db, 30)
    assert sales["completed_bill_count"] > 0 and len(sales["best_selling"]) == 5
    assert all(row["category_name"] != "Uncategorised" for row in sales["sales_by_category"])
    types = dict(db.execute(text("""SELECT payment_status,count(*) FROM sales_bills WHERE shop_id=:shop
        GROUP BY payment_status"""), {"shop": shop}).all())
    assert {"paid", "partial", "unpaid"} <= set(types)
    statuses = {row[0] for row in db.execute(text("SELECT status FROM customer_requests WHERE shop_id=:shop"),
                                             {"shop": shop})}
    assert {"open", "waiting", "available", "fulfilled", "cancelled"} <= statuses

    product = db.execute(text("SELECT id FROM products WHERE shop_id=:shop AND name='PVC Pipe'"),
                         {"shop": shop}).scalar_one()
    info = product_information(db, product, 30)
    assert len(info["sales_by_day"]) == 30 and any(day["units"] for day in info["sales_by_day"])
    assert info["price_history"]
