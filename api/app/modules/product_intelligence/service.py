from datetime import date, datetime
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from ...actions import Conflict, NotFound
from ..analytics.service import buckets, resolve_period
from ..inventory.allocation import stock_allocation_policy


def product_information(db: Session, product_id: UUID, days: int = 30, start: date | None = None,
                        end: date | None = None) -> dict:
    shop = db.info.get("shop_id")
    if shop is None:
        raise Conflict("shop context is required")
    product = db.execute(text("""SELECT p.*,c.name AS category_name,
        COALESCE(rt.minimum_quantity,(SELECT default_reorder_level FROM shops WHERE id=p.shop_id)) AS reorder_level FROM products p
        LEFT JOIN categories c ON c.shop_id=p.shop_id AND c.id=p.category_id
        LEFT JOIN inventory_reorder_thresholds rt ON rt.shop_id=p.shop_id AND rt.product_id=p.id
        WHERE p.shop_id=:shop AND p.id=:product"""),
        {"shop": shop, "product": product_id}).mappings().first()
    if not product:
        raise NotFound("product not found")
    start, end = resolve_period(db, shop, days, start, end)
    days = (end - start).days + 1

    aliases = db.execute(text("SELECT alias,language,source FROM product_aliases WHERE shop_id=:shop AND product_id=:product ORDER BY alias"),
                         {"shop": shop, "product": product_id}).mappings().all()
    prices = db.execute(text("""SELECT old_price,new_price,effective_at,source FROM product_price_history
        WHERE shop_id=:shop AND product_id=:product ORDER BY effective_at DESC,id DESC LIMIT 20"""),
        {"shop": shop, "product": product_id}).mappings().all()
    locations = db.execute(text("""SELECT l.id,l.name,COALESCE(b.quantity,0) AS quantity
        FROM stock_locations l LEFT JOIN inventory_balances b ON b.shop_id=l.shop_id
          AND b.location_id=l.id AND b.product_id=:product
        WHERE l.shop_id=:shop AND l.status='active' ORDER BY l.name"""),
        {"shop": shop, "product": product_id}).mappings().all()
    batches = db.execute(text("""SELECT b.id,b.supplier_lot_number AS lot_number,b.received_at,b.expiry_date,
        b.received_quantity,b.remaining_quantity,b.unit,b.unit_cost_snapshot,b.status,
        s.name AS supplier,l.name AS location FROM stock_batches b
        JOIN stock_locations l ON l.shop_id=b.shop_id AND l.id=b.location_id
        LEFT JOIN suppliers s ON s.shop_id=b.shop_id AND s.id=b.supplier_id
        WHERE b.shop_id=:shop AND b.product_id=:product ORDER BY b.received_at DESC,b.id DESC LIMIT 100"""),
        {"shop": shop, "product": product_id}).mappings().all()
    investment = db.execute(text("""SELECT
        COALESCE(sum(remaining_quantity*unit_cost_snapshot) FILTER (WHERE unit_cost_snapshot IS NOT NULL),0) AS known_cost,
        COALESCE(sum(remaining_quantity) FILTER (WHERE unit_cost_snapshot IS NULL),0) AS unknown_quantity
        FROM stock_batches WHERE shop_id=:shop AND product_id=:product AND status='active'"""),
        {"shop": shop, "product": product_id}).mappings().one()
    suppliers = db.execute(text("""SELECT s.id,s.name,sp.supplier_product_name,sp.quoted_price,
        sp.currency_code,sp.moq,sp.lead_time_days,sp.last_verified_at
        FROM supplier_products sp JOIN suppliers s ON s.shop_id=sp.shop_id AND s.id=sp.supplier_id
        WHERE sp.shop_id=:shop AND sp.product_id=:product AND s.status='active' ORDER BY s.name"""),
        {"shop": shop, "product": product_id}).mappings().all()
    purchases = db.execute(text("""SELECT pb.id AS bill_id,pb.bill_number,pb.bill_date,pb.status,
        pb.supplier_id,s.name AS supplier,pl.quantity,pl.unit,pl.unit_cost,pl.received_quantity
        FROM purchase_bill_lines pl JOIN purchase_bills pb ON pb.shop_id=pl.shop_id AND pb.id=pl.purchase_bill_id
        JOIN suppliers s ON s.shop_id=pb.shop_id AND s.id=pb.supplier_id
        WHERE pl.shop_id=:shop AND pl.product_id=:product AND pb.status='posted'
        ORDER BY pb.bill_date DESC,pb.created_at DESC LIMIT 50"""),
        {"shop": shop, "product": product_id}).mappings().all()
    sales = db.execute(text("""WITH lines AS (
            SELECT l.id,l.quantity,l.line_total FROM sales_bill_lines l
            JOIN sales_bills b ON b.shop_id=l.shop_id AND b.id=l.sales_bill_id
            JOIN shops s ON s.id=b.shop_id
            WHERE l.shop_id=:shop AND l.product_id=:product AND b.bill_status='posted'
              AND (b.bill_date AT TIME ZONE s.timezone)::date BETWEEN :start AND :end
        ), allocations AS (
            SELECT a.sales_bill_line_id,
                sum(a.quantity) FILTER (WHERE a.unit_cost_snapshot IS NOT NULL) AS known_quantity,
                sum(a.quantity*a.unit_cost_snapshot) FILTER (WHERE a.unit_cost_snapshot IS NOT NULL) AS known_cost
            FROM stock_batch_allocations a JOIN lines l ON l.id=a.sales_bill_line_id
            WHERE a.shop_id=:shop GROUP BY a.sales_bill_line_id
        )
        SELECT COALESCE(sum(l.quantity),0) AS units_sold,COALESCE(sum(l.line_total),0) AS revenue,
            COALESCE(sum(COALESCE(a.known_quantity,0)),0) AS known_cost_units,
            COALESCE(sum(l.quantity-COALESCE(a.known_quantity,0)),0) AS unknown_cost_units,
            COALESCE(sum(COALESCE(a.known_cost,0)),0) AS known_cogs,
            COALESCE(sum(l.line_total*COALESCE(a.known_quantity,0)/NULLIF(l.quantity,0)),0) AS known_cost_revenue,
            COALESCE(sum(l.line_total*(l.quantity-COALESCE(a.known_quantity,0))/NULLIF(l.quantity,0)),0) AS unknown_cost_revenue
        FROM lines l LEFT JOIN allocations a ON a.sales_bill_line_id=l.id"""),
        {"shop": shop, "product": product_id, "start": start, "end": end}).mappings().one()
    movement_rows = db.execute(text("""SELECT m.id,m.movement_type,m.quantity,m.unit,m.reason,m.created_at,
        src.name AS from_location,dst.name AS to_location FROM stock_movements m
        LEFT JOIN stock_locations src ON src.shop_id=m.shop_id AND src.id=m.from_location_id
        LEFT JOIN stock_locations dst ON dst.shop_id=m.shop_id AND dst.id=m.to_location_id
        WHERE m.shop_id=:shop AND m.product_id=:product ORDER BY m.created_at DESC,m.id DESC LIMIT 50"""),
        {"shop": shop, "product": product_id}).mappings().all()

    history = db.execute(text("""SELECT b.id AS bill_id,b.bill_number,b.bill_date,b.bill_type,c.name AS customer,
            l.quantity,l.unit,l.selling_price_snapshot AS unit_price,l.tax,l.line_total,
            (b.bill_date AT TIME ZONE s.timezone)::date AS day
        FROM sales_bill_lines l JOIN sales_bills b ON b.shop_id=l.shop_id AND b.id=l.sales_bill_id
        JOIN shops s ON s.id=b.shop_id LEFT JOIN customers c ON c.shop_id=b.shop_id AND c.id=b.customer_id
        WHERE l.shop_id=:shop AND l.product_id=:product AND b.bill_status='posted'
          AND (b.bill_date AT TIME ZONE s.timezone)::date BETWEEN :start AND :end
        ORDER BY b.bill_date DESC,b.id DESC"""),
        {"shop": shop, "product": product_id, "start": start, "end": end}).mappings().all()
    by_day: dict = {}
    for row in history:
        day = by_day.setdefault(row["day"], {"units": Decimal(0), "revenue_inr": Decimal(0)})
        day["units"] += Decimal(row["quantity"])
        day["revenue_inr"] += Decimal(row["line_total"])
    granularity, sales_by_day = buckets(start, end, by_day, ("units", "revenue_inr"))
    on_hand = db.execute(text("""SELECT sum(remaining_quantity) AS qty,sum(remaining_quantity*unit_cost_snapshot) AS cost
        FROM stock_batches WHERE shop_id=:shop AND product_id=:product AND status='active'
          AND remaining_quantity > 0 AND unit_cost_snapshot IS NOT NULL"""),
        {"shop": shop, "product": product_id}).mappings().one()

    allocation_policy = stock_allocation_policy()
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    guidance_order = {
        "fefo": "(b.expiry_date IS NULL),b.expiry_date,b.received_at,b.id",
        "fifo": "b.received_at,b.id",
        "lifo": "b.received_at DESC,b.id DESC",
    }[allocation_policy]
    showcase_lots = db.execute(text(f"""SELECT b.id,b.expiry_date,b.received_at,b.remaining_quantity,b.unit
        FROM stock_batches b JOIN stock_locations l ON l.shop_id=b.shop_id AND l.id=b.location_id
        WHERE b.shop_id=:shop AND b.product_id=:product AND l.status='active'
          AND lower(l.name)='showcase' AND b.status='active' AND b.remaining_quantity>0
          AND (b.expiry_date IS NULL OR b.expiry_date>=:today)
        ORDER BY {guidance_order}"""),
        {"shop": shop, "product": product_id, "today": today}).mappings().all()
    recommended_lot = showcase_lots[0] if showcase_lots else None
    recommendation_reason = ("expiry" if recommended_lot and recommended_lot["expiry_date"]
                             else "arrival_date" if recommended_lot and len(showcase_lots) > 1 else None)

    stock = sum((Decimal(row["quantity"]) for row in locations), Decimal(0))
    velocity = Decimal(sales["units_sold"]) / Decimal(days)
    result = dict(product)
    result.update(
        aliases=[dict(row) for row in aliases], price_history=[dict(row) for row in prices],
        locations=[dict(row) for row in locations], batches=[dict(row) for row in batches],
        lot_guidance={
            "policy": allocation_policy,
            "stock_rotation": len(showcase_lots) > 1,
            "expiry": recommendation_reason == "expiry",
            "available_lot_count": len(showcase_lots),
            "recommendation_reason": recommendation_reason,
            "recommended_lot": ({"id": recommended_lot["id"],
                                 "expiry_date": recommended_lot["expiry_date"],
                                 "received_at": recommended_lot["received_at"],
                                 "remaining_quantity": recommended_lot["remaining_quantity"],
                                 "unit": recommended_lot["unit"]}
                                if recommended_lot else None),
        },
        suppliers=[dict(row) for row in suppliers], purchase_history=[dict(row) for row in purchases],
        movements=[dict(row) for row in movement_rows], sales_by_day=sales_by_day, granularity=granularity,
        start=start.isoformat(), end=end.isoformat(),
        sales_history=[{k: v for k, v in dict(row).items() if k != "day"} for row in history],
        avg_purchase_cost=(Decimal(on_hand["cost"]) / Decimal(on_hand["qty"])) if on_hand["qty"] else None,
        sales={**dict(sales), "period_days": days, "velocity_per_day": velocity,
               "days_of_stock": stock/velocity if velocity else None,
               "classification": ("selling" if sales["units_sold"] else
                                  "no_sales_in_stock" if stock > 0 else "no_sales_out_of_stock"),
               "gross_profit_on_known_cost": Decimal(sales["known_cost_revenue"])-Decimal(sales["known_cogs"])},
        stock_investment={"known_cost_inr": investment["known_cost"], "unknown_cost_quantity": investment["unknown_quantity"]},
    )
    return result
