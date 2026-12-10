"""Validated catalogue, contact, request, settings and billing operations."""
from collections import defaultdict

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import actions, briefing
from .db import now
from .normalise import normalize_alias
from .modules.catalogue import service as catalogue_service
from .models import (
    Bill,
    BillLine,
    Customer,
    CustomerRequest,
    CustomerRequestHistory,
    Inventory,
    Item,
    ItemAlias,
    ShopSettings,
    StockMovement,
    Supplier,
)

STATUSES = {"waiting", "arrived", "called", "undone"}
TRANSITIONS = {"waiting": {"arrived", "called"}, "arrived": {"called"}, "called": set(), "undone": set()}


def _item(db: Session, item_id: int) -> Item:
    row = db.get(Item, item_id)
    if row is None:
        raise actions.NotFound("item not found")
    return row


def _supplier(db: Session, supplier_id: int | None) -> Supplier | None:
    if supplier_id is None:
        return None
    row = db.get(Supplier, supplier_id)
    if row is None:
        raise actions.NotFound("supplier not found")
    return row


def item_view(db: Session, item: Item) -> dict:
    return {
        **briefing.item_view(db, item),
        "brand": item.brand,
        "supplier_id": item.supplier_id,
        "aliases": [alias.alias for alias in item.aliases],
    }


def create_item(db: Session, data: dict, commit: bool = True) -> dict:
    name = data["name"].strip()
    size = (data.get("size") or "").strip() or None
    if not name:
        raise ValueError("name is required")
    if db.scalar(select(Item.id).where(func.lower(Item.name) == name.lower(), Item.size == size)):
        raise actions.Conflict("a product with this name and size already exists")
    supplier = _supplier(db, data.get("supplier_id"))
    row = Item(
        name=name,
        size=size,
        unit=data.get("unit", "pcs").strip() or "pcs",
        brand=data.get("brand"),
        price_inr=data.get("price_inr"),
        reorder_level=data.get("reorder_level", 0),
        supplier=supplier,
        aliases=[ItemAlias(alias=a.strip().lower(), normalized_alias=normalize_alias(a), source="legacy_api")
                 for a in data.get("aliases", []) if a.strip()],
    )
    try:
        db.add(row)
        db.flush()
        db.add_all([
            Inventory(item_id=row.id, location="showcase", qty=data.get("showcase", 0)),
            Inventory(item_id=row.id, location="godown", qty=data.get("godown", 0)),
        ])
        catalogue_service.record_initial_price(db, row, "legacy_item_create")
        if commit:
            db.commit()
        else:
            db.flush()
    except Exception:
        db.rollback()
        raise
    return item_view(db, row)


def update_item(db: Session, item_id: int, changes: dict) -> dict:
    row = _item(db, item_id)
    for field in ("name", "unit", "reorder_level"):
        if field in changes and changes[field] is None:
            raise ValueError(f"{field} cannot be null")
    if "supplier_id" in changes:
        row.supplier = _supplier(db, changes["supplier_id"])
        changes.pop("supplier_id")
    if "price_inr" in changes:
        catalogue_service.record_price_change(db, row, changes.pop("price_inr"), "legacy_item_update")
    has_aliases = "aliases" in changes
    aliases = changes.pop("aliases", None) if has_aliases else None
    if has_aliases and aliases is None:
        aliases = []
    if "name" in changes:
        changes["name"] = changes["name"].strip()
        if not changes["name"]:
            raise ValueError("name cannot be empty")
    if "size" in changes:
        changes["size"] = (changes["size"] or "").strip() or None
    proposed_name = changes.get("name", row.name)
    proposed_size = changes.get("size", row.size)
    duplicate = db.scalar(select(Item.id).where(func.lower(Item.name) == proposed_name.lower(),
                                                   Item.size == proposed_size, Item.id != row.id))
    if duplicate:
        raise actions.Conflict("a product with this name and size already exists")
    for key, value in changes.items():
        setattr(row, key, value)
    if aliases is not None:
        row.aliases = [ItemAlias(alias=a.strip().lower(), normalized_alias=normalize_alias(a), source="legacy_api")
                       for a in aliases if a.strip()]
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return item_view(db, row)


def inventory_rows(db: Session, q: str = "", attention: bool = False) -> list[dict]:
    needle = q.strip().casefold()
    rows = db.scalars(select(Item).order_by(Item.name, Item.id)).all()
    out = []
    for item in rows:
        view = item_view(db, item)
        if needle and needle not in item.label.casefold() and not any(needle in a.casefold() for a in view["aliases"]):
            continue
        view["showcase_restock"] = (view["showcase"] == 0 or view["showcase"] < item.reorder_level) and view["godown"] > 0
        view["supplier_reorder"] = view["total"] <= item.reorder_level
        view["showcase_restock_qty"] = min(
            max(1, item.reorder_level - view["showcase"]) if view["showcase_restock"] else 0,
            view["godown"],
        )
        view["supplier_reorder_qty"] = briefing.suggested_qty(item.reorder_level, view["total"])
        view["recommended_action"] = (
            "both" if view["showcase_restock"] and view["supplier_reorder"] else
            "bring_from_godown" if view["showcase_restock"] else
            "reorder_from_supplier" if view["supplier_reorder"] else "none"
        )
        if not attention or view["recommended_action"] != "none":
            out.append(view)
    return out


def movement_history(db: Session, item_id: int | None = None, limit: int = 100) -> list[dict]:
    q = select(StockMovement).order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
    if item_id is not None:
        q = q.where(StockMovement.item_id == item_id)
    return [{"id": m.id, "item_id": m.item_id, "item": _item(db, m.item_id).label,
             "from": m.from_location, "to": m.to_location, "qty": m.qty,
             "reason": m.reason, "created_at": m.created_at.isoformat()}
            for m in db.scalars(q.limit(limit)).all()]


def _record_status(db: Session, request: CustomerRequest, status: str) -> None:
    if status not in STATUSES:
        raise ValueError("status must be waiting, arrived, called, or undone")
    if status not in TRANSITIONS[request.status]:
        raise actions.Conflict(f"request cannot move from {request.status} to {status}")
    db.add(CustomerRequestHistory(request_id=request.id, from_status=request.status, to_status=status))
    request.status = status
    if status == "arrived":
        request.arrived_at = now()
    elif status == "called":
        request.called_at = now()


def create_request(db: Session, data: dict) -> dict:
    customer_id, item_id = data.get("customer_id"), data.get("item_id")
    if customer_id is not None and db.get(Customer, customer_id) is None:
        raise actions.NotFound("customer not found")
    product = _item(db, item_id) if item_id is not None else None
    item_text = (data.get("item_text") or (product.label if product else "")).strip()
    if not item_text:
        raise ValueError("item_id or item_text is required")
    request = CustomerRequest(item_id=item_id, item_text=item_text, customer_id=customer_id,
                              count=data.get("count", 1), status="waiting")
    db.add(request)
    db.flush()
    db.add(CustomerRequestHistory(request_id=request.id, from_status=None, to_status="waiting"))
    db.commit()
    return briefing.request_view(request)


def request_list(db: Session, status: str | None = None, q: str = "") -> list[dict]:
    if status is not None and status not in STATUSES:
        raise ValueError("status must be waiting, arrived, called, or undone")
    query = select(CustomerRequest).order_by(CustomerRequest.created_at.desc(), CustomerRequest.id.desc())
    if status:
        query = query.where(CustomerRequest.status == status)
    elif status is None:
        query = query.where(CustomerRequest.status != "undone")
    needle = q.strip().casefold()
    rows = db.scalars(query).all()
    if needle:
        rows = [r for r in rows if needle in (r.item_text or "").casefold()
                or needle in (r.customer.name if r.customer else "").casefold()]
    return [briefing.request_view(r) for r in rows]


def request_detail(db: Session, request_id: int) -> dict:
    row = db.get(CustomerRequest, request_id)
    if row is None:
        raise actions.NotFound("request not found")
    return {**briefing.request_view(row), "history": [
        {"from_status": h.from_status, "to_status": h.to_status, "created_at": h.created_at.isoformat()}
        for h in row.history
    ]}


def update_request_status(db: Session, request_id: int, status: str) -> dict:
    row = db.get(CustomerRequest, request_id)
    if row is None:
        raise actions.NotFound("request not found")
    _record_status(db, row, status)
    db.commit()
    return request_detail(db, request_id)


def _contact_view(row: Customer | Supplier) -> dict:
    if isinstance(row, Customer):
        return {"id": row.id, "name": row.name, "phone": row.phone, "email": row.email,
                "address": row.address, "customer_type": row.customer_type, "status": row.status,
                "notes": row.notes, "created_at": row.created_at, "updated_at": row.updated_at}
    return {"id": row.id, "name": row.name, "whatsapp": row.whatsapp, "contact_person": row.contact_person,
            "phone": row.phone, "email": row.email, "address": row.address,
            "tax_business_identifier": row.tax_business_identifier, "payment_terms": row.payment_terms,
            "credit_period_days": row.credit_period_days, "credit_limit": row.credit_limit,
            "status": row.status, "notes": row.notes, "created_at": row.created_at, "updated_at": row.updated_at}


def _contact_name_check(db: Session, model, name: str, exclude_id: int | None = None) -> str:
    name = name.strip()
    if not name:
        raise ValueError("name is required")
    query = select(model.id).where(func.lower(model.name) == name.casefold())
    if exclude_id is not None:
        query = query.where(model.id != exclude_id)
    if db.scalar(query):
        raise actions.Conflict("a contact with this name already exists")
    return name


def list_contacts(db: Session, kind: str, q: str = "") -> list[dict]:
    needle = q.strip().casefold()
    profiles = briefing.customer_directory(db) if kind == "customer" else briefing.supplier_directory(db)
    return [profile for profile in profiles if not needle or needle in profile["name"].casefold()]


def get_contact(db: Session, kind: str, contact_id: int) -> dict:
    model = Customer if kind == "customer" else Supplier
    row = db.get(model, contact_id)
    if row is None:
        raise actions.NotFound(f"{kind} not found")
    if kind == "customer":
        profile = next(c for c in briefing.customer_directory(db) if c["id"] == row.id)
        return {**profile, **_contact_view(row)}
    profile = next(s for s in briefing.supplier_directory(db) if s["id"] == row.id)
    return {**profile, **_contact_view(row)}


def create_contact(db: Session, kind: str, data: dict, commit: bool = True) -> dict:
    model = Customer if kind == "customer" else Supplier
    fields = {"name": _contact_name_check(db, model, data["name"])}
    allowed = ({"phone", "email", "address", "customer_type", "status", "notes"} if kind == "customer"
               else {"whatsapp", "contact_person", "phone", "email", "address", "tax_business_identifier",
                     "payment_terms", "credit_period_days", "credit_limit", "status", "notes"})
    fields.update({key: value for key, value in data.items() if key in allowed})
    if kind == "supplier":
        fields["whatsapp"] = fields.get("whatsapp") or ""
    row = model(**fields)
    db.add(row)
    if commit:
        db.commit()
    else:
        db.flush()
    return _contact_view(row)


def update_contact(db: Session, kind: str, contact_id: int, changes: dict) -> dict:
    model = Customer if kind == "customer" else Supplier
    row = db.get(model, contact_id)
    if row is None:
        raise actions.NotFound(f"{kind} not found")
    if "name" in changes:
        if changes["name"] is None:
            raise ValueError("name cannot be null")
        changes["name"] = _contact_name_check(db, model, changes["name"], contact_id)
    allowed = ({"name", "phone", "email", "address", "customer_type", "status", "notes"} if kind == "customer"
               else {"name", "whatsapp", "contact_person", "phone", "email", "address",
                     "tax_business_identifier", "payment_terms", "credit_period_days", "credit_limit", "status", "notes"})
    if set(changes) - allowed:
        raise ValueError("unsupported contact fields")
    if kind == "supplier" and "whatsapp" in changes and changes["whatsapp"] is None:
        raise ValueError("whatsapp cannot be null")
    for key, value in changes.items():
        setattr(row, key, value)
    db.commit()
    return _contact_view(row)


def delete_contact(db: Session, kind: str, contact_id: int) -> dict:
    model = Customer if kind == "customer" else Supplier
    row = db.get(model, contact_id)
    if row is None:
        raise actions.NotFound(f"{kind} not found")

    detached = {}
    if kind == "customer":
        requests = db.scalars(select(CustomerRequest).where(CustomerRequest.customer_id == contact_id)).all()
        bills = db.scalars(select(Bill).where(Bill.customer_id == contact_id)).all()
        for request in requests:
            request.customer_id = None
        for bill in bills:
            bill.customer_id = None
        detached = {"requests": len(requests), "bills": len(bills)}
    else:
        items = db.scalars(select(Item).where(Item.supplier_id == contact_id)).all()
        for item in items:
            item.supplier_id = None
        detached = {"items": len(items)}

    try:
        db.delete(row)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"deleted": True, "kind": kind, "id": contact_id, "detached": detached}


def get_settings(db: Session) -> dict:
    row = db.get(ShopSettings, 1)
    if row is None:
        return {"shop_name": "", "phone": "", "address": "", "language": "Tamil", "units": {}}
    return {"shop_name": row.shop_name, "phone": row.phone, "address": row.address,
            "language": row.language, "units": row.units or {}}


def update_settings(db: Session, changes: dict) -> dict:
    for key in ("shop_name", "phone", "address", "language", "units"):
        if key in changes and changes[key] is None:
            raise ValueError(f"{key} cannot be null")
    row = db.get(ShopSettings, 1)
    if row is None:
        row = ShopSettings(id=1)
        db.add(row)
    for key, value in changes.items():
        setattr(row, key, value)
    db.commit()
    return get_settings(db)


def _bill_view(bill: Bill) -> dict:
    return {
        "id": bill.id,
        "customer_id": bill.customer_id,
        "customer": bill.customer.name if bill.customer else None,
        "status": bill.status,
        "total_inr": bill.total_inr,
        "created_at": bill.created_at.isoformat(),
        "completed_at": bill.completed_at.isoformat() if bill.completed_at else None,
        "lines": [{"id": line.id, "item_id": line.item_id, "item_name": line.item_name,
                   "item_size": line.item_size, "label": f"{line.item_name} {line.item_size}" if line.item_size else line.item_name,
                   "unit": line.unit, "qty": line.qty, "unit_price_inr": line.unit_price_inr,
                   "amount_inr": line.amount_inr} for line in bill.lines],
    }


def create_bill(db: Session, data: dict) -> dict:
    key = (data.get("idempotency_key") or "").strip()
    if not key:
        raise ValueError("idempotency_key is required")
    if not data.get("lines"):
        raise ValueError("a bill must contain at least one line")
    if any(line.get("qty", 0) <= 0 for line in data["lines"]):
        raise ValueError("bill quantities must be positive")
    existing = db.scalar(select(Bill).where(Bill.idempotency_key == key))
    normalized = sorted((line["item_id"], line["qty"]) for line in data["lines"])
    if existing:
        saved = sorted((line.item_id, line.qty) for line in existing.lines)
        if saved != normalized or existing.customer_id != data.get("customer_id"):
            raise actions.Conflict("idempotency key was already used for a different bill")
        return _bill_view(existing)
    customer_id = data.get("customer_id")
    if customer_id is not None and db.get(Customer, customer_id) is None:
        raise actions.NotFound("customer not found")
    bill = Bill(customer_id=customer_id, idempotency_key=key, status="draft")
    total = 0
    try:
        for entry in data["lines"]:
            product = _item(db, entry["item_id"])
            if product.price_inr is None:
                raise ValueError(f"price is not set for {product.label}")
            qty, price = entry["qty"], product.price_inr
            amount = qty * price
            total += amount
            bill.lines.append(BillLine(item_id=product.id, item_name=product.name, item_size=product.size,
                                       unit=product.unit, qty=qty, unit_price_inr=price, amount_inr=amount))
        bill.total_inr = total
        db.add(bill)
        db.commit()
    except IntegrityError:
        db.rollback()
        duplicate = db.scalar(select(Bill).where(Bill.idempotency_key == key))
        if duplicate:
            saved = sorted((line.item_id, line.qty) for line in duplicate.lines)
            if saved == normalized and duplicate.customer_id == customer_id:
                return _bill_view(duplicate)
            raise actions.Conflict("idempotency key was already used for a different bill")
        raise
    except Exception:
        db.rollback()
        raise
    return _bill_view(bill)


def get_bill(db: Session, bill_id: int) -> dict:
    bill = db.get(Bill, bill_id)
    if bill is None:
        raise actions.NotFound("bill not found")
    return _bill_view(bill)


def list_bills(db: Session, limit: int = 100) -> list[dict]:
    rows = db.scalars(select(Bill).where(Bill.status == "completed")
                      .order_by(Bill.completed_at.desc(), Bill.id.desc()).limit(limit)).all()
    return [_bill_view(b) for b in rows]


def complete_bill(db: Session, bill_id: int, commit: bool = True) -> dict:
    bill = db.get(Bill, bill_id)
    if bill is None:
        raise actions.NotFound("bill not found")
    if bill.status == "completed":
        return _bill_view(bill)
    if not bill.lines:
        raise ValueError("a bill must contain at least one line")
    required: dict[int, int] = defaultdict(int)
    for line in bill.lines:
        required[line.item_id] += line.qty
    try:
        # Claim completion inside the same transaction as stock changes. A concurrent retry can only
        # proceed if it still sees a draft; rollback releases the claim if any stock check fails.
        claim = db.execute(update(Bill).where(Bill.id == bill.id, Bill.status == "draft")
                           .values(status="completed", completed_at=now()))
        if claim.rowcount != 1:
            db.rollback()
            db.refresh(bill)
            if bill.status == "completed":
                return _bill_view(bill)
            raise actions.Conflict("bill is no longer available for completion")
        for item_id, qty in required.items():
            balance = db.get(Inventory, (item_id, "showcase"))
            have = balance.qty if balance else 0
            product = _item(db, item_id)
            if have < qty:
                raise actions.Conflict(f"Not enough showcase stock for {product.label}: {have} available, {qty} needed. Bring stock from godown first.")
        for item_id, qty in required.items():
            result = db.execute(
                update(Inventory).where(Inventory.item_id == item_id, Inventory.location == "showcase",
                                        Inventory.qty >= qty).values(qty=Inventory.qty - qty)
            )
            if result.rowcount != 1:
                product = _item(db, item_id)
                raise actions.Conflict(f"Showcase stock changed for {product.label}; refresh the bill and try again.")
        for line in bill.lines:
            db.add(StockMovement(item_id=line.item_id, from_location="showcase", to_location=None,
                                 qty=line.qty, reason="sale"))
        if commit:
            db.commit()
        else:
            db.flush()
    except Exception:
        db.rollback()
        raise
    return _bill_view(bill)
