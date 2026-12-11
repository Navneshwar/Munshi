from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...auth_api import require_owner
from ...db import get_db
from . import service

router = APIRouter(prefix="/inventory", tags=["inventory"])


class ReceiveStockIn(BaseModel):
    product_id: UUID
    location_id: UUID
    quantity: Decimal = Field(gt=0)
    unit: str = Field(min_length=1, max_length=40)
    supplier_id: UUID | None = None
    purchase_bill_line_id: UUID | None = None
    supplier_lot_number: str | None = Field(default=None, max_length=200)
    expiry_date: date | None = None
    unit_cost_snapshot: Decimal | None = Field(default=None, ge=0)
    owner_approved: bool


class TransferStockIn(BaseModel):
    product_id: UUID
    from_location_id: UUID
    to_location_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit: str = Field(min_length=1, max_length=40)
    owner_approved: bool


class ReorderThresholdIn(BaseModel):
    minimum_quantity: Decimal = Field(ge=0, max_digits=14, decimal_places=3)
    owner_approved: bool


class ReceiptCorrectionIn(BaseModel):
    quantity: Decimal = Field(ge=0, max_digits=14, decimal_places=3)
    reason: str = Field(min_length=1, max_length=1000)
    owner_approved: bool


@router.post("/receipts/{receipt_id}/correct", dependencies=[Depends(require_owner)])
def correct_receipt(receipt_id: UUID, body: ReceiptCorrectionIn,
                    idempotency_key: str = Header(min_length=1, max_length=100),
                    db: Session = Depends(get_db)):
    return service.correct_receipt(db, receipt_id, **body.model_dump(), idempotency_key=idempotency_key)


@router.get("")
def inventory(q: str = Query(default="", max_length=200), db: Session = Depends(get_db)):
    return service.list_inventory(db, q)


@router.get("/attention")
def inventory_attention(db: Session = Depends(get_db)):
    return service.inventory_attention(db)


@router.get("/products/{product_id}")
def product_stock(product_id: UUID, db: Session = Depends(get_db)):
    return service.product_stock(db, product_id)


@router.get("/movements")
def movements(product_id: UUID | None = None, limit: int = Query(default=100, ge=1, le=500),
              db: Session = Depends(get_db)):
    return service.movement_history(db, product_id=product_id, limit=limit)


@router.get("/reconciliation")
def reconciliation(db: Session = Depends(get_db)):
    return service.reconcile_inventory(db)


@router.post("/receipts", dependencies=[Depends(require_owner)])
def receive_stock(body: ReceiveStockIn, idempotency_key: str = Header(min_length=1, max_length=100),
                  db: Session = Depends(get_db)):
    if not body.owner_approved:
        from ...actions import Conflict
        raise Conflict("owner approval is required before receiving stock")
    return service.receive_stock(
        db, product_id=body.product_id, location_id=body.location_id, quantity=body.quantity,
        unit=body.unit, idempotency_key=idempotency_key, supplier_id=body.supplier_id,
        purchase_bill_line_id=body.purchase_bill_line_id, lot_number=body.supplier_lot_number,
        expiry_date=body.expiry_date, unit_cost=body.unit_cost_snapshot,
    )


@router.post("/transfers")
def transfer_stock(body: TransferStockIn,
                   idempotency_key: str = Header(min_length=1, max_length=100),
                   db: Session = Depends(get_db)):
    return service.transfer_stock(db, product_id=body.product_id,
        from_location_id=body.from_location_id, to_location_id=body.to_location_id,
        quantity=body.quantity, unit=body.unit, owner_approved=body.owner_approved,
        idempotency_key=idempotency_key)


@router.put("/products/{product_id}/reorder-threshold", dependencies=[Depends(require_owner)])
def set_reorder_threshold(product_id: UUID, body: ReorderThresholdIn,
                          idempotency_key: str = Header(min_length=1, max_length=100),
                          db: Session = Depends(get_db)):
    return service.set_reorder_threshold(db, product_id=product_id,
        minimum_quantity=body.minimum_quantity, owner_approved=body.owner_approved,
        idempotency_key=idempotency_key)
