from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from uuid import UUID

from ...auth_api import require_owner
from ...db import get_db
from . import service
from .schemas import PurchaseCreateIn

router = APIRouter(prefix="/purchases", tags=["purchasing"])


@router.get("")
def purchases(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    return service.list_bills(db, limit)


@router.post("")
def create_purchase(body: PurchaseCreateIn, db: Session = Depends(get_db)):
    return service.create(db, body.model_dump())


@router.get("/{bill_id}")
def purchase_detail(bill_id: UUID | int, db: Session = Depends(get_db)):
    return service.get_bill(db, bill_id)


@router.post("/{bill_id}/post", dependencies=[Depends(require_owner)])
def post_purchase(bill_id: UUID | int, owner_approved: bool = Query(default=False),
                  payment_method: str | None = Query(default=None, min_length=1, max_length=40), db: Session = Depends(get_db)):
    if not owner_approved:
        from ...actions import Conflict
        raise Conflict("owner approval is required before posting a purchase")
    return service.post(db, bill_id, payment_method=payment_method)


@router.post("/{bill_id}/cancel", dependencies=[Depends(require_owner)])
def cancel_purchase(bill_id: UUID | int, owner_approved: bool = Query(default=False), db: Session = Depends(get_db)):
    if not owner_approved:
        from ...actions import Conflict
        raise Conflict("owner approval is required before cancelling a purchase")
    return service.cancel_draft(db, bill_id)
