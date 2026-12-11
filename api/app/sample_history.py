"""A year of demo history for the Sample Store, so every screen, report and graph has data.

Runs inside load_sample_store's transaction, after today's stock is written. Each
product's opening batch and opening movement are enlarged by what history sold, lost
or moved, and godown receipts are carved out of the opening godown stock, so stock on
hand still equals the balances the loader already wrote.
"""
import random
import uuid
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

IST = ZoneInfo("Asia/Kolkata")
DAYS = 365
CENT = Decimal("0.01")
CATEGORIES = {
    "Plumbing": ("PVC", "CPVC", "GI Clamp", "Rubber Hose"),
    "Truck spares": ("Fan Belt", "Air Filter", "Brake", "Wheel", "Clutch", "Oil Seal", "Radiator", "Fuel Filter",
                     "Wiper", "U Bolt", "Spring Bush", "Air Hose", "Water Pump", "Timing Belt"),
    "Fasteners": ("Bolt", "Nut", "Washer"),
    "Electrical": ("Tape", "LED", "Fuse"),
    "Lubricants": ("Oil", "Grease"),
}
TAMIL_ALIASES = {"PVC Pipe": "குழாய்", "Fan Belt A42": "பெல்ட்", "Hex Bolt M10": "போல்ட்", "Grease Tube": "கிரீஸ்",
                 "Electrical Tape": "டேப்"}


def _at(day_offset: int, hour: int, minute: int = 0) -> datetime:
    day = datetime.now(IST).date() - timedelta(days=day_offset)
    return datetime.combine(day, time(hour, minute), IST)


def _run(db: Session, sql: str, rows=None, **params):
    """One statement, or the same statement for many rows (rows=[...]) in a single round trip."""
    return db.execute(text(sql), rows if rows is not None else params)


def _tax(amount: Decimal, rate: Decimal) -> Decimal:
    return (amount * rate / 100).quantize(CENT, rounding=ROUND_HALF_UP)


def add_history(db: Session, shop, products: list[dict], customers: dict, suppliers: dict, locations: dict) -> dict:
    """products: [{id, name, price, supplier}] in catalogue order."""
    rng = random.Random(7)  # Fixed seed: every demo shop gets the same story.
    showcase, godown = locations["showcase"], locations["godown"]
    opening_at = _at(DAYS + 1, 9)
    lot_prefix = {sid: "".join(w[0] for w in name.split()[:2]).upper() for name, sid in suppliers.items()}

    # Categories, GST rates and Tamil aliases.
    for name, words in CATEGORIES.items():
        category = _run(db, "INSERT INTO categories(shop_id,name) VALUES(:shop,:name) RETURNING id",
                        shop=shop, name=name).scalar_one()
        for product in products:
            if any(word.lower() in product["name"].lower() for word in words):
                _run(db, "UPDATE products SET category_id=:c WHERE shop_id=:shop AND id=:id AND category_id IS NULL",
                     c=category, shop=shop, id=product["id"])
    for product in products:
        lube = any(w in product["name"] for w in ("Oil", "Grease"))
        product["tax_rate"] = Decimal(28 if lube else 12 if "Pipe" in product["name"] or "Elbow" in product["name"] else 18)
        product["cost"] = (product["price"] * Decimal("0.55")).quantize(CENT)
        product["lube"] = lube
        _run(db, "UPDATE products SET tax_rate=:r,product_code=:code WHERE shop_id=:shop AND id=:id", r=product["tax_rate"],
             code=f"MS-{products.index(product) + 101}", shop=shop, id=product["id"])
    _run(db, """INSERT INTO product_aliases(shop_id,product_id,alias,normalized_alias,language,source)
        VALUES(:shop,:p,:alias,:alias,'ta','sample_store')""",
        [{"shop": shop, "p": p["id"], "alias": TAMIL_ALIASES[p["name"]]} for p in products if p["name"] in TAMIL_ALIASES])

    # Opening batches (one per product and location) get lot numbers; lubricants get expiry dates.
    batches = {}
    for i, product in enumerate(products):
        for location in (showcase, godown):
            row = db.execute(text("""SELECT id,remaining_quantity FROM stock_batches
                WHERE shop_id=:shop AND product_id=:p AND location_id=:l"""),
                {"shop": shop, "p": product["id"], "l": location}).mappings().first()
            lot = f"{lot_prefix[product['supplier']]}-OPEN-{i + 1:02d}"
            expiry = (_at(0, 9).date() + timedelta(days=20 if i % 2 else 400)) if product["lube"] else None
            if row:
                _run(db, """UPDATE stock_batches SET supplier_lot_number=:lot,expiry_date=:exp,unit_cost_snapshot=:cost
                    WHERE shop_id=:shop AND id=:id""", lot=lot, exp=expiry, cost=product["cost"], shop=shop, id=row["id"])
                batches[(product["id"], location)] = {"id": row["id"], "remaining_quantity": row["remaining_quantity"]}
            else:  # Out of stock today: history still needs a batch to have sold from.
                batches[(product["id"], location)] = {"id": _run(db, """INSERT INTO stock_batches(shop_id,product_id,
                    supplier_id,supplier_lot_number,received_quantity,remaining_quantity,unit,unit_cost_snapshot,location_id)
                    VALUES(:shop,:p,:s,:lot,1,0,'pcs',:cost,:l) RETURNING id""", shop=shop, p=product["id"],
                    s=product["supplier"], lot=lot, cost=product["cost"], l=location).scalar_one(),
                    "remaining_quantity": 0, "new": True}
    used = {key: Decimal(0) for key in batches}  # extra opening stock each batch needs (sold, lost or moved out)
    carved = {key: Decimal(0) for key in batches}  # stock that now sits in a later delivery batch instead

    # Sales: weighted demand (the last four products never sell), growing over the year.
    sellable = products[:-4]
    weights = [max(1, 12 - i // 2) for i in range(len(sellable))]
    customer_ids = list(customers.values())
    bills, lines, allocations, moves, payments, payment_allocations = [], [], [], [], [], []
    for offset in range(DAYS, -1, -1):
        busy = 1 + (DAYS - offset) / DAYS  # later months are busier
        weekday = _at(offset, 9).weekday()
        count = rng.randint(0, 2) if weekday == 6 else rng.randint(2, round(3 * busy) + 1)
        for _ in range(count):
            bill_id = uuid.uuid4()
            when = _at(offset, rng.randint(9, 19), rng.choice((0, 15, 30, 45)))
            customer = rng.choice(customer_ids) if rng.random() < 0.4 else None
            bill_type = "credit" if customer and rng.random() < 0.6 else "cash"
            picks = {p["id"]: p for p in rng.choices(sellable, weights=weights, k=rng.randint(1, 3))}
            subtotal = tax_total = Decimal(0)
            for product in picks.values():
                qty = Decimal(rng.randint(1, 3))
                gross = product["price"] * qty
                tax = _tax(gross, product["tax_rate"])
                subtotal, tax_total = subtotal + gross, tax_total + tax
                line_id = uuid.uuid4()
                batch = batches[(product["id"], showcase)]
                used[(product["id"], showcase)] += qty
                lines.append({"id": line_id, "shop": shop, "b": bill_id, "p": product["id"], "name": product["name"],
                              "code": None, "q": qty, "price": product["price"], "tax": tax, "total": gross + tax})
                allocations.append({"shop": shop, "batch": batch["id"], "line": line_id, "q": qty,
                                    "cost": product["cost"], "at": when})
                moves.append({"shop": shop, "p": product["id"], "batch": batch["id"], "from": showcase, "to": None,
                              "type": "sale", "q": qty, "src": "sales_bill", "sid": bill_id, "reason": None, "at": when})
            total = subtotal + tax_total
            status = "paid" if bill_type == "cash" else "unpaid"
            if customer and bill_type == "cash":
                payments.append(_payment(shop, "customer", customer, total, when, "cash", bill_id, "sales_bill_id",
                                         payment_allocations))
            elif customer and offset > 7 and rng.random() < 0.7:
                # Older credit bills: most settled in full, some only part paid.
                share = Decimal(1) if rng.random() < 0.7 else Decimal("0.5")
                payments.append(_payment(shop, "customer", customer, (total * share).quantize(CENT),
                                         when + timedelta(days=rng.randint(2, 7)), rng.choice(("cash", "upi")),
                                         bill_id, "sales_bill_id", payment_allocations))
                status = "paid" if share == 1 else "partial"
            bills.append({"id": bill_id, "shop": shop, "c": customer, "n": f"S-{len(bills) + 1:05d}", "at": when,
                          "sub": subtotal, "tax": tax_total, "t": total, "paid": status, "type": bill_type})

    # Shortages noticed at the counter, and godown -> showcase transfers for busy items.
    for offset, product in ((200, products[2]), (120, products[0]), (40, products[0]), (22, products[3]),
                            (9, products[6]), (3, products[1])):
        moves.append({"shop": shop, "p": product["id"], "batch": None, "from": showcase, "to": None, "type": "adjustment",
                      "q": Decimal(2), "src": "voice_shortage", "sid": None, "reason": "showcase ran out",
                      "at": _at(offset, 11)})
        used[(product["id"], showcase)] += 2
    transfers = 0
    for i, product in enumerate(sellable[:12]):
        sold = used[(product["id"], showcase)]
        for offset in (300 - i * 9, 150 - i * 5, 30 + i):
            qty = Decimal(rng.randint(2, 5))
            if qty >= sold:  # keep the showcase opening batch above zero; sales allocations point at it
                continue
            sold -= qty
            transfers += 1
            moves.append({"shop": shop, "p": product["id"], "batch": None, "from": godown, "to": showcase,
                          "type": "transfer", "q": qty, "src": "sample_store", "sid": None,
                          "reason": "moved to showcase", "at": _at(offset, 9, 30)})
            used[(product["id"], showcase)] -= qty  # came from the godown, not the showcase opening
            used[(product["id"], godown)] += qty

    # Supplier deliveries into the godown, carved out of the opening godown stock; most are paid.
    purchases, purchase_rows, purchase_lines, receipt_batches = 0, [], [], []
    for i, product in enumerate(products):
        key = (product["id"], godown)
        on_hand = Decimal(batches[key]["remaining_quantity"])
        if batches[key].get("new") or on_hand < 4:
            continue
        received = (on_hand / 2).quantize(Decimal(1))
        offset = 330 - (i * 23) % 320
        purchases += 1
        bill_id, line_id, batch_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        gross = product["cost"] * received
        tax = _tax(gross, product["tax_rate"])
        when = _at(offset, 10)
        purchase_rows.append({"id": bill_id, "shop": shop, "s": product["supplier"], "n": f"PB-{purchases:04d}",
                              "d": when.date(), "due": when.date() + timedelta(days=15), "sub": gross, "tax": tax,
                              "t": gross + tax, "at": when})
        purchase_lines.append({"id": line_id, "shop": shop, "b": bill_id, "p": product["id"], "name": product["name"],
                               "q": received, "cost": product["cost"], "tax": tax, "total": gross + tax})
        receipt_batches.append({"id": batch_id, "shop": shop, "p": product["id"], "s": product["supplier"],
                                "line": line_id, "lot": f"{lot_prefix[product['supplier']]}-{2400 + purchases}",
                                "at": when, "q": received, "cost": product["cost"], "l": godown,
                                "exp": (when.date() + timedelta(days=540)) if product["lube"] else None})
        moves.append({"shop": shop, "p": product["id"], "batch": batch_id, "from": None, "to": godown, "type": "receipt",
                      "q": received, "src": "purchase_bill", "sid": bill_id, "reason": None, "at": when})
        carved[key] += received  # the opening batch now holds less; the delivery holds the rest
        if offset > 20:  # recent deliveries are still owed to the supplier
            share = Decimal(1) if purchases % 3 else Decimal("0.5")
            payments.append(_payment(shop, "supplier", product["supplier"], ((gross + tax) * share).quantize(CENT),
                                     when + timedelta(days=10), rng.choice(("bank transfer", "upi")), bill_id,
                                     "purchase_bill_id", payment_allocations))

    _run(db, """INSERT INTO sales_bills(id,shop_id,customer_id,bill_number,bill_date,subtotal,tax_total,grand_total,
        payment_status,bill_status,bill_type,created_at) VALUES(:id,:shop,:c,:n,:at,:sub,:tax,:t,:paid,'posted',:type,:at)""",
        bills)
    _run(db, """INSERT INTO sales_bill_lines(id,shop_id,sales_bill_id,product_id,product_name_snapshot,product_code_snapshot,
        quantity,unit,selling_price_snapshot,tax,line_total) VALUES(:id,:shop,:b,:p,:name,:code,:q,'pcs',:price,:tax,:total)""",
        lines)
    _run(db, """INSERT INTO stock_batch_allocations(shop_id,batch_id,sales_bill_line_id,quantity,unit_cost_snapshot,
        allocated_at) VALUES(:shop,:batch,:line,:q,:cost,:at)""", allocations)
    _run(db, """INSERT INTO purchase_bills(id,shop_id,supplier_id,bill_number,bill_date,due_date,subtotal,tax_total,
        grand_total,status,created_at) VALUES(:id,:shop,:s,:n,:d,:due,:sub,:tax,:t,'posted',:at)""", purchase_rows)
    _run(db, """INSERT INTO purchase_bill_lines(id,shop_id,purchase_bill_id,product_id,product_name_snapshot,description_snapshot,quantity,unit,
        unit_cost,tax,line_total,received_quantity) VALUES(:id,:shop,:b,:p,:name,:name,:q,'pcs',:cost,:tax,:total,:q)""",
        purchase_lines)
    _run(db, """INSERT INTO stock_batches(id,shop_id,product_id,supplier_id,purchase_bill_line_id,supplier_lot_number,
        received_at,expiry_date,received_quantity,remaining_quantity,unit,unit_cost_snapshot,location_id)
        VALUES(:id,:shop,:p,:s,:line,:lot,:at,:exp,:q,:q,'pcs',:cost,:l)""", receipt_batches)
    _run(db, """INSERT INTO stock_movements(shop_id,product_id,batch_id,from_location_id,to_location_id,movement_type,
        quantity,unit,source_type,source_id,reason,created_at)
        VALUES(:shop,:p,:batch,:from,:to,:type,:q,'pcs',:src,:sid,:reason,:at)""", moves)
    _run(db, """INSERT INTO payments(id,shop_id,counterparty_type,customer_id,supplier_id,direction,amount,method,paid_at,
        reference) VALUES(:id,:shop,:type,:customer,:supplier,:direction,:a,:m,:at,:ref)""", payments)
    _run(db, """INSERT INTO payment_allocations(shop_id,payment_id,sales_bill_id,purchase_bill_id,allocated_amount,
        allocated_at) VALUES(:shop,:payment,:sales_bill_id,:purchase_bill_id,:a,:at)""", payment_allocations)

    # Resize each opening batch and its opening movement; date them before the history starts.
    for (product_id, location), extra in used.items():
        batch = batches[(product_id, location)]
        carve = carved[(product_id, location)]
        if batch.get("new"):
            if extra <= 0:
                _run(db, "DELETE FROM stock_batches WHERE shop_id=:shop AND id=:id", shop=shop, id=batch["id"])
                continue
            _run(db, "UPDATE stock_batches SET received_quantity=:q,received_at=:at WHERE shop_id=:shop AND id=:id",
                 q=extra, at=opening_at, shop=shop, id=batch["id"])
            _run(db, """INSERT INTO stock_movements(shop_id,product_id,batch_id,to_location_id,movement_type,quantity,
                unit,source_type,reason,created_at) VALUES(:shop,:p,:batch,:l,'opening',:q,'pcs','sample_store',
                'demo opening stock',:at)""", shop=shop, p=product_id, batch=batch["id"], l=location, q=extra,
                at=opening_at)
            continue
        _run(db, """UPDATE stock_batches SET received_quantity=received_quantity+:q-:carve,
            remaining_quantity=remaining_quantity-:carve,received_at=:at WHERE shop_id=:shop AND id=:id""",
            q=extra, carve=carve, at=opening_at, shop=shop, id=batch["id"])
        _run(db, """UPDATE stock_movements SET quantity=quantity+:q-:carve,batch_id=:batch,created_at=:at
            WHERE shop_id=:shop AND product_id=:p AND to_location_id=:l AND movement_type='opening'""",
            q=extra, carve=carve, batch=batch["id"], at=opening_at, shop=shop, p=product_id, l=location)

    # Price changes leading up to today's price.
    price_rows = []
    for product in products[:12:2]:
        old = (product["price"] * Decimal("0.9")).quantize(Decimal(1))
        older = (product["price"] * Decimal("0.82")).quantize(Decimal(1))
        for previous, new, offset in ((None, older, DAYS + 1), (older, old, 180), (old, product["price"], 40)):
            price_rows.append({"shop": shop, "p": product["id"], "old": previous, "new": new, "at": _at(offset, 9)})
    _run(db, """INSERT INTO product_price_history(shop_id,product_id,old_price,new_price,effective_at,source)
        VALUES(:shop,:p,:old,:new,:at,'sample_store')""", price_rows)

    # Turned-away requests in every state, spread over the year.
    names = list(customers)
    request_plan = [("open", 2, 0), ("waiting", 5, 4), ("waiting", 13, 10), ("available", 9, 2), ("available", 16, 7),
                    ("fulfilled", 20, 5), ("fulfilled", 27, 8), ("fulfilled", 34, 11), ("fulfilled", 45, 3),
                    ("cancelled", 30, 9), ("waiting", 6, None), ("fulfilled", 52, None), ("fulfilled", 90, 12),
                    ("fulfilled", 140, 6), ("cancelled", 200, 14), ("fulfilled", 260, 1), ("fulfilled", 320, 0)]
    _run(db, """INSERT INTO customer_requests(shop_id,customer_id,requested_product_text,resolved_product_id,quantity,
        unit,status,requested_at,fulfilled_at) VALUES(:shop,:c,:t,:p,:q,'pcs',:status,:at,:done)""",
        [{"shop": shop, "c": customers[names[i % len(names)]],
          "t": products[index]["name"] if index is not None else "Ball valve 2 inch",
          "p": products[index]["id"] if index is not None else None, "q": Decimal(1 + i % 3), "status": status,
          "at": _at(offset, 12),
          "done": _at(max(offset - 2, 0), 16) if status in ("available", "fulfilled", "cancelled") else None}
         for i, (status, offset, index) in enumerate(request_plan)])

    # Credit policies, reminders, and one draft bill and draft purchase to finish later.
    _run(db, """INSERT INTO customer_credit_policies(shop_id,customer_id,policy_type,limit_amount,effective_from,status)
        VALUES(:shop,:c,:type,:limit,:at,'active')""",
        [{"shop": shop, "c": customers[name], "type": kind, "limit": Decimal(limit), "at": _at(100, 9)}
         for name, kind, limit in (("Murugan", "monthly", 15000), ("Senthil", "weekly", 5000), ("Ravi", "monthly", 8000))])
    _run(db, """INSERT INTO reminders(shop_id,linked_entity_type,linked_entity_id,reason,due_at,status,snoozed_until,
        completed_at,created_at) VALUES(:shop,:type,:entity,:reason,:due,:status,:snooze,:done,:created)""",
        [{"shop": shop, "type": kind, "entity": entity, "reason": reason, "due": _at(-due, 10), "status": status,
          "snooze": _at(-due - 1, 10) if status == "snoozed" else None,
          "done": _at(-due, 12) if status == "completed" else None, "created": _at(abs(due) + 3, 9)}
         for kind, entity, reason, due, status in (
            ("customer", customers["Murugan"], "Collect pending credit from Murugan", 0, "pending"),
            ("supplier", suppliers["Sri Murugan Spares"], "Pay Sri Murugan Spares for last delivery", 2, "pending"),
            (None, None, "Count godown stock of fan belts", 5, "pending"),
            (None, None, "Check grease tube expiry", 1, "snoozed"),
            ("customer", customers["Senthil"], "Call Senthil about clutch plate", -4, "completed"),
            (None, None, "Old: ask Lakshmi Hardware for new price list", -20, "cancelled"))])
    draft_bill = uuid.uuid4()
    product = products[5]
    _run(db, """INSERT INTO sales_bills(id,shop_id,customer_id,bill_number,subtotal,tax_total,grand_total,bill_status,
        bill_type) VALUES(:id,:shop,:c,:n,:sub,:tax,:t,'draft','credit')""", id=draft_bill, shop=shop,
        c=customers["Karthik"], n=f"S-{len(bills) + 1:05d}", sub=product["price"], tax=_tax(product["price"], product["tax_rate"]),
        t=product["price"] + _tax(product["price"], product["tax_rate"]))
    _run(db, """INSERT INTO sales_bill_lines(shop_id,sales_bill_id,product_id,product_name_snapshot,quantity,unit,
        selling_price_snapshot,tax,line_total) VALUES(:shop,:b,:p,:name,1,'pcs',:price,:tax,:total)""", shop=shop,
        b=draft_bill, p=product["id"], name=product["name"], price=product["price"],
        tax=_tax(product["price"], product["tax_rate"]), total=product["price"] + _tax(product["price"], product["tax_rate"]))
    draft_purchase = uuid.uuid4()
    product = products[8]
    _run(db, """INSERT INTO purchase_bills(id,shop_id,supplier_id,bill_number,bill_date,subtotal,grand_total,status)
        VALUES(:id,:shop,:s,'PB-DRAFT-1',:d,:t,:t,'draft')""", id=draft_purchase, shop=shop, s=product["supplier"],
        d=_at(0, 9).date(), t=product["cost"] * 10)
    _run(db, """INSERT INTO purchase_bill_lines(shop_id,purchase_bill_id,product_id,product_name_snapshot,description_snapshot,quantity,unit,
        unit_cost,line_total) VALUES(:shop,:b,:p,:name,:name,10,'pcs',:cost,:total)""", shop=shop, b=draft_purchase,
        p=product["id"], name=product["name"], cost=product["cost"], total=product["cost"] * 10)

    # A readable activity log for the Audit screen.
    audit = [{"shop": shop, "type": "bill.completed", "entity_type": "sales_bill", "entity": b["id"],
              "desc": f"{b['type'].title()} bill {b['n']} completed", "at": b["at"]} for b in bills[-40:]]
    audit += [{"shop": shop, "type": "purchase_bill.posted", "entity_type": "purchase_bill", "entity": p["id"],
               "desc": f"Purchase {p['n']} received into godown", "at": p["at"]} for p in purchase_rows]
    _run(db, """INSERT INTO audit_events(shop_id,event_type,entity_type,entity_id,description,created_at)
        VALUES(:shop,:type,:entity_type,:entity,:desc,:at)""", audit)

    return {"sales": len(bills), "purchases": purchases, "payments": len(payments), "transfers": transfers}


def _payment(shop, kind: str, party, amount: Decimal, when: datetime, method: str, bill_id, bill_field: str,
             allocations: list) -> dict:
    payment_id = uuid.uuid4()
    allocations.append({"shop": shop, "payment": payment_id, "sales_bill_id": None, "purchase_bill_id": None,
                        bill_field: bill_id, "a": amount, "at": when})
    return {"id": payment_id, "shop": shop, "type": kind, "customer": party if kind == "customer" else None,
            "supplier": party if kind == "supplier" else None, "direction": "in" if kind == "customer" else "out",
            "a": amount, "m": method, "at": when, "ref": None}
