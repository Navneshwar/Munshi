from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from zoneinfo import ZoneInfo

from ...auth_api import require_owner
from ...db import get_db
from . import service

router = APIRouter(prefix="/finance", tags=["finance"])


class OpeningCapitalIn(BaseModel):
    amount: Decimal = Field(ge=0, decimal_places=2)
    occurred_at: datetime

    @field_validator("occurred_at")
    @classmethod
    def timezone_required(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurred_at must include a timezone")
        return value


class CapitalEntryIn(BaseModel):
    entry_type: Literal["contribution", "withdrawal", "expense"]
    amount: Decimal = Field(gt=0, decimal_places=2)
    reason: str = Field(min_length=1, max_length=500)
    category: str | None = Field(default=None, max_length=80)
    occurred_at: datetime

    @field_validator("reason")
    @classmethod
    def reason_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("reason cannot be blank")
        return value.strip()

    @field_validator("occurred_at")
    @classmethod
    def timezone_required(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurred_at must include a timezone")
        return value


@router.get("/summary")
def finance_summary(year: int | None = Query(default=None, ge=2000, le=2100),
                    month: int | None = Query(default=None, ge=1, le=12),
                    all_time: bool = Query(default=False), db: Session = Depends(get_db)):
    current = datetime.now(ZoneInfo("Asia/Kolkata"))
    return service.summary(db, year or current.year, month or current.month, all_time)


@router.get("/ledger")
def finance_ledger(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    return service.ledger(db, limit)


@router.post("/opening-capital", dependencies=[Depends(require_owner)])
def set_opening_capital(body: OpeningCapitalIn, db: Session = Depends(get_db)):
    return service.set_opening(db, body.amount, body.occurred_at)


@router.post("/entries", dependencies=[Depends(require_owner)])
def add_capital_entry(body: CapitalEntryIn, db: Session = Depends(get_db)):
    return service.add_entry(db, **body.model_dump())
