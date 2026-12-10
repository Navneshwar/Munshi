from decimal import Decimal

from pydantic import BaseModel, Field


class ProductAliasIn(BaseModel):
    alias: str = Field(min_length=1, max_length=300)
    language: str | None = Field(default=None, max_length=20)


class ProductCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    size: str | None = Field(default=None, max_length=100)
    size_value: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=4)
    size_unit: str | None = Field(default=None, max_length=40)
    base_unit: str = Field(default="pcs", min_length=1, max_length=40)
    brand: str | None = Field(default=None, max_length=100)
    manufacturer_name: str | None = Field(default=None, max_length=200)
    variant: str | None = Field(default=None, max_length=200)
    product_code: str | None = Field(default=None, max_length=100)
    category_id: int | None = None
    description: str | None = Field(default=None, max_length=2000)
    current_selling_price: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    reorder_level: int = Field(default=0, ge=0)
    supplier_id: int | None = None
    aliases: list[ProductAliasIn] = Field(default_factory=list, max_length=100)


class ProductUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    size: str | None = Field(default=None, max_length=100)
    size_value: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=4)
    size_unit: str | None = Field(default=None, max_length=40)
    base_unit: str | None = Field(default=None, min_length=1, max_length=40)
    brand: str | None = Field(default=None, max_length=100)
    manufacturer_name: str | None = Field(default=None, max_length=200)
    variant: str | None = Field(default=None, max_length=200)
    product_code: str | None = Field(default=None, max_length=100)
    category_id: int | None = None
    description: str | None = Field(default=None, max_length=2000)
    current_selling_price: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    aliases: list[ProductAliasIn] | None = Field(default=None, max_length=100)
    reorder_level: int | None = Field(default=None, ge=0)
    supplier_id: int | None = None
    status: str | None = Field(default=None, pattern="^(active|inactive|archived)$")


class CategoryCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    parent_id: int | None = None


class PriceChangeIn(BaseModel):
    price: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
