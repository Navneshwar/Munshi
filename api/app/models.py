from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, ForeignKey, String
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
