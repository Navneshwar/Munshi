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
    shop, other, product = uuid4(), uuid4(), uuid4()
    with db.begin():
        db.execute(text("INSERT INTO shops(id,name) VALUES(:shop,'Conversation shop'),(:other,'Other shop')"), {"shop": shop, "other": other})
        db.execute(text("""INSERT INTO products(id,shop_id,name,base_unit,current_selling_price)
            VALUES(:product,:shop,'Fan Belt A38','pcs',320)"""), {"product": product, "shop": shop})
    db.info.update(shop_id=shop, user_id=uuid4(), role="owner")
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
