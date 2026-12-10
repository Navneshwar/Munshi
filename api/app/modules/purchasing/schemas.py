from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class PurchaseLineIn(BaseModel):
    product_id: UUID | int
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit_cost: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    unit: str = Field(min_length=1, max_length=40)
    description: str | None = Field(default=None, max_length=500)
    discount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    tax: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    tax_percent: Decimal | None = Field(default=None, ge=0, le=100)


class PurchaseCreateIn(BaseModel):
    supplier_id: UUID | int
    bill_number: str | None = Field(default=None, max_length=100)
    bill_date: date
    due_date: date | None = None
    payment_terms_snapshot: str | None = Field(default=None, max_length=500)
    lines: list[PurchaseLineIn] = Field(min_length=1, max_length=100)
