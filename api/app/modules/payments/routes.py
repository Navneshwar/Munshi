from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...actions import Conflict
from ...auth_api import require_owner
from ...db import get_db
from . import service

router = APIRouter(prefix="/payments", tags=["payments"])


class PaymentIn(BaseModel):
    counterparty_type: Literal["customer", "supplier"]
    customer_id: UUID | None = None
    supplier_id: UUID | None = None
    direction: Literal["in", "out"]
    amount: Decimal = Field(gt=0, decimal_places=2)
    method: str = Field(min_length=1, max_length=40)
    paid_at: datetime
    reference: str | None = Field(default=None, max_length=200)
    owner_approved: bool


class AllocationIn(BaseModel):
    bill_id: UUID
    amount: Decimal = Field(gt=0, decimal_places=2)


class AllocationsIn(BaseModel):
    allocations: list[AllocationIn] = Field(min_length=1, max_length=100)
    owner_approved: bool


class ReversalIn(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)
    owner_approved: bool


@router.post("/{payment_id}/reverse", dependencies=[Depends(require_owner)])
def reverse_payment(payment_id: UUID, body: ReversalIn,
                    idempotency_key: str = Header(min_length=1, max_length=100), db: Session = Depends(get_db)):
    from .reversals import reverse_unallocated
    return reverse_unallocated(db, payment_id, **body.model_dump(), idempotency_key=idempotency_key)


@router.get("")
def payments(counterparty_type: Literal["customer", "supplier"] | None = None,
             counterparty_id: UUID | None = None,
             limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    return service.list_payments(db, counterparty_type=counterparty_type,
                                 counterparty_id=counterparty_id, limit=limit)


@router.post("", dependencies=[Depends(require_owner)])
def record_payment(body: PaymentIn,
                   idempotency_key: str = Header(min_length=1, max_length=100),
                   db: Session = Depends(get_db)):
    values = body.model_dump()
    if not values.pop("owner_approved"):
        raise Conflict("owner approval is required to record a payment")
    return service.record_payment(db, **values, idempotency_key=idempotency_key)


@router.post("/{payment_id}/allocations", dependencies=[Depends(require_owner)])
def allocate_payment(payment_id: UUID, body: AllocationsIn,
                     idempotency_key: str = Header(min_length=1, max_length=100),
                     db: Session = Depends(get_db)):
    if not body.owner_approved:
        raise Conflict("owner approval is required to allocate a payment")
    return service.allocate_payment(db, payment_id,
                                    [item.model_dump() for item in body.allocations],
                                    idempotency_key)


@router.get("/summary")
def balances_summary(db: Session = Depends(get_db)):
    return service.balances_summary(db)


@router.get("/customers/{customer_id}/outstanding")
def outstanding(customer_id: UUID, db: Session = Depends(get_db)):
    return service.customer_outstanding(db, customer_id)


@router.get("/suppliers/{supplier_id}/outstanding")
def supplier_payables(supplier_id: UUID, db: Session = Depends(get_db)):
    return service.supplier_outstanding(db, supplier_id)


@router.get("/bills/{bill_id}")
def bill_history(bill_id: UUID, db: Session = Depends(get_db)):
    return service.bill_payment_history(db, bill_id)


@router.get("/purchase-bills/{bill_id}")
def purchase_bill_history(bill_id: UUID, db: Session = Depends(get_db)):
    return service.purchase_bill_payment_history(db, bill_id)
