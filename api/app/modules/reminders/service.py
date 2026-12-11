import json
import uuid
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ...actions import Conflict, NotFound

LINKED_TABLES = {
    "product": "products",
    "customer": "customers",
    "supplier": "suppliers",
    "customer_request": "customer_requests",
    "sales_bill": "sales_bills",
    "purchase_bill": "purchase_bills",
    "price_proposal": "price_proposals",
}


def _shop(db: Session) -> UUID:
    shop_id = db.info.get("shop_id")
    if shop_id is None:
        raise Conflict("shop context is required")
    return shop_id


def list_reminders(db: Session, *, status: str = "active") -> list[dict]:
    if status not in {"active", "pending", "snoozed", "completed", "cancelled", "due", "upcoming", "all"}:
        raise ValueError("invalid reminder status filter")
    predicate = {
        "active": "status IN ('pending','snoozed')",
        "due": "(status='pending' AND due_at<=now()) OR (status='snoozed' AND snoozed_until<=now())",
        "upcoming": "(status='pending' AND due_at>now()) OR (status='snoozed' AND snoozed_until>now())",
    }.get(status, "(:status='all' OR status=:status)")
    rows = db.execute(text(f"""SELECT id,linked_entity_type,linked_entity_id,reason,due_at,status,
        snoozed_until,completed_at,created_at FROM reminders
        WHERE shop_id=:shop AND ({predicate})
        ORDER BY CASE WHEN status='snoozed' THEN snoozed_until ELSE due_at END,id"""),
        {"shop": _shop(db), "status": status}).mappings().all()
    now = datetime.now(timezone.utc)
    return [{**dict(row), "is_due": (row["status"] == "pending" and row["due_at"] <= now)
             or (row["status"] == "snoozed" and row["snoozed_until"] <= now)}
            for row in rows]


def create_reminder(db: Session, *, reason: str, due_at: datetime,
                    linked_entity_type: str | None, linked_entity_id: UUID | None) -> dict:
    shop = _shop(db)
    if (linked_entity_type is None) != (linked_entity_id is None):
        raise ValueError("linked entity type and ID must be provided together")
    if linked_entity_type is not None and linked_entity_type not in LINKED_TABLES:
        raise ValueError("unsupported linked entity type")
    with db.begin():
        if linked_entity_id is not None:
            table = LINKED_TABLES[linked_entity_type]
            exists = db.execute(text(f"SELECT 1 FROM {table} WHERE shop_id=:shop AND id=:id"),
                                {"shop": shop, "id": linked_entity_id}).scalar_one_or_none()
            if not exists:
                raise NotFound("linked record not found in this shop")
        reminder_id = uuid.uuid4()
        row = db.execute(text("""INSERT INTO reminders
            (id,shop_id,linked_entity_type,linked_entity_id,reason,due_at,status)
            VALUES(:id,:shop,:type,:entity,:reason,:due,'pending')
            RETURNING id,linked_entity_type,linked_entity_id,reason,due_at,status,snoozed_until,completed_at,created_at"""),
            {"id": reminder_id, "shop": shop, "type": linked_entity_type,
             "entity": linked_entity_id, "reason": reason.strip(), "due": due_at}).mappings().one()
        _record_change(db, shop, reminder_id, "created", None, row)
        _audit(db, shop, reminder_id, "reminder.created", "Reminder created")
    return dict(row)


def update_reminder(db: Session, reminder_id: UUID, *, reason: str | None,
                    due_at: datetime | None) -> dict:
    if reason is None and due_at is None:
        raise ValueError("provide a reason or due_at to update")
    if reason is not None and not reason.strip():
        raise ValueError("reminder reason cannot be blank")
    shop = _shop(db)
    with db.begin():
        before = _get_locked(db, shop, reminder_id)
        if before["status"] not in {"pending", "snoozed"}:
            raise Conflict("only active reminders can be changed")
        after = db.execute(text("""UPDATE reminders SET reason=:reason,due_at=:due,
            status=CASE WHEN :due_changed THEN 'pending' ELSE status END,
            snoozed_until=CASE WHEN :due_changed THEN NULL ELSE snoozed_until END
            WHERE shop_id=:shop AND id=:id
            RETURNING id,linked_entity_type,linked_entity_id,reason,due_at,status,snoozed_until,completed_at,created_at"""),
            {"reason": reason.strip() if reason is not None else before["reason"],
             "due": due_at if due_at is not None else before["due_at"],
             "due_changed": due_at is not None, "shop": shop, "id": reminder_id}).mappings().one()
        _record_change(db, shop, reminder_id, "updated", before, after)
        _audit(db, shop, reminder_id, "reminder.updated", "Reminder updated", before, after)
    return dict(after)


def transition_reminder(db: Session, reminder_id: UUID, *, action: str,
                        snoozed_until: datetime | None = None) -> dict:
    if action not in {"snooze", "complete", "cancel"}:
        raise ValueError("unsupported reminder action")
    shop = _shop(db)
    now = datetime.now(timezone.utc)
    if action == "snooze" and (snoozed_until is None or snoozed_until <= now):
        raise ValueError("snoozed_until must be a future time")
    with db.begin():
        before = _get_locked(db, shop, reminder_id)
        if before["status"] not in {"pending", "snoozed"}:
            raise Conflict("only active reminders can be completed, snoozed, or cancelled")
        if action == "snooze":
            status, snooze, completed = "snoozed", snoozed_until, None
        elif action == "complete":
            status, snooze, completed = "completed", None, now
        else:
            status, snooze, completed = "cancelled", None, None
        after = db.execute(text("""UPDATE reminders SET status=:status,snoozed_until=:snooze,
            completed_at=:completed WHERE shop_id=:shop AND id=:id
            RETURNING id,linked_entity_type,linked_entity_id,reason,due_at,status,snoozed_until,completed_at,created_at"""),
            {"status": status, "snooze": snooze, "completed": completed,
             "shop": shop, "id": reminder_id}).mappings().one()
        _record_change(db, shop, reminder_id, action, before, after)
        event = {"snooze": "reminder.snoozed", "complete": "reminder.completed", "cancel": "reminder.cancelled"}[action]
        _audit(db, shop, reminder_id, event, f"Reminder {event.rsplit('.', 1)[-1]}", before, after)
    return dict(after)


def reminder_history(db: Session, reminder_id: UUID) -> list[dict]:
    shop = _shop(db)
    rows = db.execute(text("""SELECT h.id,h.action,h.previous_state,h.new_state,h.actor_id,h.created_at
        FROM reminder_history h JOIN reminders r ON r.id=h.reminder_id
        WHERE h.shop_id=:shop AND r.shop_id=:shop AND h.reminder_id=:id ORDER BY h.created_at,h.id"""),
        {"shop": shop, "id": reminder_id}).mappings().all()
    if not rows:
        _get(db, shop, reminder_id)
    return [dict(row) for row in rows]


def _get(db: Session, shop: UUID, reminder_id: UUID) -> dict:
    row = db.execute(text("SELECT * FROM reminders WHERE shop_id=:shop AND id=:id"),
                     {"shop": shop, "id": reminder_id}).mappings().first()
    if not row:
        raise NotFound("reminder not found")
    return dict(row)


def _get_locked(db: Session, shop: UUID, reminder_id: UUID) -> dict:
    row = db.execute(text("""SELECT id,linked_entity_type,linked_entity_id,reason,due_at,status,
        snoozed_until,completed_at,created_at FROM reminders WHERE shop_id=:shop AND id=:id FOR UPDATE"""),
        {"shop": shop, "id": reminder_id}).mappings().first()
    if not row:
        raise NotFound("reminder not found")
    return dict(row)


def _record_change(db: Session, shop: UUID, reminder_id: UUID, action: str,
                   previous: dict | None, current: dict) -> None:
    db.execute(text("""INSERT INTO reminder_history
        (id,shop_id,reminder_id,action,previous_state,new_state,actor_id)
        VALUES(:id,:shop,:reminder,:action,CAST(:previous AS jsonb),CAST(:current AS jsonb),:actor)"""),
        {"id": uuid.uuid4(), "shop": shop, "reminder": reminder_id, "action": action,
         "actor": db.info.get("user_id"),
         "previous": json.dumps(previous, default=str) if previous is not None else None,
         "current": json.dumps(current, default=str)})


def _audit(db: Session, shop: UUID, reminder_id: UUID, event: str, description: str,
           before: dict | None = None, after: dict | None = None) -> None:
    db.execute(text("""INSERT INTO audit_events
        (id,shop_id,actor_id,event_type,entity_type,entity_id,description,before_state,after_state)
        VALUES(:id,:shop,:actor,:event,'reminder',:entity,:description,CAST(:before AS jsonb),CAST(:after AS jsonb))"""),
        {"id": uuid.uuid4(), "shop": shop, "event": event, "entity": reminder_id,
         "actor": db.info.get("user_id"),
         "description": description,
         "before": json.dumps(before, default=str) if before is not None else None,
         "after": json.dumps(after, default=str) if after is not None else None})
