"""Sample Store history must keep stock equal to the shelf and give every report data."""
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.db import SessionLocal
from app.modules.analytics.service import sales_insights, shop_today
from app.modules.payments.service import balances_summary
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
    assert result["status"] == "loaded" and result["counts"]["sales"] > 1000 and result["counts"]["transfers"] > 0 and result["counts"]["purchases"] > 0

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


def test_sample_store_covers_year_lots_tax_and_balances(empty_shop):
    db, shop = empty_shop
    load_sample_store(db)
    today = shop_today(db, shop)
    year = sales_insights(db, start=today - timedelta(days=364), end=today)
    assert year["granularity"] == "month" and len(year["sales_by_day"]) >= 12
    assert all(point["sales_inr"] > 0 for point in year["sales_by_day"])
    assert year["tax_total_inr"] > 0 and year["cash_sales_inr"] > 0 and year["credit_sales_inr"] > 0
    assert len(year["product_performance"]) == 29 and year["bills"]

    balances = balances_summary(db)
    assert balances["total_receivable_inr"] > 0 and balances["total_payable_inr"] > 0

    product = db.execute(text("SELECT id FROM products WHERE shop_id=:shop AND name='PVC Pipe'"),
                         {"shop": shop}).scalar_one()
    week = product_information(db, product, start=today - timedelta(days=6), end=today)
    assert week["granularity"] == "day" and len(week["sales_by_day"]) == 7
    assert week["tax_rate"] == Decimal("12.00") and week["avg_purchase_cost"] is not None
    assert all(row["bill_number"] for row in week["sales_history"])
    lots = db.execute(text("""SELECT count(*) FROM stock_batches WHERE shop_id=:shop AND supplier_lot_number IS NOT NULL"""),
                      {"shop": shop}).scalar_one()
    assert lots > 29
    for table in ("customer_credit_policies", "reminders"):
        assert db.execute(text(f"SELECT count(*) FROM {table} WHERE shop_id=:shop"), {"shop": shop}).scalar_one() > 0


def test_sales_line_takes_tax_from_product_rate(empty_shop):
    from app.modules.billing import service as billing
    db, shop = empty_shop
    load_sample_store(db)
    db.commit()
    product = db.execute(text("SELECT id,current_selling_price,tax_rate FROM products WHERE shop_id=:shop AND name='Brake Lining'"),
                         {"shop": shop}).mappings().one()
    db.commit()  # the service opens its own transaction
    draft = billing.create_bill_draft(db, customer_id=None, lines=[{"product_id": product["id"], "quantity": Decimal("2")}],
                                      idempotency_key="tax-check")
    gross = product["current_selling_price"] * 2
    assert draft["tax_total"] == (gross * product["tax_rate"] / 100).quantize(Decimal("0.01"))
    assert draft["grand_total"] == gross + draft["tax_total"]


@pytest.mark.parametrize("module", ["inventory", "lots", "sales", "purchases", "payments", "requests", "products"])
def test_exports_cover_every_screen(empty_shop, module):
    from app.postgres_api import export_data
    db, shop = empty_shop
    load_sample_store(db)
    for fmt in ("csv", "xlsx"):
        response = export_data(module, fmt, db)
        assert response.status_code == 200 and len(response.body) > 200


def test_purchase_list_includes_lines_for_transactions_screen(empty_shop):
    from app.postgres_api import list_purchase_bills
    db, shop = empty_shop
    load_sample_store(db)
    bills = list_purchase_bills(100, db)
    assert bills and all(isinstance(bill["lines"], list) for bill in bills)
    assert all(bill["lines"] for bill in bills if bill["status"] == "posted")
