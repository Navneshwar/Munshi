from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import text

from app.db import SessionLocal
from app import voice_conversation as voice
from app.postgres_api import AskBody, ask_munshi


@pytest.fixture
def conversation_db():
    db = SessionLocal()
    shop, other, product, actor = uuid4(), uuid4(), uuid4(), uuid4()
    with db.begin():
        db.execute(text("INSERT INTO shops(id,name) VALUES(:shop,'Conversation shop'),(:other,'Other shop')"), {"shop": shop, "other": other})
        db.execute(text("INSERT INTO users(id,display_name,email) VALUES(:id,'Voice QA owner',:email)"), {"id": actor, "email": f"voice-{actor}@example.test"})
        db.execute(text("""INSERT INTO products(id,shop_id,name,base_unit,current_selling_price)
            VALUES(:product,:shop,'Fan Belt A38','pcs',320)"""), {"product": product, "shop": shop})
    db.info.update(shop_id=shop, user_id=actor, role="owner")
    yield db, other, product
    db.close()


def test_product_tool_reuses_tenant_scoped_information(conversation_db):
    db, other, product = conversation_db
    result = voice.execute_tool(db, "product_information", {"record_id": str(product)})
    assert result["current_selling_price"] == Decimal("320")
    db.rollback()
    db.info["shop_id"] = other
    from app.actions import NotFound
    with pytest.raises(NotFound):
        voice.execute_tool(db, "product_information", {"record_id": str(product)})


def test_read_only_tool_loop_persists_context_and_blocks_other_owner(conversation_db, monkeypatch):
    db, other, product = conversation_db
    snapshots = []
    def model(messages):
        snapshots.append(list(messages))
        if messages[-1]["role"] == "tool":
            return {"content": "Fan Belt A38 selling price is ₹320. Source: product_information."}
        return {"tool_calls": [{"id": "read1", "type": "function", "function": {
            "name": "product_information", "arguments": '{"record_id":"' + str(product) + '"}'}}]}
    monkeypatch.setattr(voice, "_model", model)
    result = ask_munshi(AskBody(text="What is the price of Fan Belt A38?"), db)
    assert result["sources"] == ["product_information"]
    assert "320" in result["reply_en"]
    session = result["session_id"]
    follow = ask_munshi(AskBody(text="What about its cost?", session_id=session), db)
    assert follow["session_id"] == session
    assert any(m["content"] == "What is the price of Fan Belt A38?" for m in snapshots[2])
    db.info["user_id"] = uuid4()
    with pytest.raises(HTTPException) as denied:
        ask_munshi(AskBody(text="Show previous answers", session_id=session), db)
    assert denied.value.status_code == 404
    db.rollback()
    db.info["shop_id"] = other
    with pytest.raises(HTTPException):
        ask_munshi(AskBody(text="Show previous answers", session_id=session), db)


def test_unconfigured_provider_gives_fallback_without_mutations(conversation_db, monkeypatch):
    db, _, product = conversation_db
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    result = ask_munshi(AskBody(text="What is my stock?"), db)
    assert result["unavailable"] is True
    price = db.execute(text("SELECT current_selling_price FROM products WHERE id=:id"), {"id": product}).scalar_one()
    assert price == Decimal("320")


def test_product_price_proposal_requires_confirmation_and_replays_safely(conversation_db):
    from app.voice_mutations import propose_product_change
    from app.postgres_api import _confirm_proposal
    db, _, product = conversation_db
    result = propose_product_change(db, {"record_id": str(product), "current_selling_price": "350"})
    proposal_id = result["proposal"]["id"]
    def price():
        return db.execute(text("SELECT current_selling_price FROM products WHERE id=:id"), {"id": product}).scalar_one()
    assert price() == Decimal("320")
    confirmed = _confirm_proposal(db, proposal_id, "voice-price-test")
    assert confirmed["ok"] is True
    assert price() == Decimal("350")
    assert _confirm_proposal(db, proposal_id, "voice-price-test")["ok"] is True
    assert price() == Decimal("350")


def test_product_proposal_detects_stale_value_and_cancel_preserves_price(conversation_db):
    from app.voice_mutations import propose_product_change
    from app.postgres_api import _confirm_proposal, _cancel_proposal
    db, _, product = conversation_db
    first = propose_product_change(db, {"record_id": str(product), "current_selling_price": "350"})
    db.execute(text("UPDATE products SET current_selling_price=330 WHERE id=:id"), {"id": product})
    db.commit()
    with pytest.raises(HTTPException) as conflict:
        _confirm_proposal(db, first["proposal"]["id"], "stale-price")
    assert conflict.value.status_code == 409
    db.rollback()
    _cancel_proposal(db, first["proposal"]["id"])
    assert db.execute(text("SELECT current_selling_price FROM products WHERE id=:id"), {"id": product}).scalar_one() == Decimal("330")


def test_approved_reminder_batch_joins_outer_transaction_and_replays(conversation_db):
    from app.voice_mutations import propose_operations
    from app.postgres_api import _confirm_proposal
    from datetime import datetime, timedelta, timezone
    db, _, _ = conversation_db
    due = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    proposed = propose_operations(db, {"operations": [
        {"action": "reminder_create", "parameters": {"reason": "Call Ravi", "due_at": due}},
        {"action": "reminder_create", "parameters": {"reason": "Check belts", "due_at": due}, "depends_on": [0]},
    ]})
    def count():
        return db.execute(text("SELECT count(*) FROM reminders WHERE shop_id=:shop"), {"shop": db.info["shop_id"]}).scalar_one()
    assert count() == 0
    result = _confirm_proposal(db, proposed["proposal"]["id"], "reminder-batch")
    assert [o["status"] for o in result["outcomes"]] == ["completed", "completed"]
    assert count() == 2
    _confirm_proposal(db, proposed["proposal"]["id"], "reminder-batch")
    assert count() == 2


def test_batch_failure_does_not_commit_failed_operation_and_skips_dependents(conversation_db):
    from app.voice_mutations import propose_operations
    from app.postgres_api import _confirm_proposal
    db, _, product = conversation_db
    proposed = propose_operations(db, {"operations": [
        {"action": "product_update", "record_id": str(product), "parameters": {"status": "invalid"}},
        {"action": "product_update", "record_id": str(product), "parameters": {"current_selling_price": "500"}, "depends_on": [0]},
        {"action": "customer_create", "parameters": {"name": "Independent customer"}},
    ]})
    result = _confirm_proposal(db, proposed["proposal"]["id"], "partial-batch")
    assert [o["status"] for o in result["outcomes"]] == ["failed", "skipped", "completed"]
    assert db.execute(text("SELECT current_selling_price FROM products WHERE id=:id"), {"id": product}).scalar_one() == Decimal("320")
    replay = _confirm_proposal(db, proposed["proposal"]["id"], "partial-batch")
    assert replay["ok"] is False
    assert [o["status"] for o in replay["outcomes"]] == ["failed", "skipped", "completed"]


def test_receipt_transfer_batch_and_outer_rollback(conversation_db):
    from app.voice_mutations import propose_operations
    from app.postgres_api import _confirm_proposal
    db, _, product = conversation_db
    shop = db.info["shop_id"]
    db.execute(text("INSERT INTO stock_locations(shop_id,name,location_type) VALUES(:shop,'Showcase','showcase'),(:shop,'Godown','storage')"), {"shop": shop})
    db.commit()
    proposal = propose_operations(db, {"operations": [
        {"action": "inventory_receive", "parameters": {"product_id": str(product), "quantity": "10", "unit": "pcs", "location": "godown"}},
        {"action": "inventory_transfer", "parameters": {"product_id": str(product), "quantity": "4", "unit": "pcs", "source": "godown", "destination": "showcase"}, "depends_on": [0]},
    ]})
    result = _confirm_proposal(db, proposal["proposal"]["id"], "receipt-transfer", commit=False)
    assert [o["status"] for o in result["outcomes"]] == ["completed", "completed"]
    total = db.execute(text("SELECT sum(quantity) FROM inventory_balances WHERE shop_id=:shop"), {"shop": shop}).scalar_one()
    assert total == Decimal("10")
    db.rollback()
    assert db.execute(text("SELECT count(*) FROM inventory_balances WHERE shop_id=:shop"), {"shop": shop}).scalar_one() == 0
    db.rollback()
    result = _confirm_proposal(db, proposal["proposal"]["id"], "receipt-transfer")
    assert result["ok"] is True
    assert db.execute(text("SELECT sum(quantity) FROM inventory_balances WHERE shop_id=:shop"), {"shop": shop}).scalar_one() == Decimal("10")


def test_voice_adapter_business_workflows(conversation_db):
    from app.voice_mutations import propose_operations
    from app.postgres_api import _confirm_proposal
    from datetime import datetime, timedelta, timezone
    db, _, product = conversation_db
    shop = db.info["shop_id"]
    db.execute(text("INSERT INTO stock_locations(shop_id,name,location_type) VALUES(:shop,'Showcase','showcase'),(:shop,'Godown','storage')"), {"shop": shop})
    db.commit()
    def run(action, parameters=None, record_id=None):
        op = {"action": action, "parameters": parameters or {}}
        if record_id:
            op["record_id"] = str(record_id)
        proposed = propose_operations(db, {"operations": [op]})
        result = _confirm_proposal(db, proposed["proposal"]["id"], str(uuid4()))
        assert result["ok"], result
        return result["outcomes"][0]["result"]
    category = run("category_create", {"name": "Voice parts"})["id"]
    new_product = run("product_create", {"name": "Voice new product", "brand": "QA", "base_unit": "pcs", "category_id": category, "current_selling_price": "12.50"})["id"]
    run("product_update", {"reorder_level": "4", "description": "Voice updated description"}, new_product)
    run("settings_update", {"shop_name": "Voice QA shop"})
    customer = run("customer_create", {"name": "Voice customer"})["id"]
    supplier = run("supplier_create", {"name": "Voice supplier"})["id"]
    run("customer_update", {"phone": "919800000001"}, customer)
    run("supplier_update", {"address": "Chennai"}, supplier)
    mapping = run("supplier_product_create", {"product_id": str(product), "quoted_price": "250"}, supplier)["id"]
    run("supplier_quote_create", {"price": "260"}, mapping)
    due = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    reminder = run("reminder_create", {"reason": "Call customer", "due_at": due})["id"]
    run("reminder_update", {"reason": "Follow up with customer"}, reminder)
    run("reminder_snooze", {"snoozed_until": due}, reminder)
    assert run("reminder_complete", record_id=reminder)["status"] == "completed"
    cancel_reminder = run("reminder_create", {"reason": "Cancel this reminder", "due_at": due})["id"]
    assert run("reminder_cancel", record_id=cancel_reminder)["status"] == "cancelled"
    request = run("request_create", {"customer_id": customer, "requested_product_text": "Fan Belt A38", "resolved_product_id": str(product), "quantity": "2"})["id"]
    run("request_update", {"status": "arrived"}, request)
    run("inventory_receive", {"product_id": str(product), "quantity": "10", "unit": "pcs", "location": "godown"})
    run("inventory_transfer", {"product_id": str(product), "quantity": "6", "unit": "pcs", "source": "godown", "destination": "showcase"})
    run("request_called", record_id=request)
    bill = run("bill_create", {"customer_id": customer, "lines": [{"product_id": str(product), "quantity": "2"}]})["id"]
    run("bill_complete", record_id=bill)
    payment = run("payment_record", {"counterparty_type": "customer", "customer_id": customer, "direction": "in", "amount": "100", "method": "cash", "paid_at": datetime.now(timezone.utc).isoformat()})["id"]
    run("payment_allocate", {"allocations": [{"bill_id": bill, "amount": "100"}]}, payment)
    run("credit_update", {"policy_type": "monthly", "limit_amount": "1000"}, customer)
    abandoned_bill = run("bill_create", {"lines": [{"product_id": new_product, "quantity": "1"}]})["id"]
    run("bill_cancel", record_id=abandoned_bill)
    undone = run("request_create", {"requested_product_text": "Voice undo request", "quantity": "1"})["id"]
    run("request_undo", record_id=undone)
    job = uuid4()
    db.execute(text("INSERT INTO import_jobs(id,shop_id,module,file_name,format,contract_version,status,row_counts) VALUES(:id,:shop,'customers','voice.csv','csv','1','ready','{}'::jsonb)"), {"id": job, "shop": shop})
    db.execute(text("INSERT INTO import_rows(shop_id,import_job_id,row_number,raw_data,normalized_data,validation_status) VALUES(:shop,:job,1,'{}'::jsonb,'{\"name\":\"Imported by voice\"}'::jsonb,'valid')"), {"shop": shop, "job": job})
    db.commit()
    assert run("import_commit", record_id=job)["status"] == "committed"
    purchase = run("purchase_create", {"supplier_id": supplier, "bill_date": datetime.now(timezone.utc).date().isoformat(), "lines": [{"product_id": str(product), "quantity": "3", "unit_cost": "250", "unit": "pcs"}]})["id"]
    run("purchase_post", record_id=purchase)
    run("customer_deactivate", record_id=customer)
    run("supplier_deactivate", record_id=supplier)
    balances = db.execute(text("SELECT l.name,b.quantity FROM inventory_balances b JOIN stock_locations l ON l.id=b.location_id WHERE b.shop_id=:shop AND b.product_id=:product"), {"shop": shop, "product": product}).all()
    assert dict(balances) == {"Godown": Decimal("4"), "Showcase": Decimal("4")}


@pytest.mark.parametrize("question,approval", [
    ("Change the belt price to 350", "confirm"),
    ("Belt vilai 350 a maathu", "sari"),
    ("பெல்ட் விலையை 350 ஆக மாற்று", "ஆமாம்"),
])
def test_multilingual_proposal_and_deterministic_approval(conversation_db, monkeypatch, question, approval):
    import json
    db, _, product = conversation_db
    def model(messages):
        assert messages[-1]["content"] == question
        return {"tool_calls": [{"id": "change1", "type": "function", "function": {
            "name": "propose_product_change", "arguments": json.dumps({"record_id": str(product), "current_selling_price": "350"})}}]}
    monkeypatch.setattr(voice, "_model", model)
    proposal = ask_munshi(AskBody(text=question), db)
    assert proposal["confirmation_required"] is True
    assert db.execute(text("SELECT current_selling_price FROM products WHERE id=:id"), {"id": product}).scalar_one() == Decimal("320")
    db.rollback()
    result = ask_munshi(AskBody(text=approval, session_id=proposal["session_id"]), db)
    assert result["ok"] is True
    assert db.execute(text("SELECT current_selling_price FROM products WHERE id=:id"), {"id": product}).scalar_one() == Decimal("350")


@pytest.fixture
def stock_shop():
    db = SessionLocal()
    shop, other = uuid4(), uuid4()
    showcase, godown, clamp, elbow, elbow_one = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
    with db.begin():
        db.execute(text("INSERT INTO shops(id,name) VALUES(:shop,'Stock shop'),(:other,'Other stock shop')"), {"shop": shop, "other": other})
        db.execute(text("""INSERT INTO stock_locations(id,shop_id,name,location_type)
            VALUES(:showcase,:shop,'Showcase','showcase'),(:godown,:shop,'Godown','storage')"""),
            {"showcase": showcase, "godown": godown, "shop": shop})
        db.execute(text("""INSERT INTO products(id,shop_id,name,brand,base_unit,size_value,size_unit) VALUES
            (:clamp,:shop,'GI clamp','Tata','pcs',NULL,NULL),(:elbow,:shop,'Elbow','Supreme','pcs',0.75,'inch'),
            (:elbow_one,:shop,'Elbow','Supreme','pcs',1,'inch')"""),
            {"clamp": clamp, "elbow": elbow, "elbow_one": elbow_one, "shop": shop})
        db.execute(text("""INSERT INTO inventory_balances(shop_id,product_id,location_id,quantity) VALUES
            (:shop,:clamp,:showcase,4),(:shop,:clamp,:godown,10),(:shop,:elbow,:showcase,6)"""),
            {"shop": shop, "clamp": clamp, "elbow": elbow, "showcase": showcase, "godown": godown})
    db.info.update(shop_id=shop, role="owner")
    yield db, other
    db.close()


def _no_provider(messages):
    import httpx
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    raise httpx.HTTPStatusError("429", request=request, response=httpx.Response(429, request=request))


@pytest.mark.parametrize("question, expected", [
    ("GI clamp எவ்ளோ இருக்கு?", "GI clamp (Tata), pcs: Showcase 4, godown 10, total 14."),
    ("முக்கால் இன்ச் எல்போ எவ்வளவு இருக்கு?", "Elbow (Supreme), pcs: Showcase 6, godown 0, total 6."),
])
def test_stock_question_answers_from_catalogue_while_groq_is_rate_limited(stock_shop, monkeypatch, question, expected):
    db, _ = stock_shop
    monkeypatch.setattr(voice, "_model", _no_provider)
    assert voice.answer(db, question, [])["reply_en"] == expected
    assert db.execute(text("SELECT count(*) FROM stock_movements WHERE shop_id=:shop"), {"shop": db.info["shop_id"]}).scalar_one() == 0


def test_stock_question_never_reads_another_shops_catalogue(stock_shop, monkeypatch):
    db, other = stock_shop
    db.info["shop_id"] = other
    monkeypatch.setattr(voice, "_model", _no_provider)
    result = voice.answer(db, "GI clamp evlo irukku", [])
    assert result["unavailable"] is True and "GI clamp" not in result["reply_en"]
