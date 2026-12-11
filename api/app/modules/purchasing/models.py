from datetime import date, datetime, timezone

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column

from ...db import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PurchaseBill(Base):
    __tablename__ = "purchase_bills"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'posted', 'cancelled', 'reversed')", name="purchase_bill_status_valid"),
        CheckConstraint("subtotal >= 0 AND discount_total >= 0 AND tax_total >= 0 AND grand_total >= 0",
                        name="purchase_bill_totals_nonnegative"),
        CheckConstraint("due_date IS NULL OR due_date >= bill_date", name="purchase_bill_due_date_valid"),
        Index("uq_purchase_bill_supplier_number", "supplier_id", "bill_number", unique=True,
              postgresql_where=text("bill_number IS NOT NULL"),
              sqlite_where=text("bill_number IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    bill_number: Mapped[str | None] = mapped_column(String(100))
    bill_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    currency_code: Mapped[str] = mapped_column(String(3), default="INR")
    subtotal: Mapped[float] = mapped_column(Numeric(14, 2))
    discount_total: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    tax_total: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    grand_total: Mapped[float] = mapped_column(Numeric(14, 2))
    payment_terms_snapshot: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    source_document_ref: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class PurchaseBillLine(Base):
    __tablename__ = "purchase_bill_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0 AND received_quantity >= 0 AND received_quantity <= quantity",
                        name="purchase_line_quantities_valid"),
        CheckConstraint("unit_cost >= 0 AND discount >= 0 AND tax >= 0 AND line_total >= 0",
                        name="purchase_line_amounts_nonnegative"),
        Index("ix_purchase_bill_lines_bill", "purchase_bill_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_bill_id: Mapped[int] = mapped_column(ForeignKey("purchase_bills.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    supplier_product_id: Mapped[int | None] = mapped_column(ForeignKey("supplier_products.id"))
    description_snapshot: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[float] = mapped_column(Numeric(14, 3))
    unit: Mapped[str] = mapped_column(String(40))
    unit_cost: Mapped[float] = mapped_column(Numeric(14, 4))
    discount: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    tax: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    tax_rate_snapshot: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    line_total: Mapped[float] = mapped_column(Numeric(14, 2))
    received_quantity: Mapped[float] = mapped_column(Numeric(14, 3), default=0)


class PurchaseAdjustment(Base):
    __tablename__ = "purchase_adjustments"
    __table_args__ = (
        CheckConstraint("direction IN ('increase', 'decrease')", name="purchase_adjustment_direction_valid"),
        CheckConstraint("status IN ('draft', 'posted', 'reversed')", name="purchase_adjustment_status_valid"),
        CheckConstraint("amount > 0", name="purchase_adjustment_amount_positive"),
        Index("ix_purchase_adjustments_bill", "purchase_bill_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_bill_id: Mapped[int] = mapped_column(ForeignKey("purchase_bills.id"))
    adjustment_type: Mapped[str] = mapped_column(String(40))
    direction: Mapped[str] = mapped_column(String(20))
    amount: Mapped[float] = mapped_column(Numeric(14, 2))
    reason: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)