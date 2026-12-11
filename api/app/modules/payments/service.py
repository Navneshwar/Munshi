"""Idempotent payment recording and bill allocations."""
import hashlib
import json
import uuid
from contextlib import nullcontext
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ...actions import Conflict, NotFound


def _shop(db: Session) -> UUID:
    value = db.info.get("shop_id")
    if value is None:
        raise RuntimeError("active shop context is missing")
    return UUID(str(value))


def _claim(db: Session, shop: UUID, key: str, operation: str, payload: dict) -> UUID | None:
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    db.execute(text("""INSERT INTO idempotency_records
        (id,shop_id,idempotency_key,operation_type,request_hash,status)
        VALUES (:id,:shop,:key,:op,:hash,'processing')
        ON CONFLICT (shop_id,idempotency_key) DO NOTHING"""),
        {"id": uuid.uuid4(), "shop": shop, "key": key, "op": operation, "hash": digest})
    row = db.execute(text("""SELECT operation_type,request_hash,status,result_ref FROM idempotency_records
        WHERE shop_id=:shop AND idempotency_key=:key FOR UPDATE"""),
        {"shop": shop, "key": key}).mappings().one()
    if row["operation_type"] != operation or row["request_hash"] != digest:
        raise Conflict("idempotency key was used for a different request")
    if row["status"] == "completed" and row["result_ref"]:
        return UUID(row["result_ref"])
    return None


def _finish(db: Session, shop: UUID, key: str, result: UUID) -> None:
    db.execute(text("""UPDATE idempotency_records SET status='completed',result_ref=:result
        WHERE shop_id=:shop AND idempotency_key=:key"""),
        {"result": str(result), "shop": shop, "key": key})


def record_payment(db: Session, *, counterparty_type: str, customer_id: UUID | None,
                   supplier_id: UUID | None, direction: str, amount: Decimal, method: str,
                   paid_at, idempotency_key: str, reference: str | None = None,
                   transactional: bool = True) -> dict:
    if amount <= 0:
        raise ValueError("payment amount must be greater than zero")
    if counterparty_type not in ("customer", "supplier") or direction != ("in" if counterparty_type == "customer" else "out"):
        raise ValueError("payment direction must match the counterparty type")
    if (counterparty_type == "customer") != (customer_id is not None) or \
            (counterparty_type == "supplier") != (supplier_id is not None):
        raise ValueError("exactly one matching counterparty is required")
    if not method.strip() or not idempotency_key.strip():
        raise ValueError("payment method and idempotency key are required")
    if paid_at.tzinfo is None or paid_at.utcoffset() is None:
        raise ValueError("paid_at must include a timezone")
    shop = _shop(db)
    payload = {"counterparty_type": counterparty_type, "customer_id": customer_id,
               "supplier_id": supplier_id, "direction": direction, "amount": amount,
               "method": method, "paid_at": paid_at, "reference": reference}
    with db.begin() if transactional else nullcontext():
        replay = _claim(db, shop, idempotency_key, "payments.record", payload)
        if replay:
            return {"id": replay, "replayed": True}
        payment_id = uuid.uuid4()
        db.execute(text("""INSERT INTO payments
            (id,shop_id,counterparty_type,customer_id,supplier_id,direction,amount,method,paid_at,reference)
            VALUES (:id,:shop,:type,:customer,:supplier,:direction,:amount,:method,:paid_at,:reference)"""),
            {"id": payment_id, "shop": shop, "type": counterparty_type, "customer": customer_id,
             "supplier": supplier_id, "direction": direction, "amount": amount, "method": method.strip(),
             "paid_at": paid_at, "reference": reference})
        db.execute(text("""INSERT INTO audit_events(id,shop_id,actor_id,event_type,entity_type,entity_id,description)
            VALUES (:id,:shop,:actor,'payment.recorded','payment',:entity,'Payment recorded')"""),
            {"id": uuid.uuid4(), "shop": shop, "actor": db.info.get("user_id"), "entity": payment_id})
        _finish(db, shop, idempotency_key, payment_id)
    return {"id": payment_id, "status": "posted", "allocated_amount": Decimal(0), "unallocated_amount": amount,
            "replayed": False}


def allocate_payment(db: Session, payment_id: UUID, allocations: list[dict], idempotency_key: str,
                     *, transactional: bool = True) -> dict:
    if not allocations:
        raise ValueError("at least one bill allocation is required")
    shop = _shop(db)
    payload = {"payment_id": payment_id, "allocations": allocations}
    with (db.begin() if transactional else nullcontext()):
        replay = _claim(db, shop, idempotency_key, "payments.allocate", payload)
        if replay:
            return {"payment_id": replay, "replayed": True}
        payment = db.execute(text("SELECT * FROM payments WHERE shop_id=:shop AND id=:id FOR UPDATE"),
                             {"shop": shop, "id": payment_id}).mappings().first()
        if not payment or payment["status"] != "posted":
            raise NotFound("posted payment not found")
        current = db.execute(text("""SELECT COALESCE(sum(allocated_amount),0) FROM payment_allocations
            WHERE shop_id=:shop AND payment_id=:id"""), {"shop": shop, "id": payment_id}).scalar_one()
        remaining = Decimal(payment["amount"]) - Decimal(current)
        requested_total = sum((Decimal(a["amount"]) for a in allocations), Decimal(0))
        if requested_total <= 0 or requested_total > remaining:
            raise Conflict("allocation exceeds the unallocated payment amount")
        for allocation in allocations:
            amount = Decimal(allocation["amount"])
            bill_field = "sales_bill_id" if payment["counterparty_type"] == "customer" else "purchase_bill_id"
            bill_table = "sales_bills" if bill_field == "sales_bill_id" else "purchase_bills"
            bill = db.execute(text(f"SELECT * FROM {bill_table} WHERE shop_id=:shop AND id=:id FOR UPDATE"),
                              {"shop": shop, "id": allocation["bill_id"]}).mappings().first()
            posted = bill and (bill["bill_status"] == "posted" if bill_field == "sales_bill_id" else bill["status"] == "posted")
            if not posted:
                raise NotFound("posted bill not found for this shop")
            expected_party = bill["customer_id"] if bill_field == "sales_bill_id" else bill["supplier_id"]
            actual_party = payment["customer_id"] if bill_field == "sales_bill_id" else payment["supplier_id"]
            if expected_party != actual_party:
                raise Conflict("payment and bill must belong to the same counterparty")
            allocated = db.execute(text(f"""SELECT COALESCE(sum(allocated_amount),0) FROM payment_allocations
                WHERE shop_id=:shop AND {bill_field}=:id"""), {"shop": shop, "id": bill["id"]}).scalar_one()
            outstanding = Decimal(bill["grand_total"]) - Decimal(allocated)
            if amount <= 0 or amount > outstanding:
                raise Conflict("allocation exceeds the bill outstanding amount")
            db.execute(text(f"""INSERT INTO payment_allocations(id,shop_id,payment_id,{bill_field},allocated_amount)
                VALUES (:id,:shop,:payment,:bill,:amount)"""),
                {"id": uuid.uuid4(), "shop": shop, "payment": payment_id,
                 "bill": bill["id"], "amount": amount})
            if bill_field == "sales_bill_id":
                state = "paid" if amount + Decimal(allocated) == Decimal(bill["grand_total"]) else "partial"
                db.execute(text("UPDATE sales_bills SET payment_status=:state WHERE shop_id=:shop AND id=:id"),
                           {"state": state, "shop": shop, "id": bill["id"]})
        db.execute(text("""INSERT INTO audit_events(id,shop_id,actor_id,event_type,entity_type,entity_id,description)
            VALUES (:id,:shop,:actor,'payment.allocated','payment',:entity,'Payment allocated to bill(s)')"""),
            {"id": uuid.uuid4(), "shop": shop, "actor": db.info.get("user_id"), "entity": payment_id})
        _finish(db, shop, idempotency_key, payment_id)
    return {"payment_id": payment_id, "allocated_amount": requested_total,
            "unallocated_amount": remaining-requested_total, "replayed": False}


def list_payments(db: Session, *, counterparty_type: str | None = None,
                  counterparty_id: UUID | None = None, limit: int = 100) -> list[dict]:
    shop = _shop(db)
    if counterparty_type not in (None, "customer", "supplier"):
        raise ValueError("counterparty_type must be customer or supplier")
    if counterparty_id and counterparty_type not in ("customer", "supplier"):
        raise ValueError("counterparty_type is required when filtering by counterparty")
    field = "customer_id" if counterparty_type == "customer" else "supplier_id"
    where = "AND counterparty_type=:type" if counterparty_type else ""
    by_id = f"AND {field}=:counterparty" if counterparty_id else ""
    rows = db.execute(text(f"""SELECT p.id,p.counterparty_type,p.customer_id,p.supplier_id,p.direction,
            p.amount,p.method,p.paid_at,p.reference,p.status,
            COALESCE(sum(a.allocated_amount),0) AS allocated_amount
        FROM payments p LEFT JOIN payment_allocations a ON a.shop_id=p.shop_id AND a.payment_id=p.id
        WHERE p.shop_id=:shop {where} {by_id}
        GROUP BY p.id ORDER BY p.paid_at DESC,p.id DESC LIMIT :limit"""),
        {"shop": shop, "type": counterparty_type, "counterparty": counterparty_id,
         "limit": max(1, min(limit, 500))}).mappings().all()
    return [{**dict(row), "unallocated_amount": Decimal(row["amount"])-Decimal(row["allocated_amount"]) if row['status'] == 'posted' else Decimal(0)}
            for row in rows]


def customer_outstanding(db: Session, customer_id: UUID) -> dict:
    shop = _shop(db)
    customer = db.execute(text("SELECT id,name FROM customers WHERE shop_id=:shop AND id=:id"),
                          {"shop": shop, "id": customer_id}).mappings().first()
    if not customer:
        raise NotFound("customer not found")
    rows = db.execute(text("""SELECT b.id,b.bill_number,b.bill_date,b.grand_total,
            COALESCE(sum(a.allocated_amount),0) AS paid
        FROM sales_bills b LEFT JOIN payment_allocations a
          ON a.shop_id=b.shop_id AND a.sales_bill_id=b.id
        WHERE b.shop_id=:shop AND b.customer_id=:customer AND b.bill_status='posted'
        GROUP BY b.id ORDER BY b.bill_date,b.id"""),
        {"shop": shop, "customer": customer_id}).mappings().all()
    bills = [{"bill_id": row["id"], "bill_number": row["bill_number"],
              "bill_date": row["bill_date"], "total": Decimal(row["grand_total"]),
              "paid": Decimal(row["paid"]),
              "outstanding": Decimal(row["grand_total"])-Decimal(row["paid"])} for row in rows]
    return {"customer_id": customer_id, "customer_name": customer["name"],
            "invoiced": sum((b["total"] for b in bills), Decimal(0)),
            "paid": sum((b["paid"] for b in bills), Decimal(0)),
            "outstanding": sum((b["outstanding"] for b in bills), Decimal(0)), "bills": bills}


def supplier_outstanding(db: Session, supplier_id: UUID) -> dict:
    shop = _shop(db)
    supplier = db.execute(text("SELECT id,name FROM suppliers WHERE shop_id=:shop AND id=:id"),
                          {"shop": shop, "id": supplier_id}).mappings().first()
    if not supplier:
        raise NotFound("supplier not found")
    rows = db.execute(text("""SELECT b.id,b.bill_number,b.bill_date,b.grand_total,
            COALESCE(sum(a.allocated_amount),0) AS paid
        FROM purchase_bills b LEFT JOIN payment_allocations a
          ON a.shop_id=b.shop_id AND a.purchase_bill_id=b.id
        WHERE b.shop_id=:shop AND b.supplier_id=:supplier AND b.status='posted'
        GROUP BY b.id ORDER BY b.bill_date,b.id"""),
        {"shop": shop, "supplier": supplier_id}).mappings().all()
    bills = [{"bill_id": row["id"], "bill_number": row["bill_number"], "bill_date": row["bill_date"],
              "total": Decimal(row["grand_total"]), "paid": Decimal(row["paid"]),
              "outstanding": Decimal(row["grand_total"])-Decimal(row["paid"])} for row in rows]
    return {"supplier_id": supplier_id, "supplier_name": supplier["name"],
            "invoiced": sum((bill["total"] for bill in bills), Decimal(0)),
            "paid": sum((bill["paid"] for bill in bills), Decimal(0)),
            "outstanding": sum((bill["outstanding"] for bill in bills), Decimal(0)), "bills": bills}


def bill_payment_history(db: Session, bill_id: UUID) -> list[dict]:
    shop = _shop(db)
    bill = db.execute(text("SELECT id FROM sales_bills WHERE shop_id=:shop AND id=:id"),
                      {"shop": shop, "id": bill_id}).scalar_one_or_none()
    if not bill:
        raise NotFound("bill not found")
    rows = db.execute(text("""SELECT p.id,p.amount,p.method,p.paid_at,p.reference,a.allocated_amount,a.allocated_at
        FROM payment_allocations a JOIN payments p ON p.shop_id=a.shop_id AND p.id=a.payment_id
        WHERE a.shop_id=:shop AND a.sales_bill_id=:bill ORDER BY a.allocated_at,a.id"""),
        {"shop": shop, "bill": bill_id}).mappings().all()
    return [dict(row) for row in rows]


def purchase_bill_payment_history(db: Session, bill_id: UUID) -> list[dict]:
    shop = _shop(db)
    if not db.execute(text("SELECT id FROM purchase_bills WHERE shop_id=:shop AND id=:id"),
                      {"shop": shop, "id": bill_id}).scalar_one_or_none():
        raise NotFound("purchase bill not found")
    rows = db.execute(text("""SELECT p.id,p.amount,p.method,p.paid_at,p.reference,a.allocated_amount,a.allocated_at
        FROM payment_allocations a JOIN payments p ON p.shop_id=a.shop_id AND p.id=a.payment_id
        WHERE a.shop_id=:shop AND a.purchase_bill_id=:bill ORDER BY a.allocated_at,a.id"""),
        {"shop": shop, "bill": bill_id}).mappings().all()
    return [dict(row) for row in rows]


def balances_summary(db: Session) -> dict:
    """Shop-wide receivables (customers owe us) and payables (we owe suppliers): posted bills minus allocations."""
    shop = _shop(db)
    customers = db.execute(text("""SELECT c.id,c.name,sum(b.grand_total-COALESCE(a.paid,0)) AS outstanding,
            count(*) FILTER (WHERE b.grand_total-COALESCE(a.paid,0) > 0) AS open_bills
        FROM sales_bills b JOIN customers c ON c.shop_id=b.shop_id AND c.id=b.customer_id
        LEFT JOIN (SELECT sales_bill_id,sum(allocated_amount) AS paid FROM payment_allocations
                   WHERE shop_id=:shop AND sales_bill_id IS NOT NULL GROUP BY sales_bill_id) a ON a.sales_bill_id=b.id
        WHERE b.shop_id=:shop AND b.bill_status='posted'
        GROUP BY c.id,c.name HAVING sum(b.grand_total-COALESCE(a.paid,0)) > 0
        ORDER BY outstanding DESC,c.name"""), {"shop": shop}).mappings().all()
    suppliers = db.execute(text("""SELECT s.id,s.name,sum(b.grand_total-COALESCE(a.paid,0)) AS outstanding,
            count(*) FILTER (WHERE b.grand_total-COALESCE(a.paid,0) > 0) AS open_bills
        FROM purchase_bills b JOIN suppliers s ON s.shop_id=b.shop_id AND s.id=b.supplier_id
        LEFT JOIN (SELECT purchase_bill_id,sum(allocated_amount) AS paid FROM payment_allocations
                   WHERE shop_id=:shop AND purchase_bill_id IS NOT NULL GROUP BY purchase_bill_id) a ON a.purchase_bill_id=b.id
        WHERE b.shop_id=:shop AND b.status='posted'
        GROUP BY s.id,s.name HAVING sum(b.grand_total-COALESCE(a.paid,0)) > 0
        ORDER BY outstanding DESC,s.name"""), {"shop": shop}).mappings().all()
    return {"total_receivable_inr": sum((Decimal(r["outstanding"]) for r in customers), Decimal(0)),
            "total_payable_inr": sum((Decimal(r["outstanding"]) for r in suppliers), Decimal(0)),
            "customers": [dict(r) for r in customers], "suppliers": [dict(r) for r in suppliers]}
