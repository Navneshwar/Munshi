from datetime import timedelta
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
