"""Run only against a disposable, migrated PostgreSQL database."""
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.actions import Conflict, NotFound
from app.modules.inventory import service as inventory
from test_inventory_billing_payments import shop_db, _receive, _bill, _complete


def correct(db, receipt, quantity, key='correct'):
    result = inventory.correct_receipt(db, receipt['movement_id'], quantity=Decimal(quantity),
        reason='Owner corrected the delivery count', idempotency_key=key, owner_approved=True)
    db.commit()
    return result


def test_correction_partial_reversal_and_replay(shop_db):
    db, product, _, _, godown = shop_db
    receipt = _receive(db, product, godown, '10', 'receive')
    assert correct(db, receipt, '15')['delta'] == 5
    assert correct(db, receipt, '15')['replayed']
    assert correct(db, receipt, '7', 'reduce')['delta'] == -8
    result = correct(db, receipt, '0', 'reverse')
    assert result['delta'] == -7
    assert all(row['matches'] for row in inventory.reconcile_inventory(db))
    original = db.execute(text('SELECT quantity FROM stock_movements WHERE id=:id'), {'id': receipt['movement_id']}).scalar_one()
    assert original == 10
    db.rollback()
    with pytest.raises(Conflict, match='no longer active'):
        correct(db, receipt, '2', 'after-reversal')
    db.rollback()


def test_cross_shop_and_duplicate_key_conflict(shop_db):
    db, product, _, _, godown = shop_db
    receipt = _receive(db, product, godown, '10', 'receive')
    correct(db, receipt, '12')
    with pytest.raises(Conflict, match='different request'):
        correct(db, receipt, '13')
    db.rollback()
    db.info['shop_id'] = uuid4()
    # A real second tenant is required by the idempotency foreign key.
    db.execute(text("INSERT INTO shops(id,name) VALUES (:id,'Other tenant')"), {'id': db.info['shop_id']})
    db.commit()
    with pytest.raises(NotFound):
        correct(db, receipt, '15', 'other-shop')
    db.rollback()


def test_correction_preserves_sales_and_rejects_consumed_quantities(shop_db):
    db, product, customer, showcase, _ = shop_db
    receipt = _receive(db, product, showcase, '10', 'receive')
    _complete(db, _bill(db, product, customer, '2', 'bill')['id'], 'complete')
    assert correct(db, receipt, '15')['delta'] == 5
    assert correct(db, receipt, '9', 'reduce')['delta'] == -6
    with pytest.raises(Conflict, match='negative'):
        correct(db, receipt, '1', 'consumed')
    db.rollback()


@pytest.mark.parametrize('quantity', ['-1', '0.0001', 'NaN', 'Infinity'])
def test_invalid_quantity_cannot_write(shop_db, quantity):
    db, *_ = shop_db
    with pytest.raises(ValueError):
        inventory.correct_receipt(db, uuid4(), quantity=Decimal(quantity), reason='Correction',
            idempotency_key='invalid', owner_approved=True)


def test_owner_approval_cannot_be_skipped(shop_db):
    db, *_ = shop_db
    with pytest.raises(Conflict, match='owner approval'):
        inventory.correct_receipt(db, uuid4(), quantity=Decimal(1), reason='Correction',
            idempotency_key='unapproved', owner_approved=False)


def test_unpaid_bill_void_restores_original_stock_once(shop_db):
    from app.modules.billing.reversals import void_unpaid
    from app.modules.payments.service import customer_outstanding
    db, product, customer, showcase, godown = shop_db
    _receive(db, product, showcase, '10', 'receive')
    _receive(db, product, godown, '5', 'godown')
    bill = _complete(db, _bill(db, product, customer, '2', 'bill')['id'], 'complete')
    kwargs = dict(reason='Owner cancelled sale', owner_approved=True, idempotency_key='void')
    assert void_unpaid(db, bill['id'], **kwargs)['bill_status'] == 'reversed'
    assert void_unpaid(db, bill['id'], **kwargs)['replayed']
    stock = inventory.product_stock(db, product)
    assert {r['id']: r['quantity'] for r in stock['locations']} == {showcase: Decimal(10), godown: Decimal(5)}
    assert customer_outstanding(db, customer)['outstanding'] == 0
    assert all(r['matches'] for r in inventory.reconcile_inventory(db))


def test_payment_reversal_retains_original_and_rejects_allocations(shop_db):
    from datetime import datetime, timezone
    from app.modules.payments import service as payments
    from app.modules.payments.reversals import reverse_unallocated
    db, product, customer, showcase, _ = shop_db
    payment = payments.record_payment(db, counterparty_type='customer', customer_id=customer, supplier_id=None,
        direction='in', amount=Decimal(10), method='cash', paid_at=datetime.now(timezone.utc), idempotency_key='payment')
    kwargs = dict(reason='Duplicate payment entry', owner_approved=True, idempotency_key='reverse-payment')
    assert reverse_unallocated(db, payment['id'], **kwargs)['status'] == 'reversed'
    assert reverse_unallocated(db, payment['id'], **kwargs)['replayed']
    original = db.execute(text('SELECT amount,status FROM payments WHERE id=:id'), {'id': payment['id']}).one()
    assert original.amount == 10 and original.status == 'reversed'
    db.rollback()
    _receive(db, product, showcase, '2', 'receive')
    bill = _complete(db, _bill(db, product, customer, '1', 'bill')['id'], 'complete')
    payment = payments.record_payment(db, counterparty_type='customer', customer_id=customer, supplier_id=None,
        direction='in', amount=Decimal(1), method='cash', paid_at=datetime.now(timezone.utc), idempotency_key='allocated-payment')
    payments.allocate_payment(db, payment['id'], [{'bill_id': bill['id'], 'amount': Decimal(1)}], 'allocate')
    with pytest.raises(Conflict, match='allocations'):
        reverse_unallocated(db, payment['id'], reason='Correction', owner_approved=True, idempotency_key='deny')
    db.rollback()
