from sqlalchemy import select
from sqlalchemy.orm import Session

from app import actions, briefing, management, sample_data
from app.db import Base
from app.models import Bill, Customer, CustomerRequest, Inventory, Item, StockMovement


def _item(db: Session, label: str) -> Item:
    return db.scalar(select(Item).where(Item.name + " " + Item.size == label))


def test_attention_separates_showcase_restock_from_supplier_reorder(db):
    elbow = _item(db, "CPVC elbow 1/2 inch")
    rows = {row["id"]: row for row in management.inventory_rows(db, attention=True)}
    row = rows[elbow.id]
    assert row["showcase_restock"] is True
    assert row["supplier_reorder"] is False
    assert row["recommended_action"] == "bring_from_godown"

    elbow.reorder_level = 20
    db.get(Inventory, (elbow.id, "showcase")).qty = 1
    db.get(Inventory, (elbow.id, "godown")).qty = 2
    db.commit()
    row = next(r for r in management.inventory_rows(db, attention=True) if r["id"] == elbow.id)
    assert row["total"] == 3 and row["low"] is True
    assert row["showcase_restock"] and row["supplier_reorder"]
    assert row["recommended_action"] == "both"


def test_bill_completion_is_atomic_showcase_only_and_idempotent(db):
    product = _item(db, "CPVC pipe 3/4 inch")
    before = briefing.balances(db, product.id)
    bill = management.create_bill(db, {
        "idempotency_key": "bill-snapshot-1", "customer_id": None,
        "lines": [{"item_id": product.id, "qty": 2}],
    })
    retry = management.create_bill(db, {
        "idempotency_key": "bill-snapshot-1", "customer_id": None,
        "lines": [{"item_id": product.id, "qty": 2}],
    })
    assert retry["id"] == bill["id"]
    product.price_inr = 999
    db.commit()
    completed = management.complete_bill(db, bill["id"])
    assert completed["status"] == "completed"
    assert completed["total_inr"] == 320
    assert completed["lines"][0]["unit_price_inr"] == 160
    assert management.complete_bill(db, bill["id"]) == completed
    after = briefing.balances(db, product.id)
    assert after == {"showcase": before["showcase"] - 2, "godown": before["godown"], "total": before["total"] - 2}
    assert len(db.scalars(select(StockMovement).where(StockMovement.reason == "sale")).all()) == 1


def test_insufficient_showcase_stock_leaves_bill_and_inventory_unchanged(db):
    product = _item(db, "GI clamp 1 inch")
    before = briefing.balances(db, product.id)
    bill = management.create_bill(db, {
        "idempotency_key": "bill-short-showcase", "customer_id": None,
        "lines": [{"item_id": product.id, "qty": 1}],
    })
    try:
        management.complete_bill(db, bill["id"])
    except actions.Conflict as exc:
        assert "showcase" in str(exc).lower() and "godown" in str(exc).lower()
    else:
        raise AssertionError("expected insufficient showcase stock conflict")
    db.refresh(db.get(Bill, bill["id"]))
    assert db.get(Bill, bill["id"]).status == "draft"
    assert briefing.balances(db, product.id) == before
    assert not db.scalars(select(StockMovement).where(StockMovement.reason == "sale")).all()


def test_voice_sale_uses_preview_confirmation_and_idempotent_billing(db):
    product = _item(db, "CPVC pipe 3/4 inch")
    before = briefing.balances(db, product.id)
    preview = actions.interpret(db, "Sold 2 CPVC pipe 3/4 inch")
    assert preview["intent"] == "sale" and preview["confirmation_required"] is True
    assert preview["proposal"]["amount_inr"] == 320
    completed = actions.confirm(db, preview["proposal"]["id"], "talk-sale-confirm")
    assert completed["bill"]["status"] == "completed"
    assert actions.confirm(db, preview["proposal"]["id"], "talk-sale-retry") == completed
    after = briefing.balances(db, product.id)
    assert after == {"showcase": before["showcase"] - 2, "godown": before["godown"], "total": before["total"] - 2}


def test_voice_sale_parser_accepts_tanglish_and_tamil_script(db):
    for utterance in ("Vithen 2 CPVC pipe 3/4 inch", "2 CPVC pipe 3/4 inch விற்றேன்"):
        preview = actions.interpret(db, utterance)
        assert preview["intent"] == "sale"
        assert preview["proposal"]["qty"] == 2
        actions.cancel(db, preview["proposal"]["id"])


def test_voice_sale_clarifies_a_missing_product_across_turns(db):
    question = actions.interpret(db, "Sold 2")
    assert question["reply_en"].startswith("I didn't hear")
    preview = actions.interpret(db, "CPVC pipe 3/4 inch")
    assert preview["intent"] == "sale"
    assert preview["proposal"]["qty"] == 2
    actions.cancel(db, preview["proposal"]["id"])


def test_voice_add_item_requires_confirmation(db):
    preview = actions.interpret(db, "Add new item workshop filter")
    assert preview["intent"] == "add_item" and preview["confirmation_required"] is True
    item = actions.confirm(db, preview["proposal"]["id"], "talk-add-item")["item"]
    assert item["label"] == "workshop filter"
    assert item["price_inr"] is None and item["showcase"] == item["godown"] == 0


def test_voice_customer_and_supplier_creation_requires_confirmation(db):
    customer = actions.interpret(db, "Add customer Vasan phone 9876543210")
    assert customer["intent"] == "add_customer" and customer["confirmation_required"] is True
    saved_customer = actions.confirm(db, customer["proposal"]["id"], "talk-customer-create")["contact"]
    assert saved_customer == {"id": saved_customer["id"], "name": "Vasan", "phone": "9876543210"}

    supplier = actions.interpret(db, "Pudhu supplier Gopal whatsapp 919876543210")
    assert supplier["intent"] == "add_supplier" and supplier["confirmation_required"] is True
    saved_supplier = actions.confirm(db, supplier["proposal"]["id"], "talk-supplier-create")["contact"]
    assert saved_supplier["name"] == "Gopal" and saved_supplier["whatsapp"] == "919876543210"


def test_management_services_contacts_requests_settings_and_billing(db):
    item = _item(db, "CPVC pipe 3/4 inch")
    customer = management.create_contact(db, "customer", {"name": "Demo API Customer", "phone": "123"})
    customer_id = customer["id"]
    assert management.get_contact(db, "customer", customer_id)["name"] == "Demo API Customer"
    assert management.update_contact(db, "customer", customer_id, {"phone": "456"})["phone"] == "456"
    assert management.create_contact(db, "supplier", {"name": "Demo API Supplier", "whatsapp": "919123"})["name"] == "Demo API Supplier"

    request = management.create_request(db, {"customer_id": customer_id, "item_id": item.id, "count": 2})
    request_id = request["id"]
    detail = management.request_detail(db, request_id)
    assert detail["history"][-1]["to_status"] == "waiting"
    called = management.update_request_status(db, request_id, "called")
    assert called["status"] == "called"
    try:
        management.update_request_status(db, request_id, "arrived")
    except actions.Conflict:
        pass
    else:
        raise AssertionError("unsupported request transition should conflict")

    settings = management.update_settings(db, {"shop_name": "Demo Shop", "language": "English"})
    assert settings["shop_name"] == "Demo Shop"
    assert management.get_settings(db)["language"] == "English"

    bill = management.create_bill(db, {"idempotency_key": "api-bill-1", "customer_id": customer_id,
                                       "lines": [{"item_id": item.id, "qty": 1}]})
    assert bill["status"] == "draft"
    completed = management.complete_bill(db, bill["id"])
    assert completed["status"] == "completed"
    assert management.list_bills(db)[0]["id"] == bill["id"]


def test_http_inventory_product_and_transfer_routes(db):
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    created = client.post("/api/items", json={
        "name": "API Washer", "unit": "pcs", "price_inr": 5, "reorder_level": 1,
        "showcase": 2, "godown": 3, "aliases": ["washer ring"],
    })
    assert created.status_code == 200
    item = created.json()
    assert item["total"] == 5 and item["aliases"] == ["washer ring"]
    assert client.get(f"/api/items/{item['id']}").json()["price_inr"] == 5
    assert client.patch(f"/api/items/{item['id']}", json={"price_inr": 6}).json()["price_inr"] == 6

    inventory = client.get("/api/inventory", params={"q": "washer"}).json()
    assert len(inventory) == 1 and inventory[0]["total"] == 5
    transfer = client.post("/api/inventory/transfers", json={
        "item_id": item["id"], "qty": 1, "from": "godown", "to": "showcase",
    })
    assert transfer.status_code == 200 and transfer.json()["confirmation_required"] is True
    confirmed = client.post("/api/confirm", json={
        "proposal_id": transfer.json()["proposal"]["id"], "idempotency_key": "http-transfer-1",
    })
    assert confirmed.status_code == 200
    assert confirmed.json()["balances"] == {"showcase": 3, "godown": 2, "total": 5}
    movements = client.get("/api/inventory/movements", params={"item_id": item["id"]}).json()
    assert movements[0]["reason"] == "move"


def test_contact_delete_routes_preserve_related_records_and_unlink_contacts(db):
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    product = _item(db, "CPVC pipe 3/4 inch")
    customer = management.create_contact(db, "customer", {"name": "Delete Me Customer"})
    request = management.create_request(db, {"customer_id": customer["id"], "item_id": product.id, "count": 2})
    bill = management.create_bill(db, {
        "idempotency_key": "delete-contact-bill", "customer_id": customer["id"],
        "lines": [{"item_id": product.id, "qty": 1}],
    })

    response = client.delete(f"/api/customers/{customer['id']}")
    assert response.status_code == 200
    assert response.json() == {"deleted": True, "kind": "customer", "id": customer["id"],
                               "detached": {"requests": 1, "bills": 1}}
    assert client.get(f"/api/customers/{customer['id']}").status_code == 404
    db.expire_all()
    assert db.get(CustomerRequest, request["id"]).customer_id is None
    assert db.get(Bill, bill["id"]).customer_id is None

    supplier = management.create_contact(db, "supplier", {"name": "Delete Me Supplier"})
    linked_item = management.create_item(db, {
        "name": "Supplier linked product", "supplier_id": supplier["id"],
        "showcase": 2, "godown": 3,
    })
    response = client.delete(f"/api/suppliers/{supplier['id']}")
    assert response.status_code == 200
    assert response.json() == {"deleted": True, "kind": "supplier", "id": supplier["id"],
                               "detached": {"items": 1}}
    assert client.get(f"/api/suppliers/{supplier['id']}").status_code == 404
    db.expire_all()
    saved_item = db.get(Item, linked_item["id"])
    assert saved_item.supplier_id is None
    assert briefing.balances(db, saved_item.id) == {"showcase": 2, "godown": 3, "total": 5}


def test_sample_store_is_safe_and_returns_actual_counts(db):
    first = sample_data.load(db)
    assert first["status"] == "already_loaded"  # the fixture already populated this shop
    assert first["counts"]["items"] == len(sample_data.ITEMS)
    assert first["counts"]["customers"] == 5 and first["counts"]["suppliers"] == 3


def test_sample_store_first_and_repeated_load_are_idempotent(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    test_engine = create_engine(f"sqlite:///{tmp_path / 'sample.db'}")
    Base.metadata.create_all(test_engine)
    session = sessionmaker(test_engine)()
    try:
        first = sample_data.load(session)
        second = sample_data.load(session)
        assert first["status"] == "loaded" and first["loaded"] is True
        assert first["counts"] == second["counts"]
        assert second["status"] == "already_loaded" and second["loaded"] is False
        assert second["counts"]["requests"] == 4
    finally:
        session.close()
        test_engine.dispose()


def test_sample_store_does_not_merge_into_a_partially_populated_shop(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    test_engine = create_engine(f"sqlite:///{tmp_path / 'existing-shop.db'}")
    Base.metadata.create_all(test_engine)
    session = sessionmaker(test_engine)()
    try:
        session.add(Customer(name="Real Shop Contact", phone=None))
        session.commit()
        result = sample_data.load(session)
        assert result["status"] == "already_loaded"
        assert result["counts"]["customers"] == 1
        assert result["counts"]["items"] == 0 and result["counts"]["suppliers"] == 0
    finally:
        session.close()
        test_engine.dispose()


def test_sample_store_failure_rolls_back_and_reports_failure(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    test_engine = create_engine(f"sqlite:///{tmp_path / 'failed-sample.db'}")
    Base.metadata.create_all(test_engine)
    session = sessionmaker(test_engine)()
    monkeypatch.setattr(sample_data, "ITEMS", [
        ("Unmapped item", None, "pcs", 1, 0, "missing supplier", 0, 0, []),
    ])
    try:
        result = sample_data.load(session)
        assert result["status"] == "failed" and result["loaded"] is False
        assert result["counts"] == {"items": 0, "aliases": 0, "customers": 0, "suppliers": 0, "requests": 0}
    finally:
        session.close()
        test_engine.dispose()


def test_additive_schema_creation_preserves_legacy_data(tmp_path):
    from sqlalchemy import create_engine, text
    from app.models import Customer as CustomerModel

    legacy_engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    legacy_tables = [Base.metadata.tables[name] for name in (
        "suppliers", "items", "item_aliases", "inventory", "stock_movements", "customers",
        "customer_requests", "proposals", "operations",
    )]
    Base.metadata.create_all(legacy_engine, tables=legacy_tables)
    with legacy_engine.begin() as connection:
        connection.execute(text("INSERT INTO customers (name, phone) VALUES ('Existing Shop Contact', NULL)"))
    Base.metadata.create_all(legacy_engine)
    with legacy_engine.connect() as connection:
        assert connection.execute(text("SELECT name FROM customers")).scalar_one() == "Existing Shop Contact"
        names = set(connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).scalars())
        assert {"bills", "bill_lines", "customer_request_history", "shop_settings"} <= names
    legacy_engine.dispose()


def test_sample_store_loads_after_talking_first(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db import Base

    test_engine = create_engine(f"sqlite:///{tmp_path / 'talk_first.db'}")
    Base.metadata.create_all(test_engine)
    with sessionmaker(bind=test_engine)() as session:
        actions.interpret(session, "Murugan truck air filter kettaaru, illa")
        management.update_settings(session, {"shop_name": "My shop"})
        result = sample_data.load(session)
        assert result["loaded"] is True and result["counts"]["items"] == len(sample_data.ITEMS)
        assert management.get_settings(session)["shop_name"] == "My shop"
    test_engine.dispose()


def test_voice_add_supplier_without_number(db):
    assert actions.interpret(db, "add supplier Mani")["proposal"]["name"] == "Mani"
    assert actions.interpret(db, "sari")["contact"] == {"id": 4, "name": "Mani", "whatsapp": ""}
