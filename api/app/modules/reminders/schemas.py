from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ReminderCreate(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
    due_at: datetime
    linked_entity_type: Literal["product", "customer", "supplier", "customer_request", "sales_bill", "purchase_bill", "price_proposal"] | None = None
    linked_entity_id: UUID | None = None

    @field_validator("reason")
    @classmethod
    def reason_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("reminder reason cannot be blank")
        return value.strip()

    @field_validator("due_at")
    @classmethod
    def due_time_needs_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("due_at must include a timezone")
        return value

    @field_validator("linked_entity_id")
    @classmethod
    def entity_type_required(cls, value: UUID | None, info):
        if (value is None) != (info.data.get("linked_entity_type") is None):
            raise ValueError("linked_entity_type and linked_entity_id must be provided together")
        return value


class ReminderUpdate(BaseModel):
    reason: str | None = Field(default=None, min_length=1, max_length=500)
    due_at: datetime | None = None

    @field_validator("due_at")
    @classmethod
    def due_time_needs_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("due_at must include a timezone")
        return value


class SnoozeReminder(BaseModel):
    snoozed_until: datetime

    @field_validator("snoozed_until")
    @classmethod
    def snooze_time_needs_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("snoozed_until must include a timezone")
        return value
