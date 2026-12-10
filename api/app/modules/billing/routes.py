from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...db import get_db
from . import service

router = APIRouter(prefix="/sales-bills", tags=["billing"])


class BillLineIn(BaseModel):
    product_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    discount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    tax: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)


class BillDraftIn(BaseModel):
    customer_id: UUID | None = None
    bill_type: Literal["cash", "credit"] | None = None
    lines: list[BillLineIn] = Field(min_length=1, max_length=100)


@router.get("")
def list_bills(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    return service.list_bills(db, limit)


@router.post("")
def create_draft(body: BillDraftIn, idempotency_key: str = Header(min_length=1, max_length=100),
                 db: Session = Depends(get_db)):
    lines = [line.model_dump() for line in body.lines]
    return service.create_bill_draft(db, customer_id=body.customer_id, lines=lines,
                                     idempotency_key=idempotency_key, bill_type=body.bill_type)


@router.get("/{bill_id}")
def bill_detail(bill_id: UUID, db: Session = Depends(get_db)):
    return service.get_bill(db, bill_id)


@router.post("/{bill_id}/complete")
def complete_bill(bill_id: UUID, idempotency_key: str = Header(min_length=1, max_length=100),
                  db: Session = Depends(get_db)):
    return service.complete_bill(db, bill_id, idempotency_key)


@router.post("/{bill_id}/cancel")
def cancel_bill(bill_id: UUID, db: Session = Depends(get_db)):
    return service.cancel_draft(db, bill_id)
