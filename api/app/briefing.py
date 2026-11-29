"""Read side: stock balances, request views, morning briefing, supplier orders."""
from datetime import timedelta, timezone
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import replies
from .db import now
from .models import Bill, Customer, CustomerRequest, Inventory, Item, StockMovement, Supplier


def balances(db: Session, item_id: int) -> dict:
    rows = {r.location: r.qty for r in db.scalars(select(Inventory).where(Inventory.item_id == item_id))}
    showcase, godown = rows.get("showcase", 0), rows.get("godown", 0)
    return {"showcase": showcase, "godown": godown, "total": showcase + godown}


def suggested_qty(reorder_level: int, total: int) -> int:
    return max(0, 2 * reorder_level - total)


def request_view(r: CustomerRequest) -> dict:
    price = r.item.price_inr if r.item else None
    return {
        "id": r.id,
        "customer": r.customer.name if r.customer else None,
        "customer_phone": r.customer.phone if r.customer else None,
        "item_id": r.item_id,
        "item": r.item.name if r.item else r.item_text,
        "size": r.item.size if r.item else None,
        "count": r.count,
        "value_inr": r.count * price if price is not None else None,  # None = "unknown", never guessed
        "status": r.status,
        "created_at": r.created_at.isoformat(),
        "arrived_at": r.arrived_at.isoformat() if r.arrived_at else None,
        "called_at": r.called_at.isoformat() if r.called_at else None,
    }


def item_view(db: Session, item: Item) -> dict:
    b = balances(db, item.id)
    return {
        "id": item.id, "name": item.name, "size": item.size, "label": item.label, "unit": item.unit,
        "brand": item.brand, "price_inr": item.price_inr, "reorder_level": item.reorder_level,
        "supplier_id": item.supplier_id, "aliases": [alias.alias for alias in item.aliases],
        "supplier": item.supplier.name if item.supplier else None,
        **b, "low": b["total"] <= item.reorder_level,
    }


def _requests(db: Session, status: str) -> list[CustomerRequest]:
    return db.scalars(select(CustomerRequest).where(CustomerRequest.status == status)
                      .order_by(CustomerRequest.created_at.desc())).all()


def reorder_by_supplier(db: Session) -> list[dict]:
    groups: dict[int, dict] = {}
    for item in db.scalars(select(Item).order_by(Item.name, Item.id)).all():
        total = balances(db, item.id)["total"]
        if total > item.reorder_level or item.supplier is None:
            continue
        qty = suggested_qty(item.reorder_level, total)
        if qty == 0:
            continue
        g = groups.setdefault(item.supplier_id, {"supplier_id": item.supplier_id, "supplier": item.supplier.name,
                                                 "whatsapp": item.supplier.whatsapp, "lines": []})
        g["lines"].append({"item_id": item.id, "label": item.label, "unit": item.unit, "qty": qty})
    return list(groups.values())


def _callers(callbacks: list[dict]) -> list[str]:
    """Names to call, each once; requests without a name are counted ("2 customer")."""
    names = list(dict.fromkeys(c["customer"] for c in callbacks if c["customer"]))
    unnamed = sum(1 for c in callbacks if not c["customer"])
    return names + ([f"{unnamed} customer"] if unnamed else [])


def get_briefing(db: Session) -> dict:
    low = [v for v in (item_view(db, i) for i in db.scalars(select(Item)).all()) if v["low"]]
    waiting = [request_view(r) for r in _requests(db, "waiting")]
    callbacks = [{**request_view(r), **replies.callback(r.customer.name if r.customer else None,
                                                         r.item.label if r.item else r.item_text)}
                 for r in _requests(db, "arrived")]
    known = [r["value_inr"] for r in waiting if r["value_inr"] is not None]
    # India has no daylight-saving changes; a fixed offset avoids requiring OS tzdata in the slim API image.
    india_tz = timezone(timedelta(hours=5, minutes=30))
    local_today = now().replace(tzinfo=timezone.utc).astimezone(india_tz).date()
    daily_sales = {local_today - timedelta(days=offset): 0 for offset in range(6, -1, -1)}
    completed = db.scalars(select(Bill).where(Bill.status == "completed")).all()
    for bill in completed:
        if bill.completed_at:
            local_date = bill.completed_at.replace(tzinfo=timezone.utc).astimezone(india_tz).date()
            if local_date in daily_sales:
                daily_sales[local_date] += bill.total_inr
    today_sales = daily_sales[local_today]
    yesterday_sales = daily_sales.get(local_today - timedelta(days=1), 0)
    change = round((today_sales - yesterday_sales) * 100 / yesterday_sales) if yesterday_sales else None
    recent_bills = db.scalars(select(Bill).where(Bill.status == "completed")
                              .order_by(Bill.completed_at.desc(), Bill.id.desc()).limit(5)).all()
    recent_movements = db.scalars(select(StockMovement)
                                  .order_by(StockMovement.created_at.desc(), StockMovement.id.desc()).limit(5)).all()
    recent_activity = [
        {"type": "bill", "bill_id": bill.id,
         "description": "Billed " + ", ".join(f"{line.qty} × {line.item_name}" for line in bill.lines),
         "total_inr": bill.total_inr, "created_at": bill.completed_at.isoformat()}
        for bill in recent_bills if bill.completed_at
    ]
    recent_activity.extend(
        {"type": movement.reason, "item_id": movement.item_id,
         "description": f"{movement.reason.title()} {movement.qty} × {db.get(Item, movement.item_id).label}",
         "qty": movement.qty, "from": movement.from_location, "to": movement.to_location,
         "created_at": movement.created_at.isoformat()}
        for movement in recent_movements
    )
    recent_activity.sort(key=lambda event: event["created_at"], reverse=True)
    return {
        **replies.briefing_summary(len(low), len(waiting), sum(known), _callers(callbacks)),
        "low_stock": low,
        "turned_away": waiting,
        "turned_away_value_inr": sum(known),
        "turned_away_unknown_count": len(waiting) - len(known),
        "callbacks": callbacks,
        "reorder": reorder_by_supplier(db),
        "sales_today_inr": today_sales,
        "sales_yesterday_inr": yesterday_sales,
        "sales_change_percent": change,
        "sales_last_7_days": [{"date": date.isoformat(), "sales_inr": amount} for date, amount in daily_sales.items()],
        "recent_bills": [{"id": bill.id, "total_inr": bill.total_inr, "customer": bill.customer.name if bill.customer else None,
                          "completed_at": bill.completed_at.isoformat() if bill.completed_at else None} for bill in recent_bills],
        "recent_activity": recent_activity[:10],
    }


def order_draft(db: Session, supplier_id: int) -> dict | None:
    """None if the supplier does not exist; empty text if nothing to order."""
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        return None
    group = next((g for g in reorder_by_supplier(db) if g["supplier_id"] == supplier_id), None)
    if group is None:
        return {"supplier": supplier.name, "text": "", "wa_link": None, "lines": []}
    lines = [f"{n}. {l['label']} - {l['qty']} {l['unit']}" for n, l in enumerate(group["lines"], 1)]
    text = "\n".join([f"Vanakkam {supplier.name}, order:", *lines, "- Munshi"])
    return {"supplier": supplier.name, "text": text, "lines": group["lines"],
            "wa_link": f"https://wa.me/{supplier.whatsapp}?text={quote(text)}"}


def customer_directory(db: Session) -> list[dict]:
    requests: dict[int, list[dict]] = {}
    rows = db.scalars(select(CustomerRequest).where(CustomerRequest.customer_id.is_not(None), CustomerRequest.status != "undone")
                      .order_by(CustomerRequest.created_at.desc())).all()
    for row in rows:
        requests.setdefault(row.customer_id, []).append(request_view(row))
    return [{"id": customer.id, "name": customer.name, "phone": customer.phone,
             "requests": requests.get(customer.id, [])}
            for customer in db.scalars(select(Customer).order_by(Customer.name)).all()]


def supplier_directory(db: Session) -> list[dict]:
    items = db.scalars(select(Item).order_by(Item.name, Item.id)).all()
    by_supplier: dict[int, list[dict]] = {}
    for item in items:
        if item.supplier_id:
            by_supplier.setdefault(item.supplier_id, []).append(item_view(db, item))
    return [{"id": supplier.id, "name": supplier.name, "whatsapp": supplier.whatsapp,
             "items": by_supplier.get(supplier.id, [])}
            for supplier in db.scalars(select(Supplier).order_by(Supplier.name)).all()]


def insights(db: Session, days: int = 7) -> dict:
    """Shop numbers for the last `days` days, all counted from records Munshi already keeps (no sales table)."""
    since = now() - timedelta(days=days)
    asked = [r for r in db.scalars(select(CustomerRequest).where(CustomerRequest.created_at >= since))
             if r.status != "undone"]
    views = [request_view(r) for r in asked]
    called = [v for v in views if v["status"] == "called"]
    top: dict[str, int] = {}
    for v in views:
        label = f"{v['item']} {v['size']}" if v["size"] else v["item"]
        top[label] = top.get(label, 0) + v["count"]
    moves = db.scalars(select(StockMovement).where(StockMovement.created_at >= since)).all()
    return {
        "days": days,
        "turned_away_count": len(views),
        "turned_away_value_inr": sum(v["value_inr"] or 0 for v in views),
        "turned_away_unknown_count": sum(v["value_inr"] is None for v in views),
        "called_back_count": len(called),
        "called_back_value_inr": sum(v["value_inr"] or 0 for v in called),
        "most_asked": [{"item": k, "count": c} for k, c in sorted(top.items(), key=lambda kv: -kv[1])[:3]],
        "shortages": len({m.item_id for m in moves if m.reason == "shortage"}),
        "deliveries": sum(m.reason == "receive" for m in moves),
    }
