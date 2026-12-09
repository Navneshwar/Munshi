from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...db import get_db
from . import service
from .schemas import ReminderCreate, ReminderUpdate, SnoozeReminder

router = APIRouter(prefix="/reminders", tags=["reminders"])


@router.get("")
def list_reminders(status: str = Query(default="active"), db: Session = Depends(get_db)):
    return service.list_reminders(db, status=status)


@router.post("", status_code=201)
def create_reminder(body: ReminderCreate, db: Session = Depends(get_db)):
    return service.create_reminder(db, **body.model_dump())


@router.get("/{reminder_id}/history")
def get_history(reminder_id: UUID, db: Session = Depends(get_db)):
    return service.reminder_history(db, reminder_id)


@router.patch("/{reminder_id}")
def update_reminder(reminder_id: UUID, body: ReminderUpdate, db: Session = Depends(get_db)):
    return service.update_reminder(reminder_id=reminder_id, db=db, **body.model_dump())


@router.post("/{reminder_id}/snooze")
def snooze_reminder(reminder_id: UUID, body: SnoozeReminder, db: Session = Depends(get_db)):
    return service.transition_reminder(reminder_id=reminder_id, db=db, action="snooze", **body.model_dump())


@router.post("/{reminder_id}/complete")
def complete_reminder(reminder_id: UUID, db: Session = Depends(get_db)):
    return service.transition_reminder(reminder_id=reminder_id, db=db, action="complete")


@router.post("/{reminder_id}/cancel")
def cancel_reminder(reminder_id: UUID, db: Session = Depends(get_db)):
    return service.transition_reminder(reminder_id=reminder_id, db=db, action="cancel")
