"""PostgreSQL inventory operations against the shared target schema."""
import hashlib
import json
import uuid
from contextlib import nullcontext
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ...actions import Conflict, NotFound


def _shop_id(db: Session) -> UUID:
    value = db.info.get("shop_id")
    if value is None:
        raise RuntimeError("active shop context is missing")
    return UUID(str(value))


def list_inventory(db: Session, query: str = "") -> list[dict]:
    shop = _shop_id(db)
    rows = db.execute(text("""
        SELECT p.id AS product_id,p.name,p.variant,p.size_value,p.size_unit,p.product_code,
               p.base_unit,p.current_selling_price,sl.id AS showcase_location_id,gl.id AS godown_location_id,
               COALESCE(showcase.quantity,0) AS showcase,COALESCE(godown.quantity,0) AS godown,
               COALESCE(showcase.quantity,0)+COALESCE(godown.quantity,0) AS total,
               COALESCE(t.minimum_quantity,(SELECT default_reorder_level FROM shops WHERE id=p.shop_id)) AS reorder_level,
               (SELECT s.id FROM supplier_products sp JOIN suppliers s ON s.shop_id=sp.shop_id
                  AND s.id=sp.supplier_id WHERE sp.shop_id=p.shop_id AND sp.product_id=p.id
                  AND s.status='active' ORDER BY s.name LIMIT 1) AS supplier_id,
               (SELECT s.name FROM supplier_products sp JOIN suppliers s ON s.shop_id=sp.shop_id
                  AND s.id=sp.supplier_id WHERE sp.shop_id=p.shop_id AND sp.product_id=p.id
                  AND s.status='active' ORDER BY s.name LIMIT 1) AS supplier
        FROM products p
        LEFT JOIN stock_locations sl ON sl.shop_id=p.shop_id AND lower(sl.name)='showcase' AND sl.status='active'
        LEFT JOIN inventory_balances showcase ON showcase.shop_id=p.shop_id AND showcase.product_id=p.id
             AND showcase.location_id=sl.id
        LEFT JOIN stock_locations gl ON gl.shop_id=p.shop_id AND lower(gl.name)='godown' AND gl.status='active'
        LEFT JOIN inventory_balances godown ON godown.shop_id=p.shop_id AND godown.product_id=p.id
             AND godown.location_id=gl.id
        LEFT JOIN inventory_reorder_thresholds t ON t.shop_id=p.shop_id AND t.product_id=p.id
        WHERE p.shop_id=:shop AND p.status='active' AND (:query='' OR p.name ILIKE :pattern
              OR p.product_code ILIKE :pattern)
        ORDER BY p.name,p.id
    """), {"shop": shop, "query": query.strip(), "pattern": f"%{query.strip()}%"}).mappings().all()
    result = []
    for row in rows:
        item = dict(row)
        item["id"] = item["product_id"]
        item["unit"] = item["base_unit"]
        item["price_inr"] = item["current_selling_price"]
        item["size"] = (f"{item['size_value']} {item['size_unit']}" if item["size_value"] is not None else item["variant"])
        item["label"] = " ".join(value for value in (item["name"], item["size"] or item["variant"]) if value)
        threshold = Decimal(item["reorder_level"])
        showcase, godown, total = map(Decimal, (item["showcase"], item["godown"], item["total"]))
        item.update(low=threshold > 0 and total <= threshold,
                    showcase_restock=threshold > showcase and godown > 0,
                    supplier_reorder=threshold > 0 and total <= threshold,
                    showcase_restock_qty=max(Decimal(0), threshold-showcase) if threshold > showcase and godown > 0 else Decimal(0),
                    supplier_reorder_qty=max(Decimal(0), threshold-total) if threshold > 0 and total <= threshold else Decimal(0))
        item["recommended_action"] = ("both" if item["showcase_restock"] and item["supplier_reorder"] else
            "bring_from_godown" if item["showcase_restock"] else
            "reorder_from_supplier" if item["supplier_reorder"] else "none")
        result.append(item)
    return result


def inventory_attention(db: Session) -> list[dict]:
    return [item for item in list_inventory(db) if item["showcase_restock"] or item["supplier_reorder"]]


def product_stock(db: Session, product_id: UUID) -> dict:
    rows = db.execute(text("""
        SELECT p.id AS product_id, p.name, p.product_code, p.base_unit, p.current_selling_price,
               l.id AS location_id, l.name AS location, COALESCE(b.quantity, 0) AS quantity
        FROM products p CROSS JOIN stock_locations l
        LEFT JOIN inventory_balances b ON b.shop_id=p.shop_id AND b.product_id=p.id AND b.location_id=l.id
        WHERE p.shop_id=:shop AND p.id=:product AND l.shop_id=:shop AND l.status='active'
        ORDER BY l.name
    """), {"shop": _shop_id(db), "product": product_id}).mappings().all()
    if not rows:
        raise NotFound("product not found")
    return {"product_id": product_id, "name": rows[0]["name"], "unit": rows[0]["base_unit"],
            "locations": [{"id": r["location_id"], "name": r["location"], "quantity": r["quantity"]}
                          for r in rows]}


def movement_history(db: Session, *, product_id: UUID | None = None, limit: int = 100) -> list[dict]:
    rows = db.execute(text("""
        SELECT m.id, m.product_id, p.name AS product_name, m.batch_id, m.from_location_id,
               src.name AS from_location, m.to_location_id, dst.name AS to_location,
               m.movement_type, m.quantity, m.unit, m.reason, m.created_at
        FROM stock_movements m
        JOIN products p ON p.id=m.product_id AND p.shop_id=m.shop_id
        LEFT JOIN stock_locations src ON src.id=m.from_location_id AND src.shop_id=m.shop_id
        LEFT JOIN stock_locations dst ON dst.id=m.to_location_id AND dst.shop_id=m.shop_id
        WHERE m.shop_id=:shop AND (CAST(:product AS uuid) IS NULL OR m.product_id=:product)
        ORDER BY m.created_at DESC, m.id DESC LIMIT :limit
    """), {"shop": _shop_id(db), "product": product_id, "limit": limit}).mappings().all()
    return [dict(row) for row in rows]


def _idempotency(db: Session, shop_id: UUID, key: str, operation: str, payload: dict) -> UUID | None:
    if not key.strip():
        raise ValueError("idempotency key is required")
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    inserted = db.execute(text("""
        INSERT INTO idempotency_records (id, shop_id, idempotency_key, operation_type, request_hash, status)
        VALUES (:id, :shop, :key, :operation, :hash, 'processing')
        ON CONFLICT (shop_id, idempotency_key) DO NOTHING RETURNING id
    """), {"id": uuid.uuid4(), "shop": shop_id, "key": key, "operation": operation, "hash": digest}).scalar_one_or_none()
    if inserted:
        return None
    prior = db.execute(text("""
        SELECT operation_type, request_hash, status, result_ref FROM idempotency_records
        WHERE shop_id=:shop AND idempotency_key=:key FOR UPDATE
    """), {"shop": shop_id, "key": key}).mappings().one()
    if prior["request_hash"] != digest or prior["operation_type"] != operation:
        raise Conflict("idempotency key was already used for a different request")
    if prior["status"] != "completed" or not prior["result_ref"]:
        raise Conflict("matching request is still processing")
    return UUID(prior["result_ref"])


def receive_stock(db: Session, *, product_id: UUID, location_id: UUID, quantity: Decimal,
                  unit: str, idempotency_key: str, supplier_id: UUID | None = None,
                  purchase_bill_line_id: UUID | None = None, lot_number: str | None = None,
                  expiry_date=None, unit_cost=None, transactional: bool = True) -> dict:
    if quantity <= 0:
        raise ValueError("quantity must be greater than zero")
    if not idempotency_key.strip():
        raise ValueError("idempotency key is required")
    shop = _shop_id(db)
    payload = {"product_id": product_id, "location_id": location_id, "quantity": quantity, "unit": unit,
               "supplier_id": supplier_id, "purchase_bill_line_id": purchase_bill_line_id,
               "lot_number": lot_number, "expiry_date": expiry_date, "unit_cost": unit_cost}
    # Purchasing can compose several receipts into the same bill transaction.
    with ((db.begin_nested() if db.in_transaction() else db.begin()) if transactional else nullcontext()):
        replay = _idempotency(db, shop, idempotency_key, "inventory.receive", payload)
        if replay:
            return {"batch_id": replay, "replayed": True}
        product = db.execute(text("""
            SELECT base_unit FROM products WHERE shop_id=:shop AND id=:id AND status='active' FOR SHARE
        """), {"shop": shop, "id": product_id}).mappings().first()
        if not product:
            raise NotFound("active product not found")
        location = db.execute(text("""
            SELECT id FROM stock_locations WHERE shop_id=:shop AND id=:id AND status='active' FOR SHARE
        """), {"shop": shop, "id": location_id}).scalar_one_or_none()
        if not location:
            raise NotFound("active stock location not found")
        if unit != product["base_unit"]:
            raise ValueError("receipt unit must match the product base unit")
        if purchase_bill_line_id:
            line = db.execute(text("""SELECT l.product_id,l.quantity,l.received_quantity,b.supplier_id,b.status
                FROM purchase_bill_lines l JOIN purchase_bills b ON b.shop_id=l.shop_id AND b.id=l.purchase_bill_id
                WHERE l.shop_id=:shop AND l.id=:id FOR UPDATE OF l,b"""),
                {"shop": shop, "id": purchase_bill_line_id}).mappings().first()
            if not line or line["product_id"] != product_id or line["status"] != "posted":
                raise NotFound("receivable purchase line not found")
            if supplier_id and supplier_id != line["supplier_id"]:
                raise Conflict("supplier does not match the purchase bill")
            supplier_id = line["supplier_id"]
            if Decimal(line["received_quantity"])+quantity > Decimal(line["quantity"]):
                raise Conflict("receipt exceeds the purchase line quantity")
            db.execute(text("UPDATE purchase_bill_lines SET received_quantity=received_quantity+:qty WHERE shop_id=:shop AND id=:id"),
                       {"qty": quantity, "shop": shop, "id": purchase_bill_line_id})
        batch_id = uuid.uuid4()
        db.execute(text("""
            INSERT INTO stock_batches (id,shop_id,product_id,supplier_id,purchase_bill_line_id,
              supplier_lot_number,received_quantity,remaining_quantity,unit,unit_cost_snapshot,location_id,expiry_date)
            VALUES (:id,:shop,:product,:supplier,:line,:lot,:qty,:qty,:unit,:cost,:location,:expiry)
        """), {"id": batch_id, "shop": shop, "product": product_id, "supplier": supplier_id,
               "line": purchase_bill_line_id, "lot": lot_number, "qty": quantity, "unit": unit,
               "cost": unit_cost, "location": location_id, "expiry": expiry_date})
        db.execute(text("""
            INSERT INTO inventory_balances (id,shop_id,product_id,location_id,quantity)
            VALUES (:id,:shop,:product,:location,:qty)
            ON CONFLICT (shop_id,product_id,location_id)
            DO UPDATE SET quantity=inventory_balances.quantity+EXCLUDED.quantity, updated_at=now()
        """), {"id": uuid.uuid4(), "shop": shop, "product": product_id,
               "location": location_id, "qty": quantity})
        movement_id = uuid.uuid4()
        db.execute(text("""
            INSERT INTO stock_movements (id,shop_id,product_id,batch_id,to_location_id,movement_type,quantity,unit)
            VALUES (:id,:shop,:product,:batch,:location,'receipt',:qty,:unit)
        """), {"id": movement_id, "shop": shop, "product": product_id,
               "batch": batch_id, "location": location_id, "qty": quantity, "unit": unit})
        db.execute(text("""
            UPDATE idempotency_records SET status='completed', result_ref=:result
            WHERE shop_id=:shop AND idempotency_key=:key
        """), {"result": str(batch_id), "shop": shop, "key": idempotency_key})
    return {"batch_id": batch_id, "movement_id": movement_id, "product_id": product_id,
            "location_id": location_id, "quantity": quantity, "replayed": False}


def transfer_stock(db: Session, *, product_id: UUID, from_location_id: UUID,
                   to_location_id: UUID, quantity: Decimal, unit: str,
                   idempotency_key: str, owner_approved: bool, transactional: bool = True) -> dict:
    if not owner_approved:
        raise ValueError("owner approval is required before moving stock")
    if quantity <= 0 or from_location_id == to_location_id:
        raise ValueError("quantity must be positive and locations must differ")
    shop = _shop_id(db)
    payload = {"product_id": product_id, "from": from_location_id, "to": to_location_id,
               "quantity": quantity, "unit": unit}
    with (db.begin() if transactional else nullcontext()):
        replay = _idempotency(db, shop, idempotency_key, "inventory.transfer", payload)
        if replay:
            return {"transfer_id": replay, "replayed": True}
        product = db.execute(text("SELECT base_unit FROM products WHERE shop_id=:shop AND id=:id AND status='active' FOR SHARE"),
                             {"shop": shop, "id": product_id}).mappings().first()
        locations = db.execute(text("SELECT id FROM stock_locations WHERE shop_id=:shop AND status='active' AND id IN (:src,:dst) FOR UPDATE"),
                               {"shop": shop, "src": from_location_id, "dst": to_location_id}).scalars().all()
        if not product or len(locations) != 2:
            raise NotFound("active product or stock location not found")
        if product["base_unit"] != unit:
            raise ValueError("transfer unit must match the product base unit")
        balance = db.execute(text("""SELECT quantity FROM inventory_balances WHERE shop_id=:shop
            AND product_id=:product AND location_id=:location FOR UPDATE"""),
            {"shop": shop, "product": product_id, "location": from_location_id}).scalar_one_or_none()
        if balance is None or Decimal(balance) < quantity:
            raise Conflict("insufficient stock at the source location")
        batches = db.execute(text("""SELECT * FROM stock_batches WHERE shop_id=:shop AND product_id=:product
            AND location_id=:location AND status='active' AND remaining_quantity>0
            ORDER BY received_at,id FOR UPDATE"""),
            {"shop": shop, "product": product_id, "location": from_location_id}).mappings().all()
        remaining = quantity
        transfer_id = uuid.uuid4()
        total_batch_qty = sum((Decimal(row["remaining_quantity"]) for row in batches), Decimal(0))
        if total_batch_qty < quantity:
            raise Conflict("stock balance does not reconcile with its batches")
        for batch in batches:
            moved = min(Decimal(batch["remaining_quantity"]), remaining)
            db.execute(text("UPDATE stock_batches SET remaining_quantity=remaining_quantity-:qty WHERE shop_id=:shop AND id=:id"),
                       {"qty": moved, "shop": shop, "id": batch["id"]})
            db.execute(text("""INSERT INTO stock_batches(id,shop_id,product_id,supplier_id,purchase_bill_line_id,
                supplier_lot_number,received_at,expiry_date,received_quantity,remaining_quantity,unit,
                unit_cost_snapshot,location_id,status)
                VALUES (:id,:shop,:product,:supplier,:line,:lot,:received,:expiry,:qty,:qty,:unit,:cost,:location,'active')"""),
                {"id": uuid.uuid4(), "shop": shop, "product": product_id, "supplier": batch["supplier_id"],
                 "line": batch["purchase_bill_line_id"], "lot": batch["supplier_lot_number"],
                 "received": batch["received_at"], "expiry": batch["expiry_date"], "qty": moved,
                 "unit": batch["unit"], "cost": batch["unit_cost_snapshot"], "location": to_location_id})
            movement_id = uuid.uuid4()
            db.execute(text("""INSERT INTO stock_movements(id,shop_id,product_id,batch_id,from_location_id,
                to_location_id,movement_type,quantity,unit,source_type,source_id)
                VALUES (:id,:shop,:product,:batch,:src,:dst,'transfer',:qty,:unit,'stock_transfer',:transfer)"""),
                {"id": movement_id, "shop": shop, "product": product_id, "batch": batch["id"],
                 "src": from_location_id, "dst": to_location_id, "qty": moved, "unit": unit,
                 "transfer": transfer_id})
            remaining -= moved
            if remaining == 0:
                break
        db.execute(text("UPDATE inventory_balances SET quantity=quantity-:qty,updated_at=now() WHERE shop_id=:shop AND product_id=:product AND location_id=:location"),
                   {"qty": quantity, "shop": shop, "product": product_id, "location": from_location_id})
        db.execute(text("""INSERT INTO inventory_balances(id,shop_id,product_id,location_id,quantity)
            VALUES (:id,:shop,:product,:location,:qty)
            ON CONFLICT(shop_id,product_id,location_id) DO UPDATE
            SET quantity=inventory_balances.quantity+EXCLUDED.quantity,updated_at=now()"""),
            {"id": uuid.uuid4(), "shop": shop, "product": product_id, "location": to_location_id, "qty": quantity})
        db.execute(text("""INSERT INTO audit_events(id,shop_id,actor_id,event_type,entity_type,entity_id,description)
            VALUES (:id,:shop,:actor,'inventory.transferred','stock_transfer',:entity,'Stock transferred between locations')"""),
            {"id": uuid.uuid4(), "shop": shop, "actor": db.info.get("user_id"), "entity": transfer_id})
        _finish_idempotency(db, shop, idempotency_key, transfer_id)
    return {"transfer_id": transfer_id, "product_id": product_id, "quantity": quantity,
            "from_location_id": from_location_id, "to_location_id": to_location_id, "replayed": False}


def set_reorder_threshold(db: Session, *, product_id: UUID, minimum_quantity: Decimal,
                          idempotency_key: str, owner_approved: bool) -> dict:
    if not owner_approved:
        raise ValueError("owner approval is required to change the reorder threshold")
    if minimum_quantity < 0 or not idempotency_key.strip():
        raise ValueError("threshold must be nonnegative and idempotency key is required")
    shop = _shop_id(db)
    payload = {"product_id": product_id, "minimum_quantity": minimum_quantity}
    with db.begin():
        replay = _idempotency(db, shop, idempotency_key, "inventory.set_threshold", payload)
        if replay:
            return {"product_id": product_id, "minimum_quantity": minimum_quantity, "replayed": True}
        prior = db.execute(text("SELECT id FROM products WHERE shop_id=:shop AND id=:id AND status='active' FOR UPDATE"),
                           {"shop": shop, "id": product_id}).scalar_one_or_none()
        if not prior:
            raise NotFound("active product not found")
        db.execute(text("""INSERT INTO inventory_reorder_thresholds(id,shop_id,product_id,minimum_quantity)
            VALUES (:id,:shop,:product,:quantity)
            ON CONFLICT(shop_id,product_id) DO UPDATE SET minimum_quantity=EXCLUDED.minimum_quantity,
            updated_at=now()"""),
            {"id": uuid.uuid4(), "shop": shop, "product": product_id, "quantity": minimum_quantity})
        db.execute(text("""INSERT INTO audit_events(id,shop_id,actor_id,event_type,entity_type,entity_id,description)
            VALUES (:id,:shop,:actor,'inventory.threshold_changed','product',:entity,'Inventory reorder threshold changed')"""),
            {"id": uuid.uuid4(), "shop": shop, "actor": db.info.get("user_id"), "entity": product_id})
        _finish_idempotency(db, shop, idempotency_key, product_id)
    return {"product_id": product_id, "minimum_quantity": minimum_quantity, "replayed": False}


def reconcile_inventory(db: Session) -> list[dict]:
    rows = db.execute(text("""SELECT b.product_id,p.name,b.location_id,l.name AS location,b.quantity,
            COALESCE(sum(s.remaining_quantity),0) AS batch_quantity
        FROM inventory_balances b JOIN products p ON p.shop_id=b.shop_id AND p.id=b.product_id
        JOIN stock_locations l ON l.shop_id=b.shop_id AND l.id=b.location_id
        LEFT JOIN stock_batches s ON s.shop_id=b.shop_id AND s.product_id=b.product_id
            AND s.location_id=b.location_id AND s.status='active'
        WHERE b.shop_id=:shop GROUP BY b.product_id,p.name,b.location_id,l.name,b.quantity
        ORDER BY p.name,l.name"""), {"shop": _shop_id(db)}).mappings().all()
    return [{**dict(row), "matches": Decimal(row["quantity"]) == Decimal(row["batch_quantity"])} for row in rows]


def _finish_idempotency(db: Session, shop: UUID, key: str, result: UUID) -> None:
    db.execute(text("UPDATE idempotency_records SET status='completed',result_ref=:result WHERE shop_id=:shop AND idempotency_key=:key"),
               {"result": str(result), "shop": shop, "key": key})


def correct_receipt(db: Session, receipt_id: UUID, *, quantity: Decimal, reason: str,
                    idempotency_key: str, owner_approved: bool, transactional: bool = True) -> dict:
    """Set an untouched receipt's intended total; retain its original movement."""
    from ...auth import require_owner_role
    require_owner_role(db)
    if not owner_approved:
        raise Conflict("owner approval is required to correct a receipt")
    quantity = Decimal(quantity)
    if not quantity.is_finite() or quantity < 0 or quantity >= Decimal('100000000000') or quantity != quantity.quantize(Decimal('0.001')):
        raise ValueError("receipt total must be nonnegative with at most 3 decimal places")
    if not reason.strip() or len(reason) > 1000:
        raise ValueError("a correction reason of 1 to 1000 characters is required")
    shop = _shop_id(db)
    payload = {"receipt_id": receipt_id, "quantity": quantity, "reason": reason.strip()}
    with (db.begin() if transactional else nullcontext()):
        replay = _idempotency(db, shop, idempotency_key, "inventory.correct_receipt", payload)
        if replay:
            return {"movement_id": replay, "receipt_id": receipt_id, "quantity": quantity, "replayed": True}
        receipt = db.execute(text("""SELECT * FROM stock_movements
            WHERE shop_id=:shop AND id=:id AND movement_type='receipt'"""),
            {"shop": shop, "id": receipt_id}).mappings().first()
        if not receipt or not receipt['batch_id'] or not receipt['to_location_id']:
            raise NotFound("original receipt not found in this shop")
        linked_line = db.execute(text("SELECT purchase_bill_line_id FROM stock_batches WHERE shop_id=:shop AND id=:id"),
            {"shop": shop, "id": receipt['batch_id']}).scalar_one_or_none()
        line = None
        if linked_line:
            # Receipt posting locks purchase lines before balances as well.
            line = db.execute(text("""SELECT l.id,l.quantity,l.received_quantity,b.status FROM purchase_bill_lines l
                JOIN purchase_bills b ON b.shop_id=l.shop_id AND b.id=l.purchase_bill_id
                WHERE l.shop_id=:shop AND l.id=:id FOR UPDATE OF l,b"""),
                {"shop": shop, "id": linked_line}).mappings().one()
        # Match the balance-before-batch lock order used by sales and transfers.
        balance = db.execute(text("""SELECT quantity FROM inventory_balances WHERE shop_id=:shop
            AND product_id=:product AND location_id=:location FOR UPDATE"""),
            {"shop": shop, "product": receipt['product_id'], "location": receipt['to_location_id']}).scalar_one_or_none()
        batch = db.execute(text("SELECT * FROM stock_batches WHERE shop_id=:shop AND id=:id FOR UPDATE"),
            {"shop": shop, "id": receipt['batch_id']}).mappings().first()
        if not batch or batch['status'] != 'active':
            raise Conflict("receipt batch is no longer active")
        downstream = db.execute(text("""SELECT EXISTS(SELECT 1 FROM stock_movements
            WHERE shop_id=:shop AND batch_id=:batch AND from_location_id IS NOT NULL
              AND movement_type <> 'sale' AND source_type IS DISTINCT FROM 'receipt_correction')"""),
            {"shop": shop, "batch": batch['id']}).scalar_one()
        if downstream or batch['location_id'] != receipt['to_location_id']:
            raise Conflict("receipt stock was moved or adjusted; resolve downstream operations before correcting it")
        prior = Decimal(batch['received_quantity'])
        delta = quantity - prior
        if delta == 0:
            raise Conflict("receipt already has this quantity")
        if balance is None or Decimal(balance) + delta < 0 or Decimal(batch['remaining_quantity']) + delta < 0:
            raise Conflict("correction would make stock negative")
        if line:
            received = Decimal(line['received_quantity']) + delta
            if line['status'] != 'posted' or received < 0 or received > Decimal(line['quantity']):
                raise Conflict("corrected receipt must fit the posted purchase line quantity")
            db.execute(text("UPDATE purchase_bill_lines SET received_quantity=:qty WHERE shop_id=:shop AND id=:id"),
                {"qty": received, "shop": shop, "id": line['id']})
        # A fully reversed batch retains its positive historical received quantity,
        # as required by the schema; zero remaining and reversed status exclude it.
        db.execute(text("""UPDATE stock_batches SET received_quantity=:received,
            remaining_quantity=remaining_quantity+:delta,status=:status WHERE shop_id=:shop AND id=:id"""),
            {"received": quantity or prior, "delta": delta, "status": 'active' if quantity else 'reversed',
             "shop": shop, "id": batch['id']})
        db.execute(text("""UPDATE inventory_balances SET quantity=quantity+:delta,updated_at=now()
            WHERE shop_id=:shop AND product_id=:product AND location_id=:location"""),
            {"delta": delta, "shop": shop, "product": receipt['product_id'], "location": batch['location_id']})
        movement = uuid.uuid4()
        db.execute(text("""INSERT INTO stock_movements(id,shop_id,product_id,batch_id,from_location_id,
            to_location_id,movement_type,quantity,unit,source_type,source_id,reason,actor_id)
            VALUES (:id,:shop,:product,:batch,:src,:dst,:type,:qty,:unit,'receipt_correction',:receipt,:reason,:actor)"""),
            {"id": movement, "shop": shop, "product": receipt['product_id'], "batch": batch['id'],
             "src": batch['location_id'] if delta < 0 else None, "dst": batch['location_id'] if delta > 0 else None,
             "type": 'adjustment' if quantity else 'reversal', "qty": abs(delta), "unit": batch['unit'],
             "receipt": receipt_id, "reason": reason.strip(), "actor": db.info.get('user_id')})
        db.execute(text("""INSERT INTO audit_events(id,shop_id,actor_id,event_type,entity_type,entity_id,description)
            VALUES (:id,:shop,:actor,'inventory.receipt_corrected','stock_movement',:receipt,:description)"""),
            {"id": uuid.uuid4(), "shop": shop, "actor": db.info.get('user_id'), "receipt": receipt_id,
             "description": f"Receipt total {prior} -> {quantity}; stock change {delta}: {reason.strip()}"})
        _finish_idempotency(db, shop, idempotency_key, movement)
    return {"movement_id": movement, "receipt_id": receipt_id, "quantity": quantity,
            "previous_quantity": prior, "delta": delta, "replayed": False}
