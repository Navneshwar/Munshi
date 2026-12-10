from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...db import get_db
from . import service

router = APIRouter(tags=["business analytics"])


@router.get("/sales-insights")
def sales_insights(days: int = Query(default=7, ge=1, le=366), start: date | None = None,
                   end: date | None = None, db: Session = Depends(get_db)):
    return service.sales_insights(db, days, start, end)


@router.get("/monthly-report")
def monthly_report(year: int = Query(ge=2000, le=2100), month: int = Query(ge=1, le=12),
                   db: Session = Depends(get_db)):
    return service.monthly_report(db, year, month)
