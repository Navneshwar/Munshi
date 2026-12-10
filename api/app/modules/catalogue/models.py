from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ...db import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'inactive')", name="category_status_valid"),
        Index("ix_categories_parent_name", "parent_id", "name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    name: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(20), default="active", server_default=text("'active'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    parent: Mapped["Category | None"] = relationship(remote_side="Category.id")


class ProductPriceHistory(Base):
    __tablename__ = "product_price_history"
    __table_args__ = (
        CheckConstraint("new_price >= 0", name="product_new_price_nonnegative"),
        CheckConstraint("old_price IS NULL OR old_price >= 0", name="product_old_price_nonnegative"),
        Index("ix_product_price_history_product_effective", "product_id", "effective_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    old_price: Mapped[float | None] = mapped_column(Numeric(14, 2))
    new_price: Mapped[float] = mapped_column(Numeric(14, 2))
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    source: Mapped[str | None] = mapped_column(String(40))
