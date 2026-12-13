"""PostgreSQL-only end-to-end checks; run with tests_postgres instructions in docs."""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.actions import Conflict
from app.db import SessionLocal, get_db
from app.main import app
from app.modules.billing import service as billing
from app.modules.credit import service as credit
from app.modules.inventory import service as inventory
from app.modules.payments import service as payments
from app.modules.purchasing import service as purchasing


@pytest.fixture
def shop_db():
    db = SessionLocal()
    shop_id, product_id, customer_id = uuid4(), uuid4(), uuid4()
    showcase_id, godown_id = uuid4(), uuid4()
    with db.begin():
        db.execute(text("INSERT INTO shops(id,name) VALUES (:id,'Workflow test shop')"), {"id": shop_id})
        db.execute(text("""INSERT INTO stock_locations(id,shop_id,name,location_type)
            VALUES (:showcase,:shop,'Showcase','showcase'),(:godown,:shop,'Godown','storage')"""),
            {"showcase": showcase_id, "godown": godown_id, "shop": shop_id})
        db.execute(text("""INSERT INTO products(id,shop_id,name,base_unit,current_selling_price,hsn_code,wholesale_price)
            VALUES (:id,:shop,'Test fastener','pcs',1.25,'731815',1.00)"""), {"id": product_id, "shop": shop_id})
        db.execute(text("INSERT INTO customers(id,shop_id,name) VALUES (:id,:shop,'Test customer')"),
                   {"id": customer_id, "shop": shop_id})
    db.info["shop_id"] = shop_id
    try:
        yield db, product_id, customer_id, showcase_id, godown_id
    finally:
        db.close()


def _receive(db, product_id, location_id, quantity, key):
    result = inventory.receive_stock(db, product_id=product_id, location_id=location_id,
        quantity=Decimal(quantity), unit="pcs", idempotency_key=key)
    db.commit()  # Each service call mirrors a separate HTTP request/session.
    return result


def test_mixed_gst_wholesale_and_hsn_snapshots_survive_catalogue_changes(shop_db):
    db, product_id, customer_id, _, _ = shop_db
    db.execute(text("UPDATE products SET tax_rate=18 WHERE id=:id"), {"id": product_id})
    db.commit()
    draft = billing.create_bill_draft(db, customer_id=customer_id, idempotency_key="mixed-tax",
        lines=[{"product_id": product_id, "quantity": Decimal(2), "price_tier": "wholesale", "tax_percent": Decimal(5)},
               {"product_id": product_id, "quantity": Decimal(1), "tax_percent": Decimal(0)},
               {"product_id": product_id, "quantity": Decimal(1)}])
    assert draft["subtotal"] == Decimal("4.50")
    assert draft["tax_total"] == Decimal("0.33")
    assert draft["grand_total"] == Decimal("4.83")
    assert sorted(line["tax_rate_snapshot"] for line in draft["lines"]) == [0, 5, 18]
    wholesale = next(line for line in draft["lines"] if line["price_tier"] == "wholesale")
    assert wholesale["selling_price_snapshot"] == Decimal("1.00")
    assert all(line["hsn_code_snapshot"] == "731815" for line in draft["lines"])
    db.execute(text("UPDATE products SET hsn_code='731816',wholesale_price=9,tax_rate=28 WHERE id=:id"), {"id": product_id})
    db.commit()
    saved = billing.get_bill(db, draft["id"])
    assert saved["grand_total"] == Decimal("4.83")
    assert all(line["hsn_code_snapshot"] == "731815" for line in saved["lines"])


def test_missing_hsn_blocks_sale_and_purchase_and_foreign_products_are_hidden(shop_db):
    from fastapi import HTTPException
    from app.actions import NotFound
    from app.postgres_api import PurchaseIn, create_purchase_bill
    db, product_id, customer_id, _, _ = shop_db
    supplier = uuid4()
    db.execute(text("INSERT INTO suppliers(id,shop_id,name) VALUES(:id,:shop,'HSN supplier')"), {"id": supplier, "shop": db.info["shop_id"]})
    db.execute(text("UPDATE products SET hsn_code=NULL WHERE id=:id"), {"id": product_id})
    db.commit()
    with pytest.raises(ValueError, match="six-digit HSN"):
        _bill(db, product_id, customer_id, "1", "no-hsn")
    purchase = PurchaseIn(supplier_id=supplier, bill_date=datetime.now(timezone.utc).date(),
        lines=[{"product_id": product_id, "quantity": 1, "unit_cost": 1, "unit": "pcs", "tax_percent": 0}])
    with pytest.raises(HTTPException) as error:
        create_purchase_bill(purchase, db)
    assert error.value.status_code == 422
    db.rollback()
    other_shop = uuid4()
    db.execute(text("INSERT INTO shops(id,name) VALUES(:id,'Other shop')"), {"id": other_shop})
    db.commit()
    db.info["shop_id"] = other_shop
    with pytest.raises(NotFound, match="product"):
        billing.create_bill_draft(db, customer_id=None, lines=[{"product_id": product_id, "quantity": Decimal(1)}], idempotency_key="foreign-product")


def test_purchase_hsn_and_mixed_rates_are_saved(shop_db):
    from app.postgres_api import PurchaseIn, create_purchase_bill
    db, product_id, _, _, _ = shop_db
    supplier = uuid4()
    db.execute(text("INSERT INTO suppliers(id,shop_id,name) VALUES(:id,:shop,'Mixed GST supplier')"), {"id": supplier, "shop": db.info["shop_id"]})
    db.commit()
    purchase = create_purchase_bill(PurchaseIn(supplier_id=supplier, bill_date=datetime.now(timezone.utc).date(),
        lines=[{"product_id": product_id, "quantity": 2, "unit_cost": 10, "unit": "pcs", "tax_percent": 18},
               {"product_id": product_id, "quantity": 1, "unit_cost": 10, "unit": "pcs", "tax_percent": 0}]), db)
    assert purchase["grand_total"] == Decimal("33.60")
    assert all(line["hsn_code_snapshot"] == "731815" for line in purchase["lines"])
    assert sorted(line["tax_rate_snapshot"] for line in purchase["lines"]) == [0, 18]


def _bill(db, product_id, customer_id, quantity, key):
    result = billing.create_bill_draft(db, customer_id=customer_id,
        lines=[{"product_id": product_id, "quantity": Decimal(quantity)}], idempotency_key=key)
    db.commit()
    return result


def test_product_forms_and_bill_api_preserve_hsn_wholesale_fields(shop_db):
    from app import postgres_api as api
    db, _, _, _, _ = shop_db
    product = api.create_product(api.ProductIn(name="HSN bolt", brand="Test brand", hsn_code="731815",
        current_selling_price=Decimal("15"), wholesale_price=Decimal("10"), tax_rate=Decimal("18")), db)
    item = api._legacy_item(db, product["id"])
    assert item["hsn_code"] == "731815" and item["wholesale_price"] == 10
    db.rollback()
    api._update_product(product["id"], api.ProductPatch(hsn_code="731816", wholesale_price=Decimal("12")), db)
    result = api.create_bill(api.BillIn(idempotency_key="api-wholesale", lines=[{
        "item_id": product["id"], "qty": 2, "price_tier": "wholesale", "tax_percent": 0}]), db)
    assert result["total_inr"] == Decimal("24")
    assert result["lines"][0]["hsn_code_snapshot"] == "731816"
    assert result["lines"][0]["price_tier"] == "wholesale"
    assert result["lines"][0]["tax_rate_snapshot"] == 0


def test_sales_tax_rate_is_snapshotted_on_bill_line(shop_db):
    db, product_id, customer_id, _, _ = shop_db
    db.execute(text("UPDATE products SET tax_rate=18.00 WHERE id=:id"), {"id": product_id})
    db.commit()
    draft = _bill(db, product_id, customer_id, "1", "tax-snapshot-sale")
    line = db.execute(text("SELECT tax,tax_rate_snapshot FROM sales_bill_lines WHERE sales_bill_id=:id"),
                      {"id": draft["id"]}).mappings().one()
    assert line["tax"] == Decimal("0.23")
    assert line["tax_rate_snapshot"] == Decimal("18.00")
    db.execute(text("UPDATE products SET tax_rate=5.00 WHERE id=:id"), {"id": product_id})
    db.commit()
    retained = db.execute(text("SELECT tax_rate_snapshot FROM sales_bill_lines WHERE sales_bill_id=:id"),
                          {"id": draft["id"]}).scalar_one()
    assert retained == Decimal("18.00")


def _complete(db, bill_id, key):
    result = billing.complete_bill(db, bill_id, key)
    db.commit()
    return result


def test_receipts_drafts_and_confirmation_keep_showcase_and_godown_separate(shop_db):
    db, product_id, customer_id, showcase, godown = shop_db
    _receive(db, product_id, godown, "5", "godown-in")
    first = _receive(db, product_id, showcase, "4", "showcase-in")
    replay = _receive(db, product_id, showcase, "4", "showcase-in")
    assert replay["replayed"] is True
    assert first["batch_id"] == replay["batch_id"]

    draft = _bill(db, product_id, customer_id, "3", "draft-sale")
    assert draft["grand_total"] == Decimal("3.75")
    assert inventory.product_stock(db, product_id)["locations"] == [
        {"id": godown, "name": "Godown", "quantity": Decimal("5.000")},
        {"id": showcase, "name": "Showcase", "quantity": Decimal("4.000")},
    ]
    db.commit()

    posted = _complete(db, draft["id"], "confirm-sale")
    assert posted["bill_status"] == "posted"
    assert posted["payment_status"] == "unpaid"
    duplicate = _complete(db, draft["id"], "confirm-sale")
    assert duplicate["id"] == posted["id"]
    quantities = {row["id"]: row["quantity"] for row in inventory.product_stock(db, product_id)["locations"]}
    assert quantities == {godown: Decimal("5.000"), showcase: Decimal("1.000")}


def test_payment_allocates_across_bills_and_reconciles_customer_outstanding(shop_db):
    db, product_id, customer_id, showcase, _ = shop_db
    _receive(db, product_id, showcase, "10", "payment-stock")
    bill_a = _complete(db, _bill(db, product_id, customer_id, "1", "bill-a")["id"], "post-a")
    bill_b = _complete(db, _bill(db, product_id, customer_id, "1", "bill-b")["id"], "post-b")
    payment = payments.record_payment(db, counterparty_type="customer", customer_id=customer_id,
        supplier_id=None, direction="in", amount=Decimal("2.50"), method="cash",
        paid_at=datetime.now(timezone.utc), idempotency_key="cash-payment")
    result = payments.allocate_payment(db, payment["id"], [
        {"bill_id": bill_a["id"], "amount": Decimal("1.25")},
        {"bill_id": bill_b["id"], "amount": Decimal("1.25")},
    ], "allocate-cash")
    db.commit()
    assert result["unallocated_amount"] == Decimal("0.00")
    assert payments.customer_outstanding(db, customer_id)["outstanding"] == Decimal("0.00")
    assert len(payments.bill_payment_history(db, bill_a["id"])) == 1


def test_insufficient_showcase_stock_rolls_back_sale(shop_db):
    db, product_id, customer_id, showcase, godown = shop_db
    _receive(db, product_id, showcase, "1", "short-showcase")
    draft = _bill(db, product_id, customer_id, "2", "short-draft")
    with pytest.raises(Conflict, match="insufficient Showcase stock"):
        billing.complete_bill(db, draft["id"], "short-confirm")
    db.rollback()
    quantities = {row["name"]: row["quantity"] for row in inventory.product_stock(db, product_id)["locations"]}
    assert quantities == {"Godown": Decimal("0.000"), "Showcase": Decimal("1.000")}
    assert billing.get_bill(db, draft["id"])["bill_status"] == "draft"
    db.rollback()


def test_transfer_threshold_idempotency_and_batch_reconciliation(shop_db):
    db, product_id, _, showcase, godown = shop_db
    _receive(db, product_id, godown, "4", "transfer-source")
    inventory.transfer_stock(db, product_id=product_id, from_location_id=godown,
        to_location_id=showcase, quantity=Decimal("2"), unit="pcs", idempotency_key="move-stock",
        owner_approved=True)
    db.commit()
    replay = inventory.transfer_stock(db, product_id=product_id, from_location_id=godown,
        to_location_id=showcase, quantity=Decimal("2"), unit="pcs", idempotency_key="move-stock",
        owner_approved=True)
    assert replay["replayed"] is True
    db.commit()
    inventory.set_reorder_threshold(db, product_id=product_id, minimum_quantity=Decimal("3"),
        idempotency_key="set-threshold", owner_approved=True)
    db.commit()
    rows = {row["id"]: row for row in inventory.list_inventory(db)}
    assert rows[product_id]["showcase"] == Decimal("2.000")
    assert rows[product_id]["godown"] == Decimal("2.000")
    assert rows[product_id]["recommended_action"] == "bring_from_godown"
    assert all(row["matches"] for row in inventory.reconcile_inventory(db))


def test_concurrent_duplicate_bill_confirmation_is_idempotent(shop_db):
    from concurrent.futures import ThreadPoolExecutor

    db, product_id, customer_id, showcase, _ = shop_db
    shop_id = db.info["shop_id"]
    _receive(db, product_id, showcase, "4", "concurrent-stock")
    bill = _bill(db, product_id, customer_id, "4", "concurrent-draft")
    db.close()

    def complete():
        session = SessionLocal()
        session.info["shop_id"] = shop_id
        try:
            result = billing.complete_bill(session, bill["id"], "concurrent-confirm")
            session.commit()
            return result["id"]
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda _: complete(), range(2)))
    assert results == [bill["id"], bill["id"]]
    verify = SessionLocal()
    verify.info["shop_id"] = shop_id
    try:
        assert inventory.product_stock(verify, product_id)["locations"][0]["quantity"] == Decimal("0.000")
        movements = inventory.movement_history(verify, product_id=product_id)
        assert sum((row["quantity"] for row in movements if row["movement_type"] == "sale"), Decimal(0)) == Decimal("4.000")
    finally:
        verify.close()


def test_payment_cannot_be_allocated_to_another_customers_bill(shop_db):
    db, product_id, customer_id, showcase, _ = shop_db
    other_customer = uuid4()
    db.execute(text("INSERT INTO customers(id,shop_id,name) VALUES (:id,:shop,'Other customer')"),
               {"id": other_customer, "shop": db.info["shop_id"]})
    db.commit()
    _receive(db, product_id, showcase, "4", "mismatch-stock")
    bill = _complete(db, _bill(db, product_id, other_customer, "1", "other-bill")["id"], "post-other")
    payment = payments.record_payment(db, counterparty_type="customer", customer_id=customer_id,
        supplier_id=None, direction="in", amount=Decimal("1.25"), method="cash",
        paid_at=datetime.now(timezone.utc), idempotency_key="wrong-customer-payment")
    with pytest.raises(Conflict, match="same counterparty"):
        payments.allocate_payment(db, payment["id"], [{"bill_id": bill["id"], "amount": Decimal("1.25")}],
                                  "wrong-customer-allocation")


def test_purchase_post_waits_for_physical_receipts_and_tracks_lots(shop_db):
    db, product_id, _, _, godown = shop_db
    supplier_id = uuid4()
    db.execute(text("INSERT INTO suppliers(id,shop_id,name) VALUES (:id,:shop,'Test supplier')"),
               {"id": supplier_id, "shop": db.info["shop_id"]})
    db.commit()
    draft = purchasing.create(db, {
        "supplier_id": supplier_id, "bill_date": datetime.now(timezone.utc).date(),
        "lines": [{"product_id": product_id, "quantity": Decimal("3"), "unit_cost": Decimal("2.50"), "unit": "pcs"}],
    })
    db.commit()
    posted = purchasing.post(db, draft["id"])
    assert posted["status"] == "posted"
    assert posted["lines"][0]["received_quantity"] == Decimal("0.000")
    quantities = {row["name"]: row["quantity"] for row in inventory.product_stock(db, product_id)["locations"]}
    assert quantities["Godown"] == Decimal("0.000")
    assert quantities["Showcase"] == Decimal("0.000")

    from app.modules.inventory import service as inventory_service

    line = posted["lines"][0]
    for index, (quantity, expiry) in enumerate(((Decimal("1"), datetime(2027, 4, 1).date()),
                                                 (Decimal("2"), datetime(2027, 5, 1).date()))):
        inventory_service.receive_stock(db, product_id=product_id, location_id=godown, quantity=quantity,
            unit="pcs", supplier_id=supplier_id, purchase_bill_line_id=line["id"], unit_cost=Decimal("2.50"),
            expiry_date=expiry, idempotency_key=f"purchase-receipt-{index}")
    db.commit()
    refreshed = purchasing.get_bill(db, draft["id"])
    assert refreshed["lines"][0]["received_quantity"] == Decimal("3.000")
    quantities = {row["name"]: row["quantity"] for row in inventory.product_stock(db, product_id)["locations"]}
    assert quantities["Godown"] == Decimal("3.000")
    batches = db.execute(text("SELECT expiry_date,remaining_quantity FROM stock_batches WHERE shop_id=:shop AND purchase_bill_line_id=:line ORDER BY expiry_date"),
                         {"shop": db.info["shop_id"], "line": line["id"]}).all()
    assert len(batches) == 2
    assert [row.expiry_date for row in batches] == [datetime(2027, 4, 1).date(), datetime(2027, 5, 1).date()]


def test_supplier_payment_allocation_and_customer_credit_policy(shop_db):
    db, product_id, customer_id, _, _ = shop_db
    supplier_id = uuid4()
    db.execute(text("INSERT INTO suppliers(id,shop_id,name) VALUES (:id,:shop,'Credit test supplier')"),
               {"id": supplier_id, "shop": db.info["shop_id"]})
    db.commit()
    with pytest.raises(Conflict, match="owner approval"):
        credit.set_policy(db, customer_id=customer_id, policy_type="monthly", limit_amount=Decimal("200"),
            period_timezone="Asia/Kolkata", idempotency_key="credit-no-approval", owner_approved=False)
    policy = credit.set_policy(db, customer_id=customer_id, policy_type="monthly", limit_amount=Decimal("200"),
        period_timezone="Asia/Kolkata", idempotency_key="credit-approved", owner_approved=True)
    db.commit()
    replay = credit.set_policy(db, customer_id=customer_id, policy_type="monthly", limit_amount=Decimal("200"),
        period_timezone="Asia/Kolkata", idempotency_key="credit-approved", owner_approved=True)
    assert replay["id"] == policy["id"]
    db.commit()

    bill = purchasing.create(db, {"supplier_id": supplier_id, "bill_date": datetime.now(timezone.utc).date(),
        "lines": [{"product_id": product_id, "quantity": Decimal("2"), "unit_cost": Decimal("4"), "unit": "pcs"}]})
    db.commit()
    purchasing.post(db, bill["id"])
    db.commit()
    payment = payments.record_payment(db, counterparty_type="supplier", customer_id=None, supplier_id=supplier_id,
        direction="out", amount=Decimal("8"), method="bank", paid_at=datetime.now(timezone.utc),
        idempotency_key="supplier-settlement")
    db.commit()
    allocated = payments.allocate_payment(db, payment["id"], [{"bill_id": bill["id"], "amount": Decimal("8")}],
        "supplier-allocation")
    db.commit()
    assert allocated["unallocated_amount"] == Decimal("0.00")
    assert payments.supplier_outstanding(db, supplier_id)["outstanding"] == Decimal("0.00")


def test_cash_purchase_post_records_and_allocates_supplier_payment(shop_db):
    db, product_id, _, _, _ = shop_db
    supplier_id = uuid4()
    db.execute(text("INSERT INTO suppliers(id,shop_id,name) VALUES (:id,:shop,'Cash supplier')"),
               {"id": supplier_id, "shop": db.info["shop_id"]})
    db.commit()
    bill = purchasing.create(db, {"supplier_id": supplier_id,
        "bill_date": datetime.now(timezone.utc).date(), "payment_terms_snapshot": "cash",
        "lines": [{"product_id": product_id, "quantity": Decimal("2"), "unit_cost": Decimal("4"), "unit": "pcs"}]})
    db.commit()
    posted = purchasing.post(db, bill["id"], payment_method="UPI")
    assert posted["status"] == "posted"
    history = payments.purchase_bill_payment_history(db, bill["id"])
    assert len(history) == 1
    assert history[0]["method"] == "UPI"
    assert history[0]["allocated_amount"] == Decimal("8.00")
    assert payments.supplier_outstanding(db, supplier_id)["outstanding"] == Decimal("0.00")
    db.commit()  # Retry represents a new HTTP request after the read-only checks.
    replay = purchasing.post(db, bill["id"], payment_method="UPI")
    assert replay["status"] == "posted"
    assert len(payments.purchase_bill_payment_history(db, bill["id"])) == 1


def test_purchase_cancellation_is_limited_to_unposted_drafts(shop_db):
    db, product_id, _, _, _ = shop_db
    supplier_id = uuid4()
    db.execute(text("INSERT INTO suppliers(id,shop_id,name) VALUES (:id,:shop,'Cancellation supplier')"),
               {"id": supplier_id, "shop": db.info["shop_id"]})
    db.commit()
    draft = purchasing.create(db, {"supplier_id": supplier_id,
        "bill_date": datetime.now(timezone.utc).date(),
        "lines": [{"product_id": product_id, "quantity": Decimal("1"), "unit_cost": Decimal("5"), "unit": "pcs"}]})
    db.commit()
    cancelled = purchasing.cancel_draft(db, draft["id"])
    assert cancelled["status"] == "cancelled"
    db.commit()
    assert purchasing.cancel_draft(db, draft["id"])["status"] == "cancelled"
    with pytest.raises(Conflict, match="only draft"):
        purchasing.post(db, draft["id"])
    db.rollback()
    posted = purchasing.create(db, {"supplier_id": supplier_id,
        "bill_date": datetime.now(timezone.utc).date(),
        "lines": [{"product_id": product_id, "quantity": Decimal("1"), "unit_cost": Decimal("5"), "unit": "pcs"}]})
    db.commit()
    purchasing.post(db, posted["id"])
    db.commit()
    with pytest.raises(Conflict, match="only draft"):
        purchasing.cancel_draft(db, posted["id"])


def test_voice_turn_retry_replays_the_same_customer_request(shop_db):
    db, product_id, _, _, _ = shop_db

    def test_db():
        yield db

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = test_db
    try:
        client = TestClient(app)
        headers = {"Idempotency-Key": "voice-request-retry"}
        body = {"text": "Test fastener kettaaru illa"}
        first = client.post("/api/interpret", headers=headers, json=body)
        assert first.status_code == 200, first.text
        replay = client.post("/api/interpret", headers=headers, json=body)
        assert replay.status_code == 200 and replay.json() == first.json()
        changed = client.post("/api/interpret", headers=headers, json={"text": "Different voice turn"})
        assert changed.status_code == 409
        count = db.execute(text("SELECT count(*) FROM customer_requests WHERE shop_id=:shop AND resolved_product_id=:product"),
                           {"shop": db.info["shop_id"], "product": product_id}).scalar_one()
        assert count == 1  # turned-away requests save instantly (CLAUDE.md rule 5)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_voice_purchase_receipt_requires_confirmation_and_posts_to_godown(shop_db):
    db, product_id, _, showcase, godown = shop_db
    supplier_id = uuid4()
    shop_id = db.info["shop_id"]
    db.execute(text("INSERT INTO suppliers(id,shop_id,name) VALUES (:id,:shop,'Ravi')"),
               {"id": supplier_id, "shop": shop_id})
    db.commit()

    def test_db():
        yield db

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = test_db
    try:
        client = TestClient(app)
        proposed = client.post("/api/interpret", json={"text": "Received 12 pcs Test fastener from Ravi at 2"})
        assert proposed.status_code == 200, proposed.text
        proposal = proposed.json()["proposal"]
        assert proposal["type"] == "purchase"
        assert proposal["qty"] == 12
        assert inventory.product_stock(db, product_id)["locations"] == [
            {"id": godown, "name": "Godown", "quantity": Decimal("0.000")},
            {"id": showcase, "name": "Showcase", "quantity": Decimal("0.000")},
        ]

        confirmed = client.post("/api/confirm", json={"proposal_id": proposal["id"], "idempotency_key": "voice-receive-confirm"})
        assert confirmed.status_code == 200, confirmed.text
        assert confirmed.json()["purchase"]["status"] == "posted"
        assert confirmed.json()["purchase"]["lines"][0]["received_quantity"] == Decimal("12.000")
        quantities = {row["id"]: row["quantity"] for row in inventory.product_stock(db, product_id)["locations"]}
        assert quantities == {godown: Decimal("12.000"), showcase: Decimal("0.000")}
        assert Decimal(str(confirmed.json()["purchase"]["lines"][0]["received_quantity"])) == Decimal("12")
        replay = client.post("/api/confirm", json={"proposal_id": proposal["id"], "idempotency_key": "voice-receive-confirm"})
        assert replay.status_code == 200
        again = {row["id"]: row["quantity"] for row in inventory.product_stock(db, product_id)["locations"]}
        assert again == quantities
        assert inventory.product_stock(db, product_id)["locations"][0]["quantity"] == Decimal("12.000")
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_voice_product_choice_learns_a_short_phrase_for_the_next_turn(shop_db):
    db, product_id, _, _, _ = shop_db

    def test_db():
        yield db

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = test_db
    try:
        client = TestClient(app)
        selected = client.post("/api/interpret", json={
            "text": "Sold 1 custom fastener", "item_id": str(product_id),
        })
        assert selected.status_code == 200, selected.text
        assert selected.json()["proposal"]["type"] == "bill"
        alias = db.execute(text("SELECT alias,source FROM product_aliases WHERE shop_id=:shop AND product_id=:product"),
                           {"shop": db.info["shop_id"], "product": product_id}).mappings().one()
        assert alias["alias"] == "custom fastener" and alias["source"] == "voice_learned"

        client.post("/api/cancel", json={"proposal_id": selected.json()["proposal"]["id"]})
        stock = client.post("/api/interpret", json={"text": "custom fastener evlo irukku"})
        assert stock.status_code == 200, stock.text
        assert stock.json()["intent"] == "ask_stock"
        assert stock.json()["item"]["id"] == str(product_id)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_voice_payment_requires_confirmation_and_is_recorded_once(shop_db):
    db, _, _, _, _ = shop_db
    shop_id = db.info["shop_id"]
    customer_id = uuid4()
    db.execute(text("INSERT INTO customers(id,shop_id,name) VALUES(:id,:shop,'Kumar')"),
               {"id": customer_id, "shop": shop_id})
    db.commit()

    def test_db():
        yield db

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = test_db
    try:
        client = TestClient(app)
        proposed = client.post("/api/interpret", json={"text": "Kumar paid ₹500 cash"})
        assert proposed.status_code == 200, proposed.text
        assert proposed.json()["confirmation_required"] is True
        assert proposed.json()["proposal"]["type"] == "payment"
        assert db.execute(text("SELECT count(*) FROM payments WHERE shop_id=:shop"), {"shop": shop_id}).scalar_one() == 0

        body = {"proposal_id": proposed.json()["proposal"]["id"], "idempotency_key": "voice-payment-confirm"}
        confirmed = client.post("/api/confirm", json=body)
        replay = client.post("/api/confirm", json=body)
        assert confirmed.status_code == replay.status_code == 200
        payment = db.execute(text("SELECT counterparty_type,direction,amount,method FROM payments WHERE shop_id=:shop"),
                             {"shop": shop_id}).mappings().one()
        assert dict(payment) == {"counterparty_type": "customer", "direction": "in",
                                 "amount": Decimal("500.00"), "method": "cash"}
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_voice_credit_policy_requires_confirmation_and_is_applied_once(shop_db):
    db, _, _, _, _ = shop_db
    shop_id = db.info["shop_id"]
    customer_id = uuid4()
    db.execute(text("INSERT INTO customers(id,shop_id,name) VALUES(:id,:shop,'Kumar')"),
               {"id": customer_id, "shop": shop_id})
    db.commit()

    def test_db():
        yield db

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = test_db
    try:
        client = TestClient(app)
        proposed = client.post("/api/interpret", json={"text": "set Kumar monthly credit limit to 5000"})
        assert proposed.status_code == 200, proposed.text
        proposal = proposed.json()["proposal"]
        assert proposal["type"] == "credit_policy"
        assert str(proposal["customer_id"]) == str(customer_id)
        assert db.execute(text("SELECT count(*) FROM customer_credit_policies WHERE shop_id=:shop AND customer_id=:customer"),
                          {"shop": shop_id, "customer": customer_id}).scalar_one() == 0

        body = {"proposal_id": proposal["id"], "idempotency_key": "voice-credit-confirm"}
        confirmed = client.post("/api/confirm", json=body)
        replay = client.post("/api/confirm", json=body)
        assert confirmed.status_code == replay.status_code == 200
        policy = db.execute(text("SELECT policy_type,limit_amount FROM customer_credit_policies WHERE shop_id=:shop AND customer_id=:customer"),
                            {"shop": shop_id, "customer": customer_id}).mappings().one()
        assert dict(policy) == {"policy_type": "monthly", "limit_amount": Decimal("5000.00")}
        assert db.execute(text("SELECT count(*) FROM customer_credit_policies WHERE shop_id=:shop AND customer_id=:customer"),
                          {"shop": shop_id, "customer": customer_id}).scalar_one() == 1
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_stock_and_catalogue_routes_accept_unfiltered_queries(shop_db):
    db, product_id, _, _, _ = shop_db

    def test_db():
        yield db

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = test_db
    try:
        client = TestClient(app)
        products = client.get("/api/catalogue/products", params={"q": "", "status": "active"})
        movements = client.get("/api/inventory/movements")
        filtered = client.get("/api/inventory/movements", params={"product_id": str(product_id)})
        assert products.status_code == 200, products.text
        assert movements.status_code == 200, movements.text
        assert filtered.status_code == 200 and all(
            str(row["item_id"]) == str(product_id) for row in filtered.json())
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_frontend_read_routes_are_wired_to_postgresql_api(shop_db):
    db, _, _, _, _ = shop_db

    def test_db():
        yield db

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = test_db
    try:
        client = TestClient(app)
        paths = [
            "/api/health", "/api/settings", "/api/catalogue/categories", "/api/catalogue/products",
            "/api/items", "/api/inventory", "/api/inventory/attention", "/api/inventory/movements",
            "/api/customers", "/api/suppliers", "/api/requests", "/api/bills", "/api/purchases",
            "/api/briefing", "/api/insights", "/api/payments", "/api/data/exports/products?format=csv",
        ]
        failures = {path: (response.status_code, response.text) for path in paths
                    if (response := client.get(path)).status_code != 200}
        assert not failures, failures
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_cash_bill_is_paid_and_credit_bill_adds_to_outstanding(shop_db):
    db, product_id, customer_id, showcase, _ = shop_db
    _receive(db, product_id, showcase, "10", "type-stock")
    cash = billing.create_bill_draft(db, customer_id=customer_id, bill_type="cash",
        lines=[{"product_id": product_id, "quantity": Decimal("2")}], idempotency_key="cash-draft")
    db.commit()
    credit_bill = billing.create_bill_draft(db, customer_id=customer_id, bill_type="credit",
        lines=[{"product_id": product_id, "quantity": Decimal("4")}], idempotency_key="credit-draft")
    db.commit()
    posted_cash = _complete(db, cash["id"], "cash-post")
    replay = _complete(db, cash["id"], "cash-post")
    posted_credit = _complete(db, credit_bill["id"], "credit-post")
    assert (posted_cash["bill_type"], posted_cash["payment_status"]) == ("cash", "paid")
    assert replay["payment_status"] == "paid"
    assert (posted_credit["bill_type"], posted_credit["payment_status"]) == ("credit", "unpaid")
    # Only the credit bill (4 x 1.25) is owed; the replayed cash completion added no second receipt.
    assert payments.customer_outstanding(db, customer_id)["outstanding"] == Decimal("5.00")
    assert len(payments.list_payments(db, counterparty_type="customer", counterparty_id=customer_id)) == 1


def test_walk_in_bill_defaults_to_cash_and_credit_needs_customer(shop_db):
    db, product_id, _, showcase, _ = shop_db
    _receive(db, product_id, showcase, "3", "walkin-stock")
    walk_in = _bill(db, product_id, None, "1", "walkin-draft")
    assert walk_in["bill_type"] == "cash"
    assert _complete(db, walk_in["id"], "walkin-post")["payment_status"] == "paid"
    with pytest.raises(ValueError):
        billing.create_bill_draft(db, customer_id=None, bill_type="credit",
            lines=[{"product_id": product_id, "quantity": Decimal("1")}], idempotency_key="bad-credit")
    db.rollback()


def test_voice_turned_away_request_saves_instantly_and_forget_removes_it(shop_db):
    """CLAUDE.md rule 5: an "illa" is saved at once (with Undo), never behind a confirm."""
    db, product_id, _, _, _ = shop_db

    def test_db():
        yield db

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = test_db
    try:
        client = TestClient(app)
        saved = client.post("/api/interpret", json={"text": "Test fastener kettaaru illa"})
        assert saved.status_code == 200, saved.text
        body = saved.json()
        assert body["saved_request_id"] and not body.get("proposal")
        status = db.execute(text("SELECT status FROM customer_requests WHERE id=:id"),
                            {"id": body["saved_request_id"]}).scalar_one()
        assert status == "waiting"

        forgot = client.post("/api/interpret", json={"text": "forget that"})
        assert forgot.status_code == 200, forgot.text
        assert not forgot.json().get("proposal")
        status = db.execute(text("SELECT status FROM customer_requests WHERE id=:id"),
                            {"id": body["saved_request_id"]}).scalar_one()
        assert status == "cancelled"
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
