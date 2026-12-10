from decimal import Decimal

from pydantic import BaseModel, Field


class SupplierProductIn(BaseModel):
    product_id: int
    supplier_product_name: str | None = Field(default=None, max_length=200)
    supplier_product_code: str | None = Field(default=None, max_length=100)
    quoted_price: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    moq: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=3)
    lead_time_days: int | None = Field(default=None, ge=0)
    availability_status: str | None = Field(default=None, max_length=40)


class QuoteIn(BaseModel):
    price: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    unit: str = Field(min_length=1, max_length=40)
    source_type: str = Field(default="manual", max_length=40)
    source_ref: str | None = Field(default=None, max_length=500)
