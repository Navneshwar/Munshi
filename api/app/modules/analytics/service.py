from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from ...actions import Conflict


def shop_today(db: Session, shop) -> date:
    return db.execute(text("SELECT (now() AT TIME ZONE timezone)::date FROM shops WHERE id=:shop"),
                      {"shop": shop}).scalar_one()


def resolve_period(db: Session, shop, days: int, start: date | None, end: date | None) -> tuple[date, date]:
    """Either an explicit start/end (inclusive, shop dates) or the last `days` days ending today."""
    today = shop_today(db, shop)
    if start or end:
        start, end = start or end, end or start
        if start > end:
            raise ValueError("start date must be on or before end date")
        if (end - start).days > 366 * 3:
            raise ValueError("choose a range of three years or less")
        return start, end
    return today - timedelta(days=days - 1), today


def buckets(start: date, end: date, rows: dict, value_keys: tuple[str, ...]) -> tuple[str, list[dict]]:
    """Daily points for ranges up to 62 days, monthly points for longer ranges. Missing days are zero."""
    monthly = (end - start).days > 62
    points, current = [], start.replace(day=1) if monthly else start
    while current <= end:
        if monthly:
            following = date(current.year + (current.month == 12), current.month % 12 + 1, 1)
            keys = [k for k in rows if current <= k < following]
        else:
            following = current + timedelta(days=1)
            keys = [current] if current in rows else []
        point = {"date": current.isoformat()}
        for key in value_keys:
            point[key] = sum((Decimal(rows[k][key]) for k in keys), Decimal(0))
        points.append(point)
        current = following
    return ("month" if monthly else "day"), points


def sales_insights(db: Session, days: int = 7, start: date | None = None, end: date | None = None) -> dict:
    shop = db.info.get("shop_id")
    if shop is None:
        raise Conflict("shop context is required")
    start, end = resolve_period(db, shop, days, start, end)
    params = {"shop": shop, "start": start, "end": end}
    in_range = """b.shop_id=:shop AND b.bill_status='posted'
          AND (b.bill_date AT TIME ZONE s.timezone)::date BETWEEN :start AND :end"""

    daily = db.execute(text(f"""SELECT (b.bill_date AT TIME ZONE s.timezone)::date AS day,
            count(*) AS bills, sum(b.grand_total) AS sales_inr
        FROM sales_bills b JOIN shops s ON s.id=b.shop_id WHERE {in_range} GROUP BY 1"""), params).mappings().all()
    by_day = {row["day"]: {"sales_inr": row["sales_inr"], "completed_bill_count": row["bills"]} for row in daily}
    granularity, series = buckets(start, end, by_day, ("sales_inr", "completed_bill_count"))

    # Every active product, so the screen can rank best / mid / low performers (unsold ones included).
    products = db.execute(text(f"""SELECT p.id AS product_id,p.name AS product_name,p.base_unit AS unit,
            COALESCE(t.units_sold,0) AS units_sold,COALESCE(t.sales_inr,0) AS sales_inr,
            COALESCE(ib.quantity,0) AS stock
        FROM products p
        LEFT JOIN (SELECT l.product_id,sum(l.quantity) AS units_sold,sum(l.line_total-l.tax) AS sales_inr
            FROM sales_bill_lines l JOIN sales_bills b ON b.shop_id=l.shop_id AND b.id=l.sales_bill_id
            JOIN shops s ON s.id=b.shop_id WHERE {in_range} GROUP BY l.product_id) t ON t.product_id=p.id
        LEFT JOIN (SELECT product_id,sum(quantity) AS quantity FROM inventory_balances WHERE shop_id=:shop
            GROUP BY product_id) ib ON ib.product_id=p.id
        WHERE p.shop_id=:shop AND p.status='active'
        ORDER BY sales_inr DESC,units_sold DESC,p.name"""), params).mappings().all()

    categories = db.execute(text(f"""SELECT c.id AS category_id,COALESCE(c.name,'Uncategorised') AS category_name,
            count(DISTINCT b.id) AS completed_bill_count,sum(l.quantity) AS units_sold,sum(l.line_total) AS sales_inr
        FROM sales_bill_lines l JOIN sales_bills b ON b.shop_id=l.shop_id AND b.id=l.sales_bill_id
        JOIN shops s ON s.id=b.shop_id LEFT JOIN products p ON p.shop_id=l.shop_id AND p.id=l.product_id
        LEFT JOIN categories c ON c.shop_id=p.shop_id AND c.id=p.category_id
        WHERE l.shop_id=:shop AND {in_range.replace("b.shop_id=:shop AND ", "")}
        GROUP BY c.id,c.name ORDER BY sales_inr DESC,category_name"""), params).mappings().all()

    bills = db.execute(text(f"""SELECT b.id,b.bill_number,b.bill_date,b.bill_type,b.payment_status,b.grand_total,
            b.tax_total,c.name AS customer
        FROM sales_bills b JOIN shops s ON s.id=b.shop_id
        LEFT JOIN customers c ON c.shop_id=b.shop_id AND c.id=b.customer_id
        WHERE {in_range} ORDER BY b.bill_date DESC,b.id DESC"""), params).mappings().all()

    sales = sum((Decimal(row["sales_inr"]) for row in daily), Decimal(0))
    bill_count = sum(row["bills"] for row in daily)
    by_type = {kind: sum((Decimal(b["grand_total"]) for b in bills if b["bill_type"] == kind), Decimal(0))
               for kind in ("cash", "credit")}
    return {
        "period_days": (end - start).days + 1,
        "start": start.isoformat(), "end": end.isoformat(), "granularity": granularity,
        "total_sales_inr": sales,
        "completed_bill_count": bill_count,
        "average_bill_inr": sales / bill_count if bill_count else Decimal(0),
        "tax_total_inr": sum((Decimal(b["tax_total"]) for b in bills), Decimal(0)),
        "cash_sales_inr": by_type["cash"], "credit_sales_inr": by_type["credit"],
        "sales_by_day": series,
        "best_selling": sorted((dict(row) for row in products if row["units_sold"]),
                               key=lambda row: (-row["units_sold"], row["product_name"]))[:5],
        "product_performance": [dict(row) for row in products],
        "sales_by_category": [dict(row) for row in categories],
        "bills": [dict(row) for row in bills],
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
