from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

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
def purchase_detail(bill_id: int, db: Session = Depends(get_db)):
    return service.get_bill(db, bill_id)


@router.post("/{bill_id}/post")
def post_purchase(bill_id: int, db: Session = Depends(get_db)):
    return service.post(db, bill_id)
