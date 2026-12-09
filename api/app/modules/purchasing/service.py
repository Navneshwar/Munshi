from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...actions import Conflict, NotFound
from ...models import Inventory, Item, StockMovement, Supplier
from .models import PurchaseBill, PurchaseBillLine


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
                       "unit_cost": line.unit_cost, "line_total": line.line_total} for line in lines]}


def create(db: Session, data: dict) -> dict:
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
        total = gross - discount + tax
        if discount > gross or total < 0:
            raise ValueError("line discount cannot exceed line subtotal")
        subtotal += gross
        discount_total += discount
        tax_total += tax
        lines.append(PurchaseBillLine(product_id=item.id, description_snapshot=source.get("description") or item.label,
                                      quantity=qty, unit=source["unit"], unit_cost=cost, discount=discount,
                                      tax=tax, line_total=total, received_quantity=0))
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
    rows = db.scalars(select(PurchaseBill).order_by(PurchaseBill.bill_date.desc(), PurchaseBill.id.desc()).limit(limit)).all()
    return [_view(db, row) for row in rows]


def get_bill(db: Session, bill_id: int) -> dict:
    row = db.get(PurchaseBill, bill_id)
    if row is None:
        raise NotFound("purchase bill not found")
    return _view(db, row)


def post(db: Session, bill_id: int) -> dict:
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
