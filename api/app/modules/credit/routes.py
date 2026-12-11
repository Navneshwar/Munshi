from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...auth_api import require_owner
from ...db import get_db
from . import service

router = APIRouter(prefix="/credit", tags=["credit"])


class CreditPolicyIn(BaseModel):
    policy_type: str
    limit_amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    period_timezone: str = Field(default="Asia/Kolkata", min_length=1, max_length=80)
    owner_approved: bool


@router.get("/customers/{customer_id}")
def customer_credit(customer_id: UUID, db: Session = Depends(get_db)):
    return service.customer_credit(db, customer_id)


@router.put("/customers/{customer_id}/policy", dependencies=[Depends(require_owner)])
def set_customer_policy(customer_id: UUID, body: CreditPolicyIn,
                        idempotency_key: str = Header(min_length=1, max_length=100),
                        db: Session = Depends(get_db)):
    return service.set_policy(db, customer_id=customer_id, **body.model_dump(),
                              idempotency_key=idempotency_key)
