from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ...db import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SupplierProduct(Base):
    __tablename__ = "supplier_products"
    __table_args__ = (
        UniqueConstraint("supplier_id", "product_id", name="uq_supplier_products_supplier_product"),
        CheckConstraint("quoted_price IS NULL OR quoted_price >= 0", name="supplier_product_price_nonnegative"),
        CheckConstraint("moq IS NULL OR moq > 0", name="supplier_product_moq_positive"),
        CheckConstraint("lead_time_days IS NULL OR lead_time_days >= 0", name="supplier_product_lead_time_nonnegative"),
        Index("ix_supplier_products_product", "product_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    supplier_product_name: Mapped[str | None] = mapped_column(String(200))
    supplier_product_code: Mapped[str | None] = mapped_column(String(100))
    quoted_price: Mapped[float | None] = mapped_column(Numeric(14, 2))
    currency_code: Mapped[str] = mapped_column(String(3), default="INR")
    moq: Mapped[float | None] = mapped_column(Numeric(14, 3))
    lead_time_days: Mapped[int | None]
    availability_status: Mapped[str | None] = mapped_column(String(40))
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class SupplierProductPriceHistory(Base):
    __tablename__ = "supplier_product_price_history"
    __table_args__ = (
        CheckConstraint("price >= 0", name="supplier_quote_price_nonnegative"),
        Index("ix_supplier_quote_history_mapping_observed", "supplier_product_id", "observed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_product_id: Mapped[int] = mapped_column(ForeignKey("supplier_products.id"))
    price: Mapped[float] = mapped_column(Numeric(14, 2))
    unit: Mapped[str] = mapped_column(String(40))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_type: Mapped[str] = mapped_column(String(40))
    source_ref: Mapped[str | None] = mapped_column(String(500))
    verification_status: Mapped[str] = mapped_column(String(30), default="unverified")
