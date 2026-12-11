"""Conservative reversals using existing domain states; originals remain immutable."""
import uuid
from decimal import Decimal
from sqlalchemy import text
from ...actions import Conflict, NotFound
from ...auth import require_owner_role
from . import service


def reverse_unallocated(db, payment_id, *, reason, owner_approved, idempotency_key):
    require_owner_role(db)
    if not owner_approved or not reason.strip():
        raise Conflict('Owner approval and a reason are required')
    shop = service._shop(db)
    with db.begin():
        replay = service._claim(db, shop, idempotency_key, 'payments.reverse', {'id': payment_id, 'reason': reason})
        if replay:
            return {'payment_id': replay, 'status': 'reversed', 'replayed': True}
        payment = db.execute(text('SELECT * FROM payments WHERE shop_id=:shop AND id=:id FOR UPDATE'),
            {'shop': shop, 'id': payment_id}).mappings().first()
        if not payment:
            raise NotFound('payment not found in this shop')
        if payment['status'] != 'posted':
            raise Conflict('only a posted payment can be reversed')
        if db.execute(text('SELECT EXISTS(SELECT 1 FROM payment_allocations WHERE shop_id=:shop AND payment_id=:id)'),
                      {'shop': shop, 'id': payment_id}).scalar_one():
            raise Conflict('This payment has bill allocations. Allocation reversal and refund accounting are required; no balances were changed.')
        db.execute(text("UPDATE payments SET status='reversed' WHERE shop_id=:shop AND id=:id"), {'shop': shop, 'id': payment_id})
        db.execute(text("""INSERT INTO audit_events(id,shop_id,actor_id,event_type,entity_type,entity_id,description)
            VALUES (:id,:shop,:actor,'payment.reversed','payment',:payment,:reason)"""),
            {'id': uuid.uuid4(), 'shop': shop, 'actor': db.info.get('user_id'), 'payment': payment_id, 'reason': reason})
        service._finish(db, shop, idempotency_key, payment_id)
    return {'payment_id': payment_id, 'status': 'reversed', 'amount': Decimal(payment['amount']), 'replayed': False}
