"""Draft and confirm sales bills against the target PostgreSQL schema."""
import hashlib
import json
import uuid
from contextlib import nullcontext
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from ...actions import Conflict, NotFound
from .pricing import require_hsn, sale_price, gst_rate
from ...modules.inventory.allocation import Batch, plan_sale_allocation, stock_allocation_policy

CENT = Decimal("0.01")


def _shop_id(db: Session) -> uuid.UUID:
    value = db.info.get("shop_id")
    if value is None:
        raise RuntimeError("active shop context is missing")
    return uuid.UUID(str(value))


def _claim(db: Session, shop, key: str, op: str, payload: dict) -> uuid.UUID | None:
    if not key.strip():
        raise ValueError("idempotency key is required")
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    row_id = uuid.uuid4()
    inserted = db.execute(text("""
        INSERT INTO idempotency_records(id,shop_id,idempotency_key,operation_type,request_hash,status)
        VALUES (:id,:shop,:key,:op,:hash,'processing')
        ON CONFLICT (shop_id,idempotency_key) DO NOTHING RETURNING id
    """), {"id": row_id, "shop": shop, "key": key, "op": op, "hash": digest}).scalar_one_or_none()
    if inserted:
        return None
    prior = db.execute(text("""SELECT operation_type,request_hash,status,result_ref
        FROM idempotency_records WHERE shop_id=:shop AND idempotency_key=:key FOR UPDATE"""),
        {"shop": shop, "key": key}).mappings().one()
    if prior["operation_type"] != op or prior["request_hash"] != digest:
        raise Conflict("idempotency key was used for a different request")
    if prior["status"] != "completed" or not prior["result_ref"]:
        raise Conflict("matching request is still processing")
    return uuid.UUID(prior["result_ref"])


def _finish_key(db: Session, shop, key: str, result: uuid.UUID) -> None:
    db.execute(text("""UPDATE idempotency_records SET status='completed',result_ref=:result
        WHERE shop_id=:shop AND idempotency_key=:key"""),
        {"result": str(result), "shop": shop, "key": key})


def _view(db: Session, shop, bill_id: uuid.UUID) -> dict:
    bill = db.execute(text("""SELECT * FROM sales_bills WHERE shop_id=:shop AND id=:id"""),
                      {"shop": shop, "id": bill_id}).mappings().one()
    lines = db.execute(text("""SELECT * FROM sales_bill_lines
        WHERE shop_id=:shop AND sales_bill_id=:id ORDER BY id"""),
        {"shop": shop, "id": bill_id}).mappings().all()
    return {"id": bill["id"], "bill_number": bill["bill_number"], "customer_id": bill["customer_id"],
            "bill_status": bill["bill_status"], "payment_status": bill["payment_status"],
            "bill_type": bill["bill_type"],
            "subtotal": bill["subtotal"], "discount_total": bill["discount_total"],
            "tax_total": bill["tax_total"], "grand_total": bill["grand_total"],
            "lines": [dict(line) for line in lines]}


def create_bill_draft(db: Session, *, customer_id: uuid.UUID | None, lines: list[dict], idempotency_key: str,
                      transactional: bool = True, bill_type: str | None = None) -> dict:
    if not lines:
        raise ValueError("at least one bill line is required")
    # Default keeps old behaviour: a named customer's bill is credit, a walk-in bill is cash.
    bill_type = bill_type or ("credit" if customer_id else "cash")
    if bill_type not in ("cash", "credit"):
        raise ValueError("bill type must be cash or credit")
    if bill_type == "credit" and not customer_id:
        raise ValueError("a credit bill needs a customer")
    shop = _shop_id(db)
    request = {"customer_id": customer_id, "lines": lines, "bill_type": bill_type}
    with (db.begin() if transactional else nullcontext()):
        replay = _claim(db, shop, idempotency_key, "billing.create_draft", request)
        if replay:
            return _view(db, shop, replay)
        if customer_id and not db.execute(text("SELECT 1 FROM customers WHERE shop_id=:shop AND id=:id"),
                                          {"shop": shop, "id": customer_id}).scalar_one_or_none():
            raise NotFound("customer not found")
        bill_id = uuid.uuid4()
        subtotal = Decimal(0)
        discounts = Decimal(0)
        taxes = Decimal(0)
        prepared = []
        for line in lines:
            qty, discount = Decimal(line["quantity"]), Decimal(line.get("discount", 0))
            tax = Decimal(line["tax"]) if line.get("tax") is not None else None
            if qty <= 0 or discount < 0 or (tax is not None and tax < 0):
                raise ValueError("quantity must be positive; discount and tax cannot be negative")
            if qty != qty.quantize(Decimal("0.001")) or any(
                amount != amount.quantize(CENT) for amount in (discount, tax or Decimal(0))
            ):
                raise ValueError("quantity supports 3 decimal places and bill amounts support 2")
            product = db.execute(text("""SELECT id,name,brand,product_code,base_unit,current_selling_price,tax_rate,hsn_code,wholesale_price
                FROM products WHERE shop_id=:shop AND id=:id AND status='active' FOR SHARE"""),
                {"shop": shop, "id": line["product_id"]}).mappings().first()
            if not product:
                raise NotFound("active product not found")
            require_hsn(product["hsn_code"])
            tier = line.get("price_tier", "retail")
            price = sale_price(product, tier)
            gross = (qty * price).quantize(CENT, rounding=ROUND_HALF_UP)
            if discount > gross:
                raise ValueError("line discount cannot exceed its subtotal")
            if tax is None:  # GST from the product's rate; an unknown rate adds no tax.
                rate = gst_rate(product, line.get("tax_percent"))
                tax = ((gross - discount) * Decimal(rate) / 100).quantize(CENT, rounding=ROUND_HALF_UP) if rate else Decimal(0)
            total = gross - discount + tax
            subtotal += gross
            discounts += discount
            taxes += tax
            prepared.append((line, product, qty, discount, tax, total, rate if line.get("tax") is None else None, price, tier))
        bill_number = f"M-{bill_id.hex[:12].upper()}"
        db.execute(text("""INSERT INTO sales_bills(id,shop_id,customer_id,bill_number,subtotal,discount_total,
            tax_total,grand_total,payment_status,bill_status,bill_type) VALUES (:id,:shop,:customer,:number,:subtotal,
            :discount,:tax,:total,'unpaid','draft',:bill_type)"""),
            {"id": bill_id, "shop": shop, "customer": customer_id, "number": bill_number, "bill_type": bill_type,
             "subtotal": subtotal, "discount": discounts, "tax": taxes, "total": subtotal-discounts+taxes})
        for line, product, qty, discount, tax, total, tax_rate, price, tier in prepared:
            db.execute(text("""INSERT INTO sales_bill_lines(id,shop_id,sales_bill_id,product_id,
                product_name_snapshot,brand_snapshot,product_code_snapshot,quantity,unit,selling_price_snapshot,discount,tax,tax_rate_snapshot,line_total,hsn_code_snapshot,price_tier)
                VALUES (:id,:shop,:bill,:product,:name,:brand,:code,:qty,:unit,:price,:discount,:tax,:tax_rate,:total,:hsn,:tier)"""),
                {"id": uuid.uuid4(), "shop": shop, "bill": bill_id, "product": product["id"],
                 "name": product["name"], "brand": product["brand"], "code": product["product_code"], "qty": qty,
                 "unit": product["base_unit"], "price": price, "hsn": product["hsn_code"], "tier": tier,
                 "discount": discount, "tax": tax, "tax_rate": tax_rate, "total": total})
        _finish_key(db, shop, idempotency_key, bill_id)
    return _view(db, shop, bill_id)


def complete_bill(db: Session, bill_id: uuid.UUID, idempotency_key: str, *, transactional: bool = True) -> dict:
    shop = _shop_id(db)
    payload = {"bill_id": bill_id}
    with (db.begin() if transactional else nullcontext()):
        replay = _claim(db, shop, idempotency_key, "billing.complete", payload)
        if replay:
            return _view(db, shop, replay)
        bill = db.execute(text("""SELECT * FROM sales_bills WHERE shop_id=:shop AND id=:id FOR UPDATE"""),
                          {"shop": shop, "id": bill_id}).mappings().first()
        if not bill:
            raise NotFound("bill not found")
        if bill["bill_status"] == "posted":
            _finish_key(db, shop, idempotency_key, bill_id)
            return _view(db, shop, bill_id)
        if bill["bill_status"] != "draft":
            raise Conflict("only draft bills can be completed")
        showcase = db.execute(text("""SELECT id FROM stock_locations
            WHERE shop_id=:shop AND lower(name)='showcase' AND status='active' FOR UPDATE"""),
            {"shop": shop}).scalar_one_or_none()
        if not showcase:
            raise Conflict("Showcase location is not configured")
        lines = db.execute(text("""SELECT * FROM sales_bill_lines WHERE shop_id=:shop AND sales_bill_id=:bill
            ORDER BY id FOR UPDATE"""), {"shop": shop, "bill": bill_id}).mappings().all()
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        for line in lines:
            balance = db.execute(text("""SELECT quantity FROM inventory_balances
                WHERE shop_id=:shop AND product_id=:product AND location_id=:location FOR UPDATE"""),
                {"shop": shop, "product": line["product_id"], "location": showcase}).scalar_one_or_none()
            if balance is None or Decimal(balance) < Decimal(line["quantity"]):
                raise Conflict(f"insufficient Showcase stock for {line['product_name_snapshot']}")
            raw_batches = db.execute(text("""SELECT id,remaining_quantity,received_at,expiry_date,status,unit_cost_snapshot
                FROM stock_batches WHERE shop_id=:shop AND product_id=:product AND location_id=:location
                AND status='active' AND remaining_quantity > 0 AND (expiry_date IS NULL OR expiry_date >= :today)
                ORDER BY received_at DESC, id DESC FOR UPDATE"""),
                {"shop": shop, "product": line["product_id"], "location": showcase, "today": today}).mappings().all()
            batches = [Batch(row["id"], Decimal(row["remaining_quantity"]), row["received_at"],
                             row["expiry_date"], row["status"]) for row in raw_batches]
            allocation_policy = stock_allocation_policy()
            allocations = plan_sale_allocation(batches, Decimal(line["quantity"]), today, allocation_policy)
            costs = {row["id"]: row["unit_cost_snapshot"] for row in raw_batches}
            for batch_id, quantity in allocations:
                db.execute(text("""UPDATE stock_batches SET remaining_quantity=remaining_quantity-:qty
                    WHERE shop_id=:shop AND id=:id"""), {"qty": quantity, "shop": shop, "id": batch_id})
                db.execute(text("""INSERT INTO stock_batch_allocations
                    (id,shop_id,batch_id,sales_bill_line_id,quantity,unit_cost_snapshot)
                    VALUES (:id,:shop,:batch,:line,:qty,:cost)"""),
                    {"id": uuid.uuid4(), "shop": shop, "batch": batch_id, "line": line["id"],
                     "qty": quantity, "cost": costs[batch_id]})
                db.execute(text("""INSERT INTO stock_movements
                    (id,shop_id,product_id,batch_id,from_location_id,movement_type,quantity,unit,source_type,source_id)
                    VALUES (:id,:shop,:product,:batch,:location,'sale',:qty,:unit,'sales_bill',:bill)"""),
                    {"id": uuid.uuid4(), "shop": shop, "product": line["product_id"], "batch": batch_id,
                     "location": showcase, "qty": quantity, "unit": line["unit"], "bill": bill_id})
            db.execute(text("""UPDATE inventory_balances SET quantity=quantity-:qty,updated_at=now()
                WHERE shop_id=:shop AND product_id=:product AND location_id=:location"""),
                {"qty": line["quantity"], "shop": shop, "product": line["product_id"], "location": showcase})
        cash = bill["bill_type"] == "cash"
        db.execute(text("""UPDATE sales_bills SET bill_status='posted',payment_status=:paid
            WHERE shop_id=:shop AND id=:id"""), {"shop": shop, "id": bill_id, "paid": "paid" if cash else "unpaid"})
        if cash and bill["customer_id"] and Decimal(bill["grand_total"]) > 0:
            # Outstanding is bills minus allocations, so a named customer's cash bill needs a matching receipt.
            payment_id = uuid.uuid4()
            db.execute(text("""INSERT INTO payments(id,shop_id,counterparty_type,customer_id,direction,amount,method,
                paid_at,reference) VALUES (:id,:shop,'customer',:customer,'in',:amount,'cash',now(),:ref)"""),
                {"id": payment_id, "shop": shop, "customer": bill["customer_id"],
                 "amount": bill["grand_total"], "ref": bill["bill_number"]})
            db.execute(text("""INSERT INTO payment_allocations(id,shop_id,payment_id,sales_bill_id,allocated_amount)
                VALUES (:id,:shop,:payment,:bill,:amount)"""),
                {"id": uuid.uuid4(), "shop": shop, "payment": payment_id, "bill": bill_id,
                 "amount": bill["grand_total"]})
        db.execute(text("""INSERT INTO audit_events(id,shop_id,actor_id,event_type,entity_type,entity_id,description)
            VALUES (:id,:shop,:actor,'bill.completed','sales_bill',:entity,:description)"""),
            {"id": uuid.uuid4(), "shop": shop, "actor": db.info.get("user_id"), "entity": bill_id,
             "description": "Cash bill posted and paid" if cash else "Credit bill posted; payment remains unpaid"})
        _finish_key(db, shop, idempotency_key, bill_id)
    return _view(db, shop, bill_id)


def list_bills(db: Session, limit: int = 100) -> list[dict]:
    shop = _shop_id(db)
    ids = db.execute(text("""SELECT id FROM sales_bills WHERE shop_id=:shop
        ORDER BY bill_date DESC,id DESC LIMIT :limit"""), {"shop": shop, "limit": limit}).scalars().all()
    return [_view(db, shop, bill_id) for bill_id in ids]


def get_bill(db: Session, bill_id: uuid.UUID) -> dict:
    shop = _shop_id(db)
    if not db.execute(text("SELECT 1 FROM sales_bills WHERE shop_id=:shop AND id=:id"),
                      {"shop": shop, "id": bill_id}).scalar_one_or_none():
        raise NotFound("bill not found")
    return _view(db, shop, bill_id)


def cancel_draft(db: Session, bill_id: uuid.UUID) -> dict:
    shop = _shop_id(db)
    with db.begin():
        bill = db.execute(text("SELECT bill_status FROM sales_bills WHERE shop_id=:shop AND id=:id FOR UPDATE"),
                          {"shop": shop, "id": bill_id}).mappings().first()
        if not bill:
            raise NotFound("bill not found")
        if bill["bill_status"] == "cancelled":
            return _view(db, shop, bill_id)
        if bill["bill_status"] != "draft":
            raise Conflict("only draft bills can be cancelled")
        db.execute(text("UPDATE sales_bills SET bill_status='cancelled' WHERE shop_id=:shop AND id=:id"),
                   {"shop": shop, "id": bill_id})
        db.execute(text("""INSERT INTO audit_events(id,shop_id,actor_id,event_type,entity_type,entity_id,description)
            VALUES (:id,:shop,:actor,'bill.cancelled','sales_bill',:entity,'Draft bill cancelled')"""),
            {"id": uuid.uuid4(), "shop": shop, "actor": db.info.get("user_id"), "entity": bill_id})
    return _view(db, shop, bill_id)
