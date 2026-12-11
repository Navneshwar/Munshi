from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException

from app import voice_conversation as voice


def test_tools_require_shop_and_reject_arbitrary_commands():
    with pytest.raises(HTTPException):
        voice.execute_tool(SimpleNamespace(info={}), "stock", {})
    with pytest.raises(ValueError):
        voice.execute_tool(SimpleNamespace(info={"shop_id": uuid4()}), "execute_sql", {"sql": "DROP TABLE products"})
    with pytest.raises(ValueError):
        voice.ToolArguments.model_validate({"shop_id": str(uuid4())})


@pytest.mark.parametrize("tool", ["bill_payments", "supplier_products", "supplier_quotes", "request_history", "reminder_history"])
def test_history_tools_require_explicit_record(tool):
    with pytest.raises(ValueError, match="record_id is required"):
        voice.execute_tool(SimpleNamespace(info={"shop_id": uuid4()}), tool, {})


def test_payment_query_reuses_service(monkeypatch):
    from app.modules.payments import service
    fetch = Mock(return_value=[{"amount": "250.00"}])
    monkeypatch.setattr(service, "list_payments", fetch)
    db = SimpleNamespace(info={"shop_id": uuid4()})
    assert voice.execute_tool(db, "payments", {}) == [{"amount": "250.00"}]
    fetch.assert_called_once_with(db, limit=50)


def test_profit_uses_decimal_cost_and_leaves_unknown_cost_unknown(monkeypatch):
    from app.modules.product_intelligence import service
    product = {"avg_purchase_cost": Decimal("250.10"), "current_selling_price": Decimal("320.20"),
               "stock_investment": {"unknown_cost_quantity": 0}}
    monkeypatch.setattr(service, "product_information", lambda *a: product)
    db = SimpleNamespace(info={"shop_id": uuid4()})
    args = {"record_id": str(uuid4()), "quantity": "10", "selling_price": "320"}
    result = voice.execute_tool(db, "profit_estimate", args)
    assert result["estimated_gross_profit"] == Decimal("699.00")
    assert result["estimated_revenue"] == Decimal("3200")
    assert result["estimated_gross_margin_percent"] == Decimal("21.84")
    assert product["current_selling_price"] == Decimal("320.20")
    product["stock_investment"]["unknown_cost_quantity"] = 1
    assert voice.execute_tool(db, "profit_estimate", args)["estimated_gross_profit"] is None


def test_tool_loop_returns_verified_data_and_releases_transaction(monkeypatch):
    call = {"id": "call1", "type": "function", "function": {"name": "stock", "arguments": '{"query":"bolt"}'}}
    replies = iter([{"tool_calls": [call]}, {"content": "Five bolts in Showcase."}])
    monkeypatch.setattr(voice, "_model", lambda messages: next(replies))
    seen = []
    monkeypatch.setattr(voice, "execute_tool", lambda db, name, raw: seen.append((name, raw)) or {"showcase": 5})
    db = Mock()
    result = voice.answer(db, "bolt stock?", [])
    assert seen == [("stock", {"query": "bolt"})]
    assert result["sources"] == ["stock"]
    db.rollback.assert_called_once()


def test_provider_failure_is_truthful(monkeypatch):
    def unavailable(messages):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(voice, "_model", unavailable)
    result = voice.answer(Mock(), "stock?", [])
    assert result["unavailable"] is True


def test_model_cannot_answer_business_facts_without_tools(monkeypatch):
    monkeypatch.setattr(voice, "_model", lambda messages: {"content": "Sales were 1 million."})
    assert "1 million" not in voice.answer(Mock(), "sales?", [])["reply_en"]


def test_model_tool_loop_is_bounded(monkeypatch):
    calls = [{"id": f"c{i}", "function": {"name": "stock", "arguments": "{}"}} for i in range(5)]
    monkeypatch.setattr(voice, "_model", lambda messages: {"tool_calls": calls})
    execute = Mock()
    monkeypatch.setattr(voice, "execute_tool", execute)
    voice.answer(Mock(), "everything?", [])
    execute.assert_not_called()


@pytest.mark.parametrize("question", ["List all my stocks.", "Show my stock list", "என்னோட stock list எல்லாத்தையும் எனக்கு display பண்ணு."])
def test_stock_list_never_needs_provider(question, monkeypatch):
    from app import postgres_api
    monkeypatch.setattr(postgres_api, "inventory_list", lambda *a: [{"name": "Belt", "brand": "OEM", "unit": "pcs", "showcase": 4, "godown": 8, "total": 12}])
    monkeypatch.setattr(voice, "_model", lambda *a: pytest.fail("list must work without provider"))
    result = voice.answer(Mock(), question, [])
    assert "Showcase 4, Godown 8; total 12 pcs" in result["reply_en"]
    assert "|" not in result["reply_en"]


@pytest.mark.parametrize("question", ["No, make it 15", "Actually change it to 15"])
def test_correction_never_becomes_an_additional_receipt(question, monkeypatch):
    monkeypatch.setattr(voice, "execute_tool", lambda *a: [])
    monkeypatch.setattr(voice, "_model", lambda *a: pytest.fail("must clarify before interpreting another mutation"))
    result = voice.answer(Mock(), question, [])
    assert "not added or changed any stock" in result["reply_en"]


def test_weather_question_gets_clear_scope_reply(monkeypatch):
    monkeypatch.setattr(voice, "_model", lambda *a: pytest.fail("no weather provider"))
    assert "weather service" in voice.answer(Mock(), "What is the weather?", [])["reply_en"]


def test_markdown_table_becomes_plain_speech_without_changing_quantities():
    result = voice.plain_reply("| Product | Stock |\n|---|---|\n| **Belt A38** | 12 |")
    assert result == "Product: Belt A38; Stock: 12"
    assert "|" not in result
