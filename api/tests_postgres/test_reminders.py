from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.actions import Conflict, NotFound
from app.db import SessionLocal, get_db
from app.main import app
from app.modules.reminders import service


@pytest.fixture
def reminder_db():
    db = SessionLocal()
    shop_id = uuid4()
    with db.begin():
        db.execute(text("INSERT INTO shops(id,name) VALUES (:id,'Reminder test shop')"), {"id": shop_id})
    db.info["shop_id"] = shop_id
    try:
        yield db
    finally:
        db.close()


def test_reminder_create_reschedule_snooze_complete_and_history(reminder_db):
    db = reminder_db
    now = datetime.now(timezone.utc)
    reminder = service.create_reminder(db, reason="Call customer about anchor bolts",
        due_at=now + timedelta(hours=1), linked_entity_type=None, linked_entity_id=None)
    assert reminder["status"] == "pending"

    updated = service.update_reminder(db, reminder["id"], reason="Call customer about 8 mm bolts",
        due_at=now - timedelta(minutes=1))
    db.commit()
    assert updated["reason"].endswith("8 mm bolts")
    assert service.list_reminders(db, status="due")[0]["id"] == reminder["id"]
    db.commit()

    snoozed = service.transition_reminder(db, reminder["id"], action="snooze",
        snoozed_until=now + timedelta(days=1))
    db.commit()
    assert snoozed["status"] == "snoozed"
    assert service.list_reminders(db, status="due") == []
    db.commit()
    completed = service.transition_reminder(db, reminder["id"], action="complete")
    assert completed["status"] == "completed" and completed["completed_at"] is not None

    history = service.reminder_history(db, reminder["id"])
    assert [row["action"] for row in history] == ["created", "updated", "snooze", "complete"]
    assert db.execute(text("SELECT count(*) FROM audit_events WHERE shop_id=:shop AND entity_id=:id"),
                      {"shop": db.info["shop_id"], "id": reminder["id"]}).scalar_one() == 4
    db.commit()
    with pytest.raises(Conflict, match="only active reminders"):
        service.transition_reminder(db, reminder["id"], action="complete")
    db.rollback()


def test_reminder_reads_and_links_are_shop_scoped(reminder_db):
    db = reminder_db
    product_id = uuid4()
    db.execute(text("INSERT INTO products(id,shop_id,name,base_unit) VALUES(:id,:shop,'Test product','pcs')"),
               {"id": product_id, "shop": db.info["shop_id"]})
    db.commit()
    reminder = service.create_reminder(db, reason="Check stock delivery", due_at=datetime.now(timezone.utc),
        linked_entity_type="product", linked_entity_id=product_id)
    assert reminder["linked_entity_id"] == product_id

    db.info["shop_id"] = uuid4()
    assert service.list_reminders(db) == []
    with pytest.raises(NotFound, match="reminder not found"):
        service.reminder_history(db, reminder["id"])
    db.rollback()
    with pytest.raises(NotFound, match="linked record not found"):
        service.create_reminder(db, reason="Foreign product", due_at=datetime.now(timezone.utc),
            linked_entity_type="product", linked_entity_id=product_id)
    db.rollback()


def test_reminder_api_create_list_and_complete(reminder_db):
    db = reminder_db

    def override_db():
        try:
            yield db
        finally:
            db.rollback()

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_db
    try:
        client = TestClient(app)
        due_at = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        created = client.post("/api/reminders", json={"reason": "Call supplier", "due_at": due_at})
        assert created.status_code == 201, created.text
        reminder_id = created.json()["id"]
        rows = client.get("/api/reminders?status=upcoming")
        assert rows.status_code == 200 and rows.json()[0]["id"] == reminder_id
        completed = client.post(f"/api/reminders/{reminder_id}/complete")
        assert completed.status_code == 200 and completed.json()["status"] == "completed"
        assert len(client.get(f"/api/reminders/{reminder_id}/history").json()) == 2
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
