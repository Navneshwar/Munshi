from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal, get_db
from app.main import app
from app.modules.audit import service


@pytest.fixture
def audit_db():
    db = SessionLocal()
    shop_id, other_shop = uuid4(), uuid4()
    with db.begin():
        db.execute(text("INSERT INTO shops(id,name) VALUES(:id,'Audit test shop'),(:other,'Other audit shop')"),
                   {"id": shop_id, "other": other_shop})
        db.execute(text("""INSERT INTO audit_events(shop_id,event_type,entity_type,entity_id,description)
            VALUES(:shop,'inventory.received','product',:entity,'Received PVC pipe stock'),
                  (:shop,'sales_bill.posted','sales_bill',:other_entity,'Posted sale'),
                  (:other,'inventory.received','product',:entity,'Other shop activity')"""),
                   {"shop": shop_id, "other": other_shop, "entity": uuid4(), "other_entity": uuid4()})
    db.info["shop_id"] = shop_id
    try:
        yield db
    finally:
        db.close()


def test_audit_search_filters_and_paginates_within_shop(audit_db):
    db = audit_db
    result = service.search_events(db, query="PVC", limit=1)
    assert result["total"] == 1 and result["items"][0]["event_type"] == "inventory.received"
    page = service.search_events(db, limit=1)
    assert page["total"] == 2 and len(page["items"]) == 1
    assert service.search_events(db, event_type="sales_bill.posted")["total"] == 1


def test_audit_log_api_is_read_only_and_shop_scoped(audit_db):
    db = audit_db

    def override_db():
        try:
            yield db
        finally:
            db.rollback()

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_db
    try:
        response = TestClient(app).get("/api/logs?q=PVC")
        assert response.status_code == 200
        assert response.json()["total"] == 1
        assert response.json()["items"][0]["description"] == "Received PVC pipe stock"
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
