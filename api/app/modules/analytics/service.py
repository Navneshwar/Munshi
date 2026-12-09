from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from ...actions import Conflict


def sales_insights(db: Session, days: int = 7) -> dict:
    shop = db.info.get("shop_id")
    if shop is None:
        raise Conflict("shop context is required")

    daily = db.execute(text("""WITH today AS (
            SELECT (now() AT TIME ZONE timezone)::date AS day FROM shops WHERE id=:shop
        )
        SELECT (b.bill_date AT TIME ZONE s.timezone)::date AS day,
            count(*) AS bills, sum(b.grand_total) AS sales
        FROM sales_bills b JOIN shops s ON s.id=b.shop_id CROSS JOIN today t
        WHERE b.shop_id=:shop AND b.bill_status='posted'
          AND (b.bill_date AT TIME ZONE s.timezone)::date BETWEEN t.day-(:days-1) AND t.day
        GROUP BY (b.bill_date AT TIME ZONE s.timezone)::date ORDER BY day"""),
        {"shop": shop, "days": days}).mappings().all()
    today = db.execute(text("SELECT (now() AT TIME ZONE timezone)::date FROM shops WHERE id=:shop"),
                       {"shop": shop}).scalar_one()
    start = today - timedelta(days=days - 1)
    by_day = {row["day"]: row for row in daily}

    products = db.execute(text("""WITH today AS (
            SELECT (now() AT TIME ZONE timezone)::date AS day FROM shops WHERE id=:shop
        )
        SELECT l.product_id,l.product_name_snapshot AS product_name,
            sum(l.quantity) AS units_sold,sum(l.line_total) AS sales_inr
        FROM sales_bill_lines l JOIN sales_bills b ON b.shop_id=l.shop_id AND b.id=l.sales_bill_id
        JOIN shops s ON s.id=b.shop_id CROSS JOIN today t
        WHERE l.shop_id=:shop AND b.bill_status='posted'
          AND (b.bill_date AT TIME ZONE s.timezone)::date BETWEEN t.day-(:days-1) AND t.day
        GROUP BY l.product_id,l.product_name_snapshot
        ORDER BY units_sold DESC,sales_inr DESC,product_name LIMIT 5"""),
        {"shop": shop, "days": days}).mappings().all()

    categories = db.execute(text("""WITH today AS (
            SELECT (now() AT TIME ZONE timezone)::date AS day FROM shops WHERE id=:shop
        )
        SELECT c.id AS category_id,COALESCE(c.name,'Uncategorised') AS category_name,
            count(DISTINCT b.id) AS completed_bill_count,sum(l.quantity) AS units_sold,
            sum(l.line_total) AS sales_inr
        FROM sales_bill_lines l JOIN sales_bills b ON b.shop_id=l.shop_id AND b.id=l.sales_bill_id
        JOIN shops s ON s.id=b.shop_id LEFT JOIN products p ON p.shop_id=l.shop_id AND p.id=l.product_id
        LEFT JOIN categories c ON c.shop_id=p.shop_id AND c.id=p.category_id CROSS JOIN today t
        WHERE l.shop_id=:shop AND b.bill_status='posted'
          AND (b.bill_date AT TIME ZONE s.timezone)::date BETWEEN t.day-(:days-1) AND t.day
        GROUP BY c.id,c.name ORDER BY sales_inr DESC,category_name"""),
        {"shop": shop, "days": days}).mappings().all()

    sales = sum((Decimal(row["sales"]) for row in daily), Decimal(0))
    bill_count = sum(row["bills"] for row in daily)
    sales_by_day = []
    for offset in range(days):
        current = start + timedelta(days=offset)
        row = by_day.get(current)
        sales_by_day.append({"date": current.isoformat(),
            "sales_inr": Decimal(row["sales"]) if row else Decimal(0),
            "completed_bill_count": row["bills"] if row else 0})

    return {
        "period_days": days,
        "total_sales_inr": sales,
        "completed_bill_count": bill_count,
        "average_bill_inr": sales / bill_count if bill_count else Decimal(0),
        "sales_by_day": sales_by_day,
        "best_selling": [dict(row) for row in products],
        "sales_by_category": [dict(row) for row in categories],
    }


def monthly_report(db: Session, year: int, month: int) -> dict:
    shop = db.info.get("shop_id")
    if shop is None:
        raise Conflict("shop context is required")
    start = date(year, month, 1)
    end = date(year + (month == 12), month % 12 + 1, 1)
    sales = db.execute(text("""SELECT count(*) AS bill_count,COALESCE(sum(grand_total),0) AS total_inr
        FROM sales_bills WHERE shop_id=:shop AND bill_status='posted'
          AND (bill_date AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date>=:start
          AND (bill_date AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date<:end"""),
        {"shop": shop, "start": start, "end": end}).mappings().one()
    demand = db.execute(text("""SELECT count(*) FILTER(WHERE r.status<>'cancelled') AS request_count,
        count(*) FILTER(WHERE r.status='fulfilled') AS fulfilled_count,
        COALESCE(sum(r.quantity*p.current_selling_price) FILTER(WHERE r.status<>'cancelled'
            AND r.quantity IS NOT NULL AND p.current_selling_price IS NOT NULL),0) AS estimated_value,
        count(*) FILTER(WHERE r.status<>'cancelled' AND
            (r.quantity IS NULL OR p.current_selling_price IS NULL)) AS unknown_value_count
        FROM customer_requests r LEFT JOIN products p ON p.shop_id=r.shop_id AND p.id=r.resolved_product_id
        WHERE r.shop_id=:shop AND r.requested_at >= ((CAST(:start AS date))::timestamp AT TIME ZONE
            (SELECT timezone FROM shops WHERE id=:shop))
          AND r.requested_at < ((CAST(:end AS date))::timestamp AT TIME ZONE
            (SELECT timezone FROM shops WHERE id=:shop))"""),
        {"shop": shop, "start": start, "end": end}).mappings().one()
    receipts = db.execute(text("""SELECT count(*) AS receipt_count,
        count(DISTINCT product_id) AS products_received,COALESCE(sum(quantity),0) AS units_received
        FROM stock_movements WHERE shop_id=:shop AND movement_type='receipt'
          AND (created_at AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date>=:start
          AND (created_at AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date<:end"""),
        {"shop": shop, "start": start, "end": end}).mappings().one()
    shortages = db.execute(text("""SELECT count(*) FROM stock_movements
        WHERE shop_id=:shop AND source_type='voice_shortage'
          AND (created_at AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date>=:start
          AND (created_at AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date<:end"""),
        {"shop": shop, "start": start, "end": end}).scalar_one()
    return {
        "period_start": start.isoformat(), "period_end_exclusive": end.isoformat(),
        "posted_sales_inr": sales["total_inr"], "posted_bill_count": sales["bill_count"],
        "customer_request_count": demand["request_count"], "fulfilled_request_count": demand["fulfilled_count"],
        "estimated_request_value_inr": demand["estimated_value"],
        "request_value_unknown_count": demand["unknown_value_count"],
        "receipt_count": receipts["receipt_count"], "products_received": receipts["products_received"],
        "units_received": receipts["units_received"], "shortage_count": shortages,
        # The target schema does not link requests to sales or prove a reorder prevented a lost sale.
        "sales_recovered_from_requests_inr": None, "reorders_in_time_count": None,
        "request_value_basis": "Current catalogue price; an estimate, not recorded sales revenue.",
    }
