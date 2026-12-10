from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...db import get_db
from . import service

router = APIRouter(prefix="/products", tags=["product information"])


@router.get("/{product_id}/intelligence")
def product_information(product_id: UUID, days: int = Query(default=30, ge=1, le=366),
                        start: date | None = None, end: date | None = None, db: Session = Depends(get_db)):
    return service.product_information(db, product_id, days, start, end)
