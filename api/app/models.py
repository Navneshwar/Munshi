from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, now


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    whatsapp: Mapped[str]  # E.164 digits, no "+"


class Item(Base):
    __tablename__ = "items"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    size: Mapped[str | None]
    unit: Mapped[str] = mapped_column(default="pcs")
    brand: Mapped[str | None]
    price_inr: Mapped[int | None]
    reorder_level: Mapped[int] = mapped_column(default=0)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"))

    supplier: Mapped[Supplier | None] = relationship()
    aliases: Mapped[list["ItemAlias"]] = relationship(cascade="all, delete-orphan")

    @property
    def label(self) -> str:
        return f"{self.name} {self.size}" if self.size else self.name


class ItemAlias(Base):
    __tablename__ = "item_aliases"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    alias: Mapped[str]  # lowercase


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (CheckConstraint("qty >= 0", name="qty_not_negative"),)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), primary_key=True)
    location: Mapped[str] = mapped_column(String, primary_key=True)  # showcase | godown
    qty: Mapped[int] = mapped_column(default=0)


class StockMovement(Base):
    __tablename__ = "stock_movements"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    from_location: Mapped[str | None]
    to_location: Mapped[str | None]
    qty: Mapped[int]
    reason: Mapped[str]  # move | shortage | receive | adjust
    created_at: Mapped[datetime] = mapped_column(default=now)


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    phone: Mapped[str | None]  # only with consent


class CustomerRequest(Base):
    __tablename__ = "customer_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id"))
    item_text: Mapped[str]
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    count: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(default="waiting")  # waiting | arrived | called | undone
    created_at: Mapped[datetime] = mapped_column(default=now)
    arrived_at: Mapped[datetime | None]
    called_at: Mapped[datetime | None]

    item: Mapped[Item | None] = relationship()
    customer: Mapped[Customer | None] = relationship()
    history: Mapped[list["CustomerRequestHistory"]] = relationship(
        cascade="all, delete-orphan", order_by="CustomerRequestHistory.created_at"
    )


class CustomerRequestHistory(Base):
    __tablename__ = "customer_request_history"
    __table_args__ = (Index("ix_request_history_request_created", "request_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("customer_requests.id"))
    from_status: Mapped[str | None] = mapped_column(String, nullable=True)
    to_status: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Proposal(Base):
    __tablename__ = "proposals"
    id: Mapped[int] = mapped_column(primary_key=True)
    action: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(default="awaiting_confirmation")  # | committed | cancelled
    created_at: Mapped[datetime] = mapped_column(default=now)
    expires_at: Mapped[datetime]


class Operation(Base):
    __tablename__ = "operations"
    idempotency_key: Mapped[str] = mapped_column(primary_key=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey("proposals.id"))
    result: Mapped[dict] = mapped_column(JSON)


class Bill(Base):
    __tablename__ = "bills"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_bills_idempotency_key"),
        CheckConstraint("total_inr >= 0", name="bill_total_not_negative"),
        CheckConstraint("status IN ('draft', 'completed')", name="bill_status_valid"),
        Index("ix_bills_status_completed", "status", "completed_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String, default="draft")  # draft | completed
    total_inr: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=now)
    completed_at: Mapped[datetime | None]
    customer: Mapped[Customer | None] = relationship()
    lines: Mapped[list["BillLine"]] = relationship(cascade="all, delete-orphan", order_by="BillLine.id")


class BillLine(Base):
    __tablename__ = "bill_lines"
    __table_args__ = (
        CheckConstraint("qty > 0", name="bill_line_qty_positive"),
        CheckConstraint("unit_price_inr >= 0", name="bill_line_price_not_negative"),
        CheckConstraint("amount_inr >= 0", name="bill_line_amount_not_negative"),
        Index("ix_bill_lines_bill", "bill_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    bill_id: Mapped[int] = mapped_column(ForeignKey("bills.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    item_name: Mapped[str] = mapped_column(String)
    item_size: Mapped[str | None] = mapped_column(String, nullable=True)
    unit: Mapped[str] = mapped_column(String)
    qty: Mapped[int]
    unit_price_inr: Mapped[int]
    amount_inr: Mapped[int]


class ShopSettings(Base):
    __tablename__ = "shop_settings"
    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    shop_name: Mapped[str] = mapped_column(String, default="")
    phone: Mapped[str] = mapped_column(String, default="")
    address: Mapped[str] = mapped_column(String, default="")
    language: Mapped[str] = mapped_column(String, default="Tamil")
    units: Mapped[dict] = mapped_column(JSON, default=dict)
