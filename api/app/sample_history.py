"""Sixty days of demo history for the Sample Store, so every report and graph has data.

Runs inside load_sample_store's transaction, after today's stock is written. Each
product's opening batch and opening movement are enlarged by what history sold or
lost, and godown receipts are carved out of the opening godown stock, so stock on
hand still equals the balances the loader already wrote.
"""
import random
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

IST = ZoneInfo("Asia/Kolkata")
DAYS = 60
CATEGORIES = {
    "Plumbing": ("PVC", "CPVC", "GI Clamp", "Rubber Hose"),
    "Truck spares": ("Fan Belt", "Air Filter", "Brake", "Wheel", "Clutch", "Oil Seal", "Radiator", "Fuel Filter",
                     "Wiper", "U Bolt", "Spring Bush", "Air Hose", "Water Pump", "Timing Belt"),
    "Fasteners": ("Bolt", "Nut", "Washer"),
    "Electrical": ("Tape", "LED", "Fuse"),
    "Lubricants": ("Oil", "Grease"),
}


def _at(day_offset: int, hour: int, minute: int = 0) -> datetime:
    day = datetime.now(IST).date() - timedelta(days=day_offset)
    return datetime.combine(day, time(hour, minute), IST)


def _run(db: Session, sql: str, **params):
    return db.execute(text(sql), params)


def add_history(db: Session, shop, products: list[dict], customers: dict, suppliers: dict, locations: dict) -> dict:
    """products: [{id, name, price, supplier}] in catalogue order."""
    rng = random.Random(7)  # Fixed seed: every demo shop gets the same story.
    showcase, godown = locations["showcase"], locations["godown"]
    opening_at = _at(DAYS + 1, 9)

    for name, words in CATEGORIES.items():
        category = _run(db, "INSERT INTO categories(shop_id,name) VALUES(:shop,:name) RETURNING id",
                        shop=shop, name=name).scalar_one()
        for product in products:
            if any(word.lower() in product["name"].lower() for word in words):
                _run(db, "UPDATE products SET category_id=:c WHERE shop_id=:shop AND id=:id AND category_id IS NULL",
                     c=category, shop=shop, id=product["id"])

    batches = {}
    for product in products:
        for location in (showcase, godown):
            row = db.execute(text("""SELECT id,remaining_quantity FROM stock_batches
                WHERE shop_id=:shop AND product_id=:p AND location_id=:l"""),
                {"shop": shop, "p": product["id"], "l": location}).mappings().first()
            if not row:  # Out of stock today: history still needs a batch to have sold from.
                row = {"id": _run(db, """INSERT INTO stock_batches(shop_id,product_id,supplier_id,received_quantity,
                    remaining_quantity,unit,unit_cost_snapshot,location_id) VALUES(:shop,:p,:s,1,0,'pcs',:cost,:l)
                    RETURNING id""", shop=shop, p=product["id"], s=product["supplier"],
                    cost=product["price"] * Decimal("0.55"), l=location).scalar_one(), "remaining_quantity": 0,
                    "new": True}
            batches[(product["id"], location)] = row
    used = {key: Decimal(0) for key in batches}  # extra opening stock each batch needs

    # Weighted demand: the first products sell often, the last four never sell (low performers).
    sellable = products[:-4]
    weights = [max(1, 12 - i // 2) for i in range(len(sellable))]
    customer_ids = list(customers.values())
    bill_no = 0
    sales_count = 0
    for offset in range(DAYS, -1, -1):
        bill_count = rng.randint(1, 3) if _at(offset, 9).weekday() == 6 else rng.randint(3, 6)
        for _ in range(bill_count):
            bill_no += 1
            when = _at(offset, rng.randint(9, 19), rng.choice((0, 15, 30, 45)))
            customer = rng.choice(customer_ids) if rng.random() < 0.4 else None
            bill_type = "credit" if customer and rng.random() < 0.6 else "cash"
            picks = {p["id"]: p for p in rng.choices(sellable, weights=weights, k=rng.randint(1, 3))}
            lines = [(p, Decimal(rng.randint(1, 3))) for p in picks.values()]
            total = sum((p["price"] * q for p, q in lines), Decimal(0))
            bill_id = _run(db, """INSERT INTO sales_bills(shop_id,customer_id,bill_number,bill_date,subtotal,grand_total,
                payment_status,bill_status,bill_type,created_at) VALUES(:shop,:c,:n,:at,:t,:t,:paid,'posted',:type,:at)
                RETURNING id""", shop=shop, c=customer, n=f"S-{bill_no:05d}", at=when, t=total,
                paid="paid" if bill_type == "cash" else "unpaid", type=bill_type).scalar_one()
            for product, qty in lines:
                batch = batches[(product["id"], showcase)]
                used[(product["id"], showcase)] += qty
                line_id = _run(db, """INSERT INTO sales_bill_lines(shop_id,sales_bill_id,product_id,product_name_snapshot,
                    quantity,unit,selling_price_snapshot,line_total) VALUES(:shop,:b,:p,:name,:q,'pcs',:price,:total)
                    RETURNING id""", shop=shop, b=bill_id, p=product["id"], name=product["name"], q=qty,
                    price=product["price"], total=product["price"] * qty).scalar_one()
                _run(db, """INSERT INTO stock_batch_allocations(shop_id,batch_id,sales_bill_line_id,quantity,
                    unit_cost_snapshot,allocated_at) VALUES(:shop,:batch,:line,:q,:cost,:at)""",
                    shop=shop, batch=batch["id"], line=line_id, q=qty, cost=product["price"] * Decimal("0.55"), at=when)
                _run(db, """INSERT INTO stock_movements(shop_id,product_id,batch_id,from_location_id,movement_type,
                    quantity,unit,source_type,source_id,created_at) VALUES(:shop,:p,:batch,:l,'sale',:q,'pcs',
                    'sales_bill',:b,:at)""", shop=shop, p=product["id"], batch=batch["id"], l=showcase, q=qty,
                    b=bill_id, at=when)
            sales_count += 1
            if customer and bill_type == "cash":
                _pay(db, shop, customer, bill_id, total, when, "cash")
            elif customer and offset > 7 and rng.random() < 0.7:
                # Older credit bills: most settled in full, some only part paid.
                share = Decimal(1) if rng.random() < 0.7 else Decimal("0.5")
                _pay(db, shop, customer, bill_id, (total * share).quantize(Decimal("0.01")),
                     when + timedelta(days=rng.randint(2, 7)), rng.choice(("cash", "upi")),
                     status="paid" if share == 1 else "partial")

    # Shortages noticed at the counter (showcase emptied for the item).
    for offset, product in ((40, products[0]), (22, products[3]), (9, products[6]), (3, products[1])):
        _run(db, """INSERT INTO stock_movements(shop_id,product_id,from_location_id,movement_type,quantity,unit,
            source_type,reason,created_at) VALUES(:shop,:p,:l,'adjustment',2,'pcs','voice_shortage',
            'showcase ran out',:at)""", shop=shop, p=product["id"], l=showcase, at=_at(offset, 11))
        used[(product["id"], showcase)] += 2

    # Supplier deliveries into the godown, carved out of the opening godown stock.
    purchases = 0
    for i, product in enumerate(products):
        key = (product["id"], godown)
        on_hand = Decimal(batches[key]["remaining_quantity"])
        if batches[key].get("new") or on_hand < 6:
            continue
        received = (on_hand / 2).quantize(Decimal(1))
        offset = 50 - (i * 7) % 45
        cost = product["price"] * Decimal("0.55")
        purchases += 1
        bill = _run(db, """INSERT INTO purchase_bills(shop_id,supplier_id,bill_number,bill_date,subtotal,grand_total,
            status,created_at) VALUES(:shop,:s,:n,:d,:t,:t,'posted',:at) RETURNING id""", shop=shop,
            s=product["supplier"], n=f"PB-{purchases:04d}", d=_at(offset, 10).date(), t=cost * received,
            at=_at(offset, 10)).scalar_one()
        line = _run(db, """INSERT INTO purchase_bill_lines(shop_id,purchase_bill_id,product_id,description_snapshot,
            quantity,unit,unit_cost,line_total,received_quantity) VALUES(:shop,:b,:p,:name,:q,'pcs',:cost,:total,:q)
            RETURNING id""", shop=shop, b=bill, p=product["id"], name=product["name"], q=received, cost=cost,
            total=cost * received).scalar_one()
        new_batch = _run(db, """INSERT INTO stock_batches(shop_id,product_id,supplier_id,purchase_bill_line_id,
            received_at,received_quantity,remaining_quantity,unit,unit_cost_snapshot,location_id)
            VALUES(:shop,:p,:s,:line,:at,:q,:q,'pcs',:cost,:l) RETURNING id""", shop=shop, p=product["id"],
            s=product["supplier"], line=line, at=_at(offset, 10), q=received, cost=cost, l=godown).scalar_one()
        _run(db, """INSERT INTO stock_movements(shop_id,product_id,batch_id,to_location_id,movement_type,quantity,unit,
            source_type,source_id,created_at) VALUES(:shop,:p,:batch,:l,'receipt',:q,'pcs','purchase_bill',:b,:at)""",
            shop=shop, p=product["id"], batch=new_batch, l=godown, q=received, b=bill, at=_at(offset, 10))
        used[key] -= received  # the opening batch now holds less; the delivery holds the rest

    # Resize each opening batch and its opening movement; date them before the history starts.
    for (product_id, location), extra in used.items():
        batch = batches[(product_id, location)]
        if batch.get("new"):
            if extra <= 0:
                _run(db, "DELETE FROM stock_batches WHERE shop_id=:shop AND id=:id", shop=shop, id=batch["id"])
                continue
            _run(db, """UPDATE stock_batches SET received_quantity=:q,received_at=:at WHERE shop_id=:shop AND id=:id""",
                 q=extra, at=opening_at, shop=shop, id=batch["id"])
            _run(db, """INSERT INTO stock_movements(shop_id,product_id,batch_id,to_location_id,movement_type,quantity,
                unit,source_type,reason,created_at) VALUES(:shop,:p,:batch,:l,'opening',:q,'pcs','sample_store',
                'demo opening stock',:at)""", shop=shop, p=product_id, batch=batch["id"], l=location, q=extra,
                at=opening_at)
            continue
        _run(db, """UPDATE stock_batches SET received_quantity=received_quantity+:q,
            remaining_quantity=remaining_quantity+LEAST(:q,0),received_at=:at WHERE shop_id=:shop AND id=:id""",
            q=extra, at=opening_at, shop=shop, id=batch["id"])
        _run(db, """UPDATE stock_movements SET quantity=quantity+:q,batch_id=:batch,created_at=:at
            WHERE shop_id=:shop AND product_id=:p AND to_location_id=:l AND movement_type='opening'""",
            q=extra, batch=batch["id"], at=opening_at, shop=shop, p=product_id, l=location)

    # Price changes leading up to today's price.
    for product in products[:8:2]:
        old = (product["price"] * Decimal("0.9")).quantize(Decimal(1))
        older = (product["price"] * Decimal("0.82")).quantize(Decimal(1))
        for previous, new, offset in ((None, older, DAYS + 1), (older, old, 35), (old, product["price"], 12)):
            _run(db, """INSERT INTO product_price_history(shop_id,product_id,old_price,new_price,effective_at,source)
                VALUES(:shop,:p,:old,:new,:at,'sample_store')""", shop=shop, p=product["id"], old=previous,
                new=new, at=_at(offset, 9))

    # Turned-away requests in every state, spread over the period.
    names = list(customers)
    requests = [("open", 2, 0), ("waiting", 5, 4), ("waiting", 13, 10), ("available", 9, 2), ("available", 16, 7),
                ("fulfilled", 20, 5), ("fulfilled", 27, 8), ("fulfilled", 34, 11), ("fulfilled", 45, 3),
                ("cancelled", 30, 9), ("waiting", 6, None), ("fulfilled", 52, None)]
    for i, (status, offset, index) in enumerate(requests):
        product = products[index] if index is not None else None
        _run(db, """INSERT INTO customer_requests(shop_id,customer_id,requested_product_text,resolved_product_id,
            quantity,unit,status,requested_at,fulfilled_at) VALUES(:shop,:c,:t,:p,:q,'pcs',:status,:at,:done)""",
            shop=shop, c=customers[names[i % len(names)]], t=product["name"] if product else "Ball valve 2 inch",
            p=product["id"] if product else None, q=Decimal(1 + i % 3), status=status, at=_at(offset, 12),
            done=_at(max(offset - 2, 0), 16) if status in ("available", "fulfilled", "cancelled") else None)

    return {"sales": sales_count, "purchases": purchases}


def _pay(db: Session, shop, customer, bill_id, amount: Decimal, when: datetime, method: str, status: str = "paid"):
    payment = _run(db, """INSERT INTO payments(shop_id,counterparty_type,customer_id,direction,amount,method,paid_at)
        VALUES(:shop,'customer',:c,'in',:a,:m,:at) RETURNING id""", shop=shop, c=customer, a=amount, m=method,
        at=when).scalar_one()
    _run(db, """INSERT INTO payment_allocations(shop_id,payment_id,sales_bill_id,allocated_amount,allocated_at)
        VALUES(:shop,:p,:b,:a,:at)""", shop=shop, p=payment, b=bill_id, a=amount, at=when)
    _run(db, "UPDATE sales_bills SET payment_status=:s WHERE shop_id=:shop AND id=:id", s=status, shop=shop, id=bill_id)
