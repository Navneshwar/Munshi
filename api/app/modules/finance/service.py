"""Cash capital ledger and a transparent, cost-aware operating P&L summary."""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ...actions import Conflict


def _shop(db: Session) -> UUID:
    value = db.info.get("shop_id")
    if value is None:
        raise Conflict("shop context is required")
    return UUID(str(value))


def _audit(db: Session, shop: UUID, entry_id: UUID, event: str, description: str) -> None:
    db.execute(text("""INSERT INTO audit_events(shop_id,actor_id,event_type,entity_type,entity_id,description)
        VALUES(:shop,:actor,:event,'capital_entry',:entry,:description)"""),
        {"shop": shop, "actor": db.info.get("user_id"), "event": event,
         "entry": entry_id, "description": description})


def opening_status(db: Session) -> dict:
    shop = _shop(db)
    row = db.execute(text("SELECT amount,occurred_at FROM capital_entries WHERE shop_id=:shop AND entry_type='opening'"),
                     {"shop": shop}).mappings().first()
    return {"opening_set": row is not None,
            "opening_capital": Decimal(row["amount"]) if row else None,
            "opened_at": row["occurred_at"] if row else None}


def set_opening(db: Session, amount: Decimal, occurred_at: datetime) -> dict:
    shop = _shop(db)
    with db.begin():
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('munshi:opening:' || CAST(:shop AS text)))"),
                   {"shop": shop})
        prior = db.execute(text("SELECT id FROM capital_entries WHERE shop_id=:shop AND entry_type='opening' FOR UPDATE"),
                           {"shop": shop}).scalar_one_or_none()
        if prior:
            raise Conflict("opening capital has already been set")
        entry_id = uuid.uuid4()
        db.execute(text("""INSERT INTO capital_entries(id,shop_id,entry_type,amount,reason,occurred_at,actor_id)
            VALUES(:id,:shop,'opening',:amount,'Opening capital',:occurred,:actor)"""),
            {"id": entry_id, "shop": shop, "amount": amount, "occurred": occurred_at,
             "actor": db.info.get("user_id")})
        _audit(db, shop, entry_id, "capital.opening_set", "Set opening business capital")
    return {"id": entry_id, "entry_type": "opening", "amount": amount, "occurred_at": occurred_at}


def add_entry(db: Session, *, entry_type: str, amount: Decimal, reason: str,
              category: str | None, occurred_at: datetime) -> dict:
    if entry_type not in {"contribution", "withdrawal", "expense"}:
        raise ValueError("entry type must be contribution, withdrawal, or expense")
    if amount <= 0 or not reason.strip():
        raise ValueError("amount and reason are required")
    shop = _shop(db)
    with db.begin():
        if not db.execute(text("SELECT 1 FROM capital_entries WHERE shop_id=:shop AND entry_type='opening'"),
                          {"shop": shop}).scalar_one_or_none():
            raise Conflict("set the opening capital before recording finance entries")
        entry_id = uuid.uuid4()
        db.execute(text("""INSERT INTO capital_entries(id,shop_id,entry_type,amount,reason,category,occurred_at,actor_id)
            VALUES(:id,:shop,:type,:amount,:reason,:category,:occurred,:actor)"""),
            {"id": entry_id, "shop": shop, "type": entry_type, "amount": amount,
             "reason": reason.strip(), "category": category, "occurred": occurred_at,
             "actor": db.info.get("user_id")})
        _audit(db, shop, entry_id, f"capital.{entry_type}", reason.strip())
    return {"id": entry_id, "entry_type": entry_type, "amount": amount, "reason": reason.strip(),
            "category": category, "occurred_at": occurred_at}


def summary(db: Session, year: int, month: int, all_time: bool = False) -> dict:
    shop = _shop(db)
    start = date(year, month, 1)
    end = date(year + (month == 12), month % 12 + 1, 1)
    opening_row = db.execute(text("SELECT amount,occurred_at FROM capital_entries WHERE shop_id=:shop AND entry_type='opening'"),
                             {"shop": shop}).mappings().first()
    opening = opening_row["amount"] if opening_row else None
    entries = db.execute(text("""SELECT
        COALESCE(sum(amount) FILTER(WHERE entry_type='contribution'),0) AS contributions,
        COALESCE(sum(amount) FILTER(WHERE entry_type='withdrawal'),0) AS withdrawals,
        COALESCE(sum(amount) FILTER(WHERE entry_type='expense'),0) AS expenses
        FROM capital_entries WHERE shop_id=:shop AND entry_type<>'opening'
          AND (:opened_at IS NULL OR occurred_at>=:opened_at)"""),
        {"shop": shop, "opened_at": opening_row["occurred_at"] if opening_row else None}).mappings().one()
    payment_flows = db.execute(text("""SELECT
        COALESCE(sum(amount) FILTER(WHERE direction='in'),0) AS receipts,
        COALESCE(sum(amount) FILTER(WHERE direction='out'),0) AS supplier_payments
        FROM payments WHERE shop_id=:shop AND status='posted'
          AND (:opened_at IS NULL OR paid_at>=:opened_at)"""),
        {"shop": shop, "opened_at": opening_row["occurred_at"] if opening_row else None}).mappings().one()
    unrecorded_cash_sales = db.execute(text("""SELECT COALESCE(sum(b.grand_total),0)
        FROM sales_bills b WHERE b.shop_id=:shop AND b.bill_status='posted' AND b.bill_type='cash'
          AND (:opened_at IS NULL OR b.bill_date>=:opened_at)
          AND NOT EXISTS(SELECT 1 FROM payment_allocations a
              WHERE a.shop_id=b.shop_id AND a.sales_bill_id=b.id)"""),
        {"shop": shop, "opened_at": opening_row["occurred_at"] if opening_row else None}).scalar_one()
    capital_balance = (Decimal(opening or 0) + Decimal(entries["contributions"])
        - Decimal(entries["withdrawals"]) - Decimal(entries["expenses"])
        + Decimal(payment_flows["receipts"]) - Decimal(payment_flows["supplier_payments"])
        + Decimal(unrecorded_cash_sales))

    operating = db.execute(text("""SELECT
        (SELECT COALESCE(sum(s.subtotal-s.discount_total),0) FROM sales_bills s
          WHERE s.shop_id=:shop AND s.bill_status='posted'
            AND ((:all_time AND s.bill_date>=:opened_at) OR (NOT :all_time
              AND (s.bill_date AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date>=:start
              AND (s.bill_date AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date<:end))) AS sales_before_tax,
        (SELECT COALESCE(sum(s.tax_total),0) FROM sales_bills s
          WHERE s.shop_id=:shop AND s.bill_status='posted'
            AND ((:all_time AND s.bill_date>=:opened_at) OR (NOT :all_time
              AND (s.bill_date AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date>=:start
              AND (s.bill_date AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date<:end))) AS sales_tax,
        COALESCE(sum(a.quantity*a.unit_cost_snapshot) FILTER(WHERE a.unit_cost_snapshot IS NOT NULL),0) AS known_cogs,
        COALESCE(sum(CASE WHEN a.id IS NULL THEN l.quantity
                          WHEN a.unit_cost_snapshot IS NULL THEN a.quantity ELSE 0 END),0) AS unknown_cost_units
        FROM sales_bills b JOIN sales_bill_lines l ON l.shop_id=b.shop_id AND l.sales_bill_id=b.id
        LEFT JOIN stock_batch_allocations a ON a.shop_id=l.shop_id AND a.sales_bill_line_id=l.id
        WHERE b.shop_id=:shop AND b.bill_status='posted'
          AND ((:all_time AND b.bill_date>=:opened_at) OR (NOT :all_time
            AND (b.bill_date AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date>=:start
            AND (b.bill_date AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date<:end))"""),
        {"shop": shop, "start": start, "end": end, "all_time": all_time,
         "opened_at": opening_row["occurred_at"] if opening_row else datetime.max.replace(tzinfo=timezone.utc)}).mappings().one()
    period_expenses = db.execute(text("""SELECT COALESCE(sum(amount),0) FROM capital_entries
        WHERE shop_id=:shop AND entry_type='expense'
          AND ((:all_time AND occurred_at>=:opened_at) OR (NOT :all_time
            AND (occurred_at AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date>=:start
            AND (occurred_at AT TIME ZONE (SELECT timezone FROM shops WHERE id=:shop))::date<:end))"""),
        {"shop": shop, "start": start, "end": end, "all_time": all_time,
         "opened_at": opening_row["occurred_at"] if opening_row else datetime.max.replace(tzinfo=timezone.utc)}).scalar_one()
    opening_info = opening_status(db)
    revenue = Decimal(operating["sales_before_tax"])
    known_cogs = Decimal(operating["known_cogs"])
    expenses = Decimal(period_expenses)
    return {
        **opening_info,
        "capital_balance": capital_balance,
        "cash_inflows": Decimal(payment_flows["receipts"]) + Decimal(unrecorded_cash_sales) + Decimal(entries["contributions"]),
        "cash_outflows": Decimal(payment_flows["supplier_payments"]) + Decimal(entries["withdrawals"]) + Decimal(entries["expenses"]),
        "period_start": (opening_row["occurred_at"].date().isoformat() if all_time and opening_row else start.isoformat()),
        "period_end_exclusive": (date.today().isoformat() if all_time else end.isoformat()),
        "sales_before_tax": revenue, "sales_tax": Decimal(operating["sales_tax"]),
        "known_cost_of_goods_sold": known_cogs,
        "unknown_cost_sold_quantity": Decimal(operating["unknown_cost_units"]),
        "expenses": expenses,
        "profit_on_known_costs": revenue-known_cogs-expenses,
        "profit_is_incomplete": Decimal(operating["unknown_cost_units"]) > 0,
    }


def ledger(db: Session, limit: int = 100) -> list[dict]:
    shop = _shop(db)
    rows = db.execute(text("""SELECT id,entry_type,amount,reason AS description,category,occurred_at,
                CASE WHEN entry_type='contribution' THEN 'in' WHEN entry_type='opening' THEN 'in' ELSE 'out' END AS direction
            FROM capital_entries WHERE shop_id=:shop
              AND (entry_type='opening' OR NOT EXISTS(SELECT 1 FROM capital_entries x
                WHERE x.shop_id=:shop AND x.entry_type='opening') OR occurred_at>=(
                SELECT occurred_at FROM capital_entries x WHERE x.shop_id=:shop AND x.entry_type='opening'))
            UNION ALL
            SELECT p.id,CASE WHEN p.direction='in' THEN 'customer_receipt' ELSE 'supplier_payment' END,
                p.amount,COALESCE(p.reference,CASE WHEN p.direction='in' THEN c.name ELSE s.name END,
                    CASE WHEN p.direction='in' THEN 'Customer receipt' ELSE 'Supplier payment' END),
                p.method,p.paid_at,p.direction
            FROM payments p LEFT JOIN customers c ON c.shop_id=p.shop_id AND c.id=p.customer_id
                LEFT JOIN suppliers s ON s.shop_id=p.shop_id AND s.id=p.supplier_id
            WHERE p.shop_id=:shop AND p.status='posted'
              AND (NOT EXISTS(SELECT 1 FROM capital_entries x WHERE x.shop_id=:shop AND x.entry_type='opening')
                OR p.paid_at>=(SELECT occurred_at FROM capital_entries x WHERE x.shop_id=:shop AND x.entry_type='opening'))
            UNION ALL
            SELECT b.id,'cash_sale',b.grand_total,'Walk-in cash sale',NULL,b.bill_date,'in'
            FROM sales_bills b WHERE b.shop_id=:shop AND b.bill_status='posted' AND b.bill_type='cash'
              AND (NOT EXISTS(SELECT 1 FROM capital_entries x WHERE x.shop_id=:shop AND x.entry_type='opening')
                OR b.bill_date>=(SELECT occurred_at FROM capital_entries x WHERE x.shop_id=:shop AND x.entry_type='opening'))
              AND NOT EXISTS(SELECT 1 FROM payment_allocations a WHERE a.shop_id=b.shop_id AND a.sales_bill_id=b.id)
            ORDER BY occurred_at DESC,id DESC LIMIT :limit"""),
        {"shop": shop, "limit": max(1, min(limit, 500))}).mappings().all()
    return [dict(row) for row in rows]
