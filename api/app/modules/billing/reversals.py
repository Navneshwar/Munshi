"""Void unpaid posted bills, restoring their exact original batch allocations."""
import uuid
from decimal import Decimal
from sqlalchemy import text
from ...actions import Conflict, NotFound
from ...auth import require_owner_role
from . import service


def void_unpaid(db, bill_id, *, reason, owner_approved, idempotency_key):
    require_owner_role(db)
    if not owner_approved or not reason.strip():
        raise Conflict('Owner approval and a reason are required')
    shop = service._shop_id(db)
    with db.begin():
        replay = service._claim(db, shop, idempotency_key, 'billing.void', {'id': bill_id, 'reason': reason})
        if replay:
            return {**service._view(db, shop, bill_id), 'replayed': True}
        bill = db.execute(text('SELECT * FROM sales_bills WHERE shop_id=:shop AND id=:id FOR UPDATE'),
                          {'shop': shop, 'id': bill_id}).mappings().first()
        if not bill:
            raise NotFound('bill not found in this shop')
        if bill['bill_status'] != 'posted':
            raise Conflict('only a posted bill can be voided; cancel drafts separately')
        paid = db.execute(text('SELECT EXISTS(SELECT 1 FROM payment_allocations WHERE shop_id=:shop AND sales_bill_id=:id)'),
                          {'shop': shop, 'id': bill_id}).scalar_one()
        if paid or bill['payment_status'] != 'unpaid' or bill['bill_type'] == 'cash':
            raise Conflict('This bill requires a refund or payment-allocation reversal. No stock or customer balance was changed.')
        allocations = db.execute(text("""SELECT a.batch_id,sum(a.quantity) AS quantity,b.product_id,b.location_id,b.unit
            FROM stock_batch_allocations a JOIN sales_bill_lines l ON l.shop_id=a.shop_id AND l.id=a.sales_bill_line_id
            JOIN stock_batches b ON b.shop_id=a.shop_id AND b.id=a.batch_id
            WHERE a.shop_id=:shop AND l.sales_bill_id=:bill
            GROUP BY a.batch_id,b.product_id,b.location_id,b.unit ORDER BY b.product_id,b.location_id,a.batch_id"""),
            {'shop': shop, 'bill': bill_id}).mappings().all()
        sold = db.execute(text('SELECT COALESCE(sum(quantity),0) FROM sales_bill_lines WHERE shop_id=:shop AND sales_bill_id=:bill'),
                          {'shop': shop, 'bill': bill_id}).scalar_one()
        if sum((Decimal(a['quantity']) for a in allocations), Decimal(0)) != Decimal(sold):
            raise Conflict('Original sale allocations are incomplete; reconcile the bill before voiding')
        for a in allocations:
            balance = db.execute(text('SELECT quantity FROM inventory_balances WHERE shop_id=:shop AND product_id=:product AND location_id=:location FOR UPDATE'),
                {'shop': shop, 'product': a['product_id'], 'location': a['location_id']}).scalar_one_or_none()
            batch = db.execute(text('SELECT * FROM stock_batches WHERE shop_id=:shop AND id=:id FOR UPDATE'),
                               {'shop': shop, 'id': a['batch_id']}).mappings().one()
            if balance is None or batch['status'] != 'active' or Decimal(batch['remaining_quantity']) + Decimal(a['quantity']) > Decimal(batch['received_quantity']):
                raise Conflict('Original batch cannot safely accept returned stock; reconcile it before voiding')
            db.execute(text('UPDATE stock_batches SET remaining_quantity=remaining_quantity+:qty WHERE shop_id=:shop AND id=:id'),
                       {'qty': a['quantity'], 'shop': shop, 'id': a['batch_id']})
            db.execute(text('UPDATE inventory_balances SET quantity=quantity+:qty,updated_at=now() WHERE shop_id=:shop AND product_id=:product AND location_id=:location'),
                       {'qty': a['quantity'], 'shop': shop, 'product': a['product_id'], 'location': a['location_id']})
            db.execute(text("""INSERT INTO stock_movements(id,shop_id,product_id,batch_id,to_location_id,movement_type,
                quantity,unit,source_type,source_id,reason,actor_id)
                VALUES (:id,:shop,:product,:batch,:location,'reversal',:qty,:unit,'sales_bill_void',:bill,:reason,:actor)"""),
                {'id': uuid.uuid4(), 'shop': shop, 'product': a['product_id'], 'batch': a['batch_id'],
                 'location': a['location_id'], 'qty': a['quantity'], 'unit': a['unit'], 'bill': bill_id,
                 'reason': reason, 'actor': db.info.get('user_id')})
        db.execute(text("UPDATE sales_bills SET bill_status='reversed' WHERE shop_id=:shop AND id=:id"), {'shop': shop, 'id': bill_id})
        db.execute(text("""INSERT INTO audit_events(id,shop_id,actor_id,event_type,entity_type,entity_id,description)
            VALUES (:id,:shop,:actor,'bill.voided','sales_bill',:bill,:reason)"""),
            {'id': uuid.uuid4(), 'shop': shop, 'actor': db.info.get('user_id'), 'bill': bill_id, 'reason': reason})
        service._finish_key(db, shop, idempotency_key, bill_id)
        result = service._view(db, shop, bill_id)
    return {**result, 'replayed': False}
