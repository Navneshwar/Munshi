from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from ...db import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class CustomerCreditPolicy(Base):
    __tablename__ = "customer_credit_policies"
    __table_args__ = (
        CheckConstraint("policy_type IN ('none', 'weekly', 'monthly')", name="customer_credit_policy_type_valid"),
        CheckConstraint("limit_amount >= 0", name="customer_credit_limit_nonnegative"),
        CheckConstraint("effective_to IS NULL OR effective_to > effective_from", name="customer_credit_dates_valid"),
        Index("ix_customer_credit_policies_customer_effective", "customer_id", "effective_from"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    policy_type: Mapped[str] = mapped_column(String(20))
    limit_amount: Mapped[float] = mapped_column(Numeric(14, 2))
    period_timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CustomerInteraction(Base):
    __tablename__ = "customer_interactions"
    __table_args__ = (Index("ix_customer_interactions_customer_created", "customer_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    interaction_type: Mapped[str] = mapped_column(String(40))
    channel: Mapped[str | None] = mapped_column(String(40))
    summary: Mapped[str] = mapped_column(String(2000))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
