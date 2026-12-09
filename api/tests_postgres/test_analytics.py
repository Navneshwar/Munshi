from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import text

from app.db import SessionLocal
from app.modules.analytics.service import monthly_report, sales_insights
from app.postgres_api import get_insights


def test_sales_insights_use_posted_bills_and_are_shop_scoped():
    db = SessionLocal()
    shop, other_shop, product, bill, line, category = (uuid4() for _ in range(6))
    now = datetime.now(timezone.utc)
    try:
        with db.begin():
            db.execute(text("INSERT INTO shops(id,name) VALUES(:shop,'Analytics test shop')"), {"shop": shop})
            db.execute(text("INSERT INTO shops(id,name) VALUES(:shop,'Other analytics shop')"), {"shop": other_shop})
            db.execute(text("INSERT INTO categories(id,shop_id,name) VALUES(:id,:shop,'Plumbing')"), {"id": category, "shop": shop})
            db.execute(text("""INSERT INTO products(id,shop_id,name,base_unit,current_selling_price,category_id)
                VALUES(:id,:shop,'CPVC pipe','pcs',160,:category)"""), {"id": product, "shop": shop, "category": category})
            db.execute(text("""INSERT INTO sales_bills(id,shop_id,bill_number,bill_date,subtotal,discount_total,tax_total,grand_total,bill_status)
                VALUES(:id,:shop,'AN-001',:date,480,0,0,480,'posted')"""),
                {"id": bill, "shop": shop, "date": now})
            db.execute(text("""INSERT INTO sales_bill_lines(id,shop_id,sales_bill_id,product_id,product_name_snapshot,
                quantity,unit,selling_price_snapshot,line_total) VALUES(:id,:shop,:bill,:product,'CPVC pipe',3,'pcs',160,480)"""),
                {"id": line, "shop": shop, "bill": bill, "product": product})
            db.execute(text("""INSERT INTO sales_bills(id,shop_id,bill_number,bill_date,subtotal,discount_total,tax_total,grand_total,bill_status)
                VALUES(:id,:shop,'AN-002',:date,320,0,0,320,'draft')"""),
                {"id": uuid4(), "shop": shop, "date": now})
            db.execute(text("""INSERT INTO stock_movements(shop_id,product_id,movement_type,quantity,unit,source_type)
                VALUES(:shop,:product,'adjustment',1,'pcs','voice_shortage'),
                      (:shop,:product,'adjustment',1,'pcs','manual_adjustment')"""), {"shop": shop, "product": product})
        db.info["shop_id"] = shop
        result = sales_insights(db, 7)
        assert result["total_sales_inr"] == Decimal("480.00")
        assert result["completed_bill_count"] == 1
        assert result["average_bill_inr"] == Decimal("480.00")
        assert result["best_selling"][0]["units_sold"] == Decimal("3.000")
        assert sum(day["sales_inr"] for day in result["sales_by_day"]) == Decimal("480.00")
        assert result["sales_by_category"][0]["category_name"] == "Plumbing"
        assert result["sales_by_category"][0]["sales_inr"] == Decimal("480.00")
        assert get_insights(days=7, db=db)["shortages"] == 1

        db.info["shop_id"] = other_shop
        isolated = sales_insights(db, 7)
        assert isolated["total_sales_inr"] == Decimal("0")
        assert isolated["best_selling"] == []
    finally:
        db.close()


def test_monthly_report_uses_recorded_activity_and_shop_scope():
    db = SessionLocal()
    shop, other_shop, product = (uuid4() for _ in range(3))
    try:
        with db.begin():
            db.execute(text("INSERT INTO shops(id,name) VALUES(:shop,'Monthly report shop')"), {"shop": shop})
            db.execute(text("INSERT INTO shops(id,name) VALUES(:shop,'Other monthly shop')"), {"shop": other_shop})
            db.execute(text("INSERT INTO products(id,shop_id,name,base_unit,current_selling_price) VALUES(:id,:shop,'Bolt','pcs',10)"),
                       {"id": product, "shop": shop})
            db.execute(text("""INSERT INTO sales_bills(shop_id,bill_number,bill_date,subtotal,discount_total,tax_total,grand_total,bill_status)
                VALUES(:shop,'MR-001','2026-11-10T10:00:00Z',20,0,0,20,'posted'),
                      (:shop,'MR-002','2026-11-11T10:00:00Z',30,0,0,30,'draft')"""), {"shop": shop})
            db.execute(text("""INSERT INTO customer_requests(shop_id,requested_product_text,resolved_product_id,quantity,status,requested_at)
                VALUES(:shop,'Bolt',:product,2,'waiting','2026-11-12T10:00:00Z'),
                      (:shop,'Bolt',:product,3,'fulfilled','2026-11-13T10:00:00Z'),
                      (:shop,'Unknown bolt',NULL,NULL,'open','2026-11-14T10:00:00Z'),
                      (:shop,'Cancelled bolt',:product,1,'cancelled','2026-11-15T10:00:00Z')"""),
                       {"shop": shop, "product": product})
            db.execute(text("""INSERT INTO stock_movements(shop_id,product_id,movement_type,quantity,unit,source_type,created_at)
                VALUES(:shop,:product,'receipt',5,'pcs','purchase','2026-11-16T10:00:00Z'),
                      (:shop,:product,'adjustment',1,'pcs','voice_shortage','2026-11-17T10:00:00Z')"""),
                       {"shop": shop, "product": product})
        db.info["shop_id"] = shop
        result = monthly_report(db, 2026, 11)
        assert result["posted_sales_inr"] == Decimal("20.00")
        assert result["posted_bill_count"] == 1
        assert result["customer_request_count"] == 3
        assert result["fulfilled_request_count"] == 1
        assert result["estimated_request_value_inr"] == Decimal("50.00")
        assert result["request_value_unknown_count"] == 1
        assert result["receipt_count"] == 1
        assert result["products_received"] == 1
        assert result["units_received"] == Decimal("5.000")
        assert result["shortage_count"] == 1
        assert result["sales_recovered_from_requests_inr"] is None
        assert result["reorders_in_time_count"] is None
        db.info["shop_id"] = other_shop
        empty = monthly_report(db, 2026, 11)
        assert empty["posted_sales_inr"] == Decimal("0.00")
        assert empty["customer_request_count"] == 0
    finally:
        db.close()


