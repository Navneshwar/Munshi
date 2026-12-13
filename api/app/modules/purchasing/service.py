from decimal import ROUND_HALF_UP, Decimal
import uuid
from contextlib import nullcontext
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...actions import Conflict, NotFound
from ..billing.pricing import require_hsn
from ...models import Inventory, Item, StockMovement, Supplier
from .models import PurchaseBill, PurchaseBillLine


def percent_tax(source: dict, taxable: Decimal, tax: Decimal) -> Decimal:
    """A line may give tax as a percent of (gross - discount) instead of a rupee amount."""
    percent = source.get("tax_percent")
    if percent is None:
        return tax
    percent = Decimal(percent)
    if percent < 0 or percent > 100:
        raise ValueError("tax percent must be between 0 and 100")
    return (taxable * percent / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _view(db: Session, bill: PurchaseBill) -> dict:
    lines = db.scalars(select(PurchaseBillLine).where(
        PurchaseBillLine.purchase_bill_id == bill.id).order_by(PurchaseBillLine.id)).all()
    return {"id": bill.id, "supplier_id": bill.supplier_id, "bill_number": bill.bill_number,
            "bill_date": bill.bill_date, "due_date": bill.due_date, "status": bill.status,
            "subtotal": bill.subtotal, "discount_total": bill.discount_total, "tax_total": bill.tax_total,
            "grand_total": bill.grand_total,
            "lines": [{"id": line.id, "product_id": line.product_id,
                       "description": line.description_snapshot, "quantity": line.quantity,
                       "received_quantity": line.received_quantity, "unit": line.unit,
                       "unit_cost": line.unit_cost, "tax": line.tax, "tax_rate_snapshot": line.tax_rate_snapshot, "line_total": line.line_total} for line in lines]}


def create(db: Session, data: dict, *, transactional: bool = True) -> dict:
    if db.bind.dialect.name == "postgresql":
        return _create_postgres(db, data, transactional=transactional)
    supplier = db.get(Supplier, data["supplier_id"])
    if supplier is None or supplier.status != "active":
        raise NotFound("active supplier not found")
    if data.get("due_date") and data["due_date"] < data["bill_date"]:
        raise ValueError("due date cannot be before bill date")
    subtotal = Decimal(0)
    discount_total = Decimal(0)
    tax_total = Decimal(0)
    lines = []
    for source in data["lines"]:
        item = db.get(Item, source["product_id"])
        if item is None:
            raise NotFound(f"product {source['product_id']} not found")
        qty, cost = Decimal(source["quantity"]), Decimal(source["unit_cost"])
        discount, tax = Decimal(source.get("discount", 0)), Decimal(source.get("tax", 0))
        gross = (qty * cost).quantize(Decimal("0.01"))
        tax = percent_tax(source, gross - discount, tax)
        total = gross - discount + tax
        if discount > gross or total < 0:
            raise ValueError("line discount cannot exceed line subtotal")
        subtotal += gross
        discount_total += discount
        tax_total += tax
        lines.append(PurchaseBillLine(product_id=item.id, description_snapshot=source.get("description") or item.label,
                                      quantity=qty, unit=source["unit"], unit_cost=cost, discount=discount,
                                      tax=tax, tax_rate_snapshot=Decimal(source["tax_percent"]) if source.get("tax_percent") is not None else None,
                                      line_total=total, received_quantity=0))
    bill = PurchaseBill(supplier_id=supplier.id, bill_number=(data.get("bill_number") or "").strip() or None,
                        bill_date=data["bill_date"], due_date=data.get("due_date"),
                        payment_terms_snapshot=data.get("payment_terms_snapshot"), subtotal=subtotal,
                        discount_total=discount_total, tax_total=tax_total,
                        grand_total=subtotal-discount_total+tax_total, status="draft")
    db.add(bill)
    try:
        db.flush()
        for line in lines:
            line.purchase_bill_id = bill.id
            db.add(line)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("supplier bill number already exists") from exc
    return _view(db, bill)


def list_bills(db: Session, limit: int = 100) -> list[dict]:
    if db.bind.dialect.name == "postgresql":
        shop = _shop_id(db)
        rows = db.execute(text("SELECT id FROM purchase_bills WHERE shop_id=:shop ORDER BY bill_date DESC,id DESC LIMIT :limit"),
                          {"shop": shop, "limit": limit}).scalars().all()
        return [_get_postgres(db, shop, row) for row in rows]
    rows = db.scalars(select(PurchaseBill).order_by(PurchaseBill.bill_date.desc(), PurchaseBill.id.desc()).limit(limit)).all()
    return [_view(db, row) for row in rows]


def get_bill(db: Session, bill_id: int) -> dict:
    if db.bind.dialect.name == "postgresql":
        return _get_postgres(db, _shop_id(db), UUID(str(bill_id)))
    row = db.get(PurchaseBill, bill_id)
    if row is None:
        raise NotFound("purchase bill not found")
    return _view(db, row)


def post(db: Session, bill_id: int, *, transactional: bool = True, payment_method: str | None = None) -> dict:
    if db.bind.dialect.name == "postgresql":
        return _post_postgres(db, UUID(str(bill_id)), transactional=transactional, payment_method=payment_method)
    bill = db.scalar(select(PurchaseBill).where(PurchaseBill.id == bill_id).with_for_update())
    if bill is None:
        raise NotFound("purchase bill not found")
    if bill.status == "posted":
        return _view(db, bill)
    if bill.status != "draft":
        raise Conflict("only draft purchase bills can be posted")
    lines = db.scalars(select(PurchaseBillLine).where(PurchaseBillLine.purchase_bill_id == bill.id).with_for_update()).all()
    for line in lines:
        if line.quantity != line.quantity.to_integral_value():
            raise ValueError("fractional receipts are unsupported by integer inventory quantities")
        qty = int(line.quantity)
        inv = db.get(Inventory, (line.product_id, "godown"))
        if inv is None:
            inv = Inventory(item_id=line.product_id, location="godown", qty=0)
            db.add(inv)
        inv.qty += qty
        line.received_quantity = line.quantity
        db.add(StockMovement(item_id=line.product_id, from_location=None, to_location="godown", qty=qty,
                             reason="receive"))
    bill.status = "posted"
    db.commit()
    return _view(db, bill)


def cancel_draft(db: Session, bill_id: int) -> dict:
    if db.bind.dialect.name != "postgresql":
        bill = db.scalar(select(PurchaseBill).where(PurchaseBill.id == bill_id).with_for_update())
        if bill is None:
            raise NotFound("purchase bill not found")
        if bill.status == "cancelled":
            return _view(db, bill)
        if bill.status != "draft":
            raise Conflict("only draft purchase bills can be cancelled")
        bill.status = "cancelled"
        db.commit()
        return _view(db, bill)
    shop = _shop_id(db)
    with db.begin():
        bill = db.execute(text("SELECT status FROM purchase_bills WHERE shop_id=:shop AND id=:id FOR UPDATE"),
                          {"shop": shop, "id": UUID(str(bill_id))}).mappings().first()
        if not bill:
            raise NotFound("purchase bill not found")
        if bill["status"] == "cancelled":
            return _get_postgres(db, shop, UUID(str(bill_id)))
        if bill["status"] != "draft":
            raise Conflict("only draft purchase bills can be cancelled")
        db.execute(text("UPDATE purchase_bills SET status='cancelled' WHERE shop_id=:shop AND id=:id"),
                   {"shop": shop, "id": UUID(str(bill_id))})
        db.execute(text("""INSERT INTO audit_events(shop_id,actor_id,event_type,entity_type,entity_id,description)
            VALUES(:shop,:actor,'purchase_bill.cancelled','purchase_bill',:id,'Draft purchase bill cancelled')"""),
            {"shop": shop, "actor": db.info.get("user_id"), "id": UUID(str(bill_id))})
    return _get_postgres(db, shop, UUID(str(bill_id)))


def _shop_id(db: Session) -> UUID:
    value = db.info.get("shop_id")
    if value is None:
        raise RuntimeError("active shop context is missing")
    return UUID(str(value))


def _get_postgres(db: Session, shop: UUID, bill_id: UUID) -> dict:
    bill = db.execute(text("SELECT * FROM purchase_bills WHERE shop_id=:shop AND id=:id"),
                      {"shop": shop, "id": bill_id}).mappings().first()
    if bill is None:
        raise NotFound("purchase bill not found")
    lines = db.execute(text("SELECT * FROM purchase_bill_lines WHERE shop_id=:shop AND purchase_bill_id=:id ORDER BY id"),
                       {"shop": shop, "id": bill_id}).mappings().all()
    return {"id": bill["id"], "supplier_id": bill["supplier_id"], "bill_number": bill["bill_number"],
            "bill_date": bill["bill_date"], "due_date": bill["due_date"], "status": bill["status"],
            "payment_terms_snapshot": bill["payment_terms_snapshot"],
            "subtotal": bill["subtotal"], "discount_total": bill["discount_total"],
            "tax_total": bill["tax_total"], "grand_total": bill["grand_total"],
            "lines": [{"id": line["id"], "product_id": line["product_id"],
                       "description": line["description_snapshot"], "description_snapshot": line["description_snapshot"],
                       "product_name_snapshot": line["product_name_snapshot"], "brand_snapshot": line["brand_snapshot"],
                       "hsn_code_snapshot": line["hsn_code_snapshot"], "discount": line["discount"],
                       "quantity": line["quantity"],
                       "received_quantity": line["received_quantity"], "unit": line["unit"],
                       "unit_cost": line["unit_cost"], "tax": line["tax"], "tax_rate_snapshot": line["tax_rate_snapshot"], "line_total": line["line_total"]} for line in lines]}


def _create_postgres(db: Session, data: dict, *, transactional: bool = True) -> dict:
    shop = _shop_id(db)
    with (db.begin() if transactional else nullcontext()):
        bill_id = _create_postgres_in_transaction(db, shop, data)
    return _get_postgres(db, shop, bill_id)


def _create_postgres_in_transaction(db: Session, shop: UUID, data: dict) -> UUID:
    supplier_id = UUID(str(data["supplier_id"]))
    if not db.execute(text("SELECT 1 FROM suppliers WHERE shop_id=:shop AND id=:id AND status='active'"),
                      {"shop": shop, "id": supplier_id}).scalar_one_or_none():
        raise NotFound("active supplier not found")
    if data.get("due_date") and data["due_date"] < data["bill_date"]:
        raise ValueError("due date cannot be before bill date")
    subtotal = discount_total = tax_total = Decimal(0)
    prepared = []
    for source in data["lines"]:
        product_id = UUID(str(source["product_id"]))
        product = db.execute(text("SELECT name,brand,base_unit,hsn_code FROM products WHERE shop_id=:shop AND id=:id AND status='active'"),
                             {"shop": shop, "id": product_id}).mappings().first()
        if not product:
            raise NotFound("active product not found")
        require_hsn(product["hsn_code"])
        quantity, cost = Decimal(source["quantity"]), Decimal(source["unit_cost"])
        discount, tax = Decimal(source.get("discount", 0)), Decimal(source.get("tax", 0))
        gross = (quantity * cost).quantize(Decimal("0.01"))
        tax = percent_tax(source, gross - discount, tax)
        total = gross - discount + tax
        if discount > gross or total < 0:
            raise ValueError("line discount cannot exceed line subtotal")
        subtotal += gross
        discount_total += discount
        tax_total += tax
        prepared.append({"product_id": product_id, "quantity": quantity, "cost": cost,
                         "discount": discount, "tax": tax, "tax_rate": Decimal(source["tax_percent"]) if source.get("tax_percent") is not None else None, "total": total,
                         "unit": source["unit"], "product_name": product["name"], "brand": product["brand"], "hsn": product["hsn_code"],
                         "description": source.get("description") or product["name"]})
    bill_id = uuid.uuid4()
    db.execute(text("""INSERT INTO purchase_bills(id,shop_id,supplier_id,bill_number,bill_date,due_date,
        subtotal,discount_total,tax_total,grand_total,payment_terms_snapshot)
        VALUES (:id,:shop,:supplier,:number,:date,:due,:subtotal,:discount,:tax,:grand,:terms)"""),
        {"id": bill_id, "shop": shop, "supplier": supplier_id, "number": (data.get("bill_number") or "").strip() or None,
         "date": data["bill_date"], "due": data.get("due_date"), "subtotal": subtotal,
         "discount": discount_total, "tax": tax_total, "grand": subtotal-discount_total+tax_total,
         "terms": data.get("payment_terms_snapshot")})
    for line in prepared:
        db.execute(text("""INSERT INTO purchase_bill_lines(id,shop_id,purchase_bill_id,product_id,
            product_name_snapshot,brand_snapshot,description_snapshot,quantity,unit,unit_cost,discount,tax,tax_rate_snapshot,line_total,hsn_code_snapshot)
            VALUES (:id,:shop,:bill,:product,:product_name,:brand,:description,:quantity,:unit,:cost,:discount,:tax,:tax_rate,:total,:hsn)"""),
            {"id": uuid.uuid4(), "shop": shop, "bill": bill_id, "product": line["product_id"],
             "product_name": line["product_name"], "brand": line["brand"], "hsn": line["hsn"],
             "description": line["description"], "quantity": line["quantity"], "unit": line["unit"],
             "cost": line["cost"], "discount": line["discount"], "tax": line["tax"], "tax_rate": line["tax_rate"], "total": line["total"]})
    return bill_id


def _post_postgres(db: Session, bill_id: UUID, *, transactional: bool = True,
                   payment_method: str | None = None) -> dict:
    shop = _shop_id(db)
    with (db.begin() if transactional else nullcontext()):
        bill = db.execute(text("SELECT status,supplier_id,grand_total,payment_terms_snapshot FROM purchase_bills WHERE shop_id=:shop AND id=:id FOR UPDATE"),
                          {"shop": shop, "id": bill_id}).mappings().first()
        if not bill:
            raise NotFound("purchase bill not found")
        if bill["status"] == "posted":
            return _get_postgres(db, shop, bill_id)
        if bill["status"] != "draft":
            raise Conflict("only draft purchase bills can be posted")
        terms = (bill["payment_terms_snapshot"] or "credit").strip().lower()
        if terms not in ("cash", "credit"):
            raise Conflict("purchase payment terms must be cash or credit")
        if terms == "cash" and not (payment_method and payment_method.strip()):
            raise ValueError("payment method is required for a cash purchase")
        if terms == "credit" and payment_method:
            raise ValueError("payment method is only used for cash purchases")
        db.execute(text("UPDATE purchase_bills SET status='posted' WHERE shop_id=:shop AND id=:id"),
                   {"shop": shop, "id": bill_id})
        if terms == "cash" and Decimal(bill["grand_total"]) > 0:
            from ..payments.service import record_payment, allocate_payment
            from datetime import datetime, timezone
            payment = record_payment(db, counterparty_type="supplier", customer_id=None,
                supplier_id=bill["supplier_id"], direction="out", amount=Decimal(bill["grand_total"]),
                method=payment_method.strip(), paid_at=datetime.now(timezone.utc),
                idempotency_key=f"purchase-cash-payment:{bill_id}", reference=f"Purchase bill {bill_id}",
                transactional=False)
            allocate_payment(db, payment["id"], [{"bill_id": bill_id, "amount": Decimal(bill["grand_total"])}],
                f"purchase-cash-allocation:{bill_id}", transactional=False)
        db.execute(text("""INSERT INTO audit_events(shop_id,actor_id,event_type,entity_type,entity_id,description)
            VALUES(:shop,:actor,'purchase_bill.posted','purchase_bill',:id,
                   'Posted supplier purchase bill; stock awaits physical receipt')"""),
            {"shop": shop, "actor": db.info.get("user_id"), "id": bill_id})
    return _get_postgres(db, shop, bill_id)
