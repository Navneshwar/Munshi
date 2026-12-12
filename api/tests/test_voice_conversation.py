import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException

from app import voice_conversation as voice


@pytest.fixture(autouse=True)
def empty_catalogue(monkeypatch):
    """These tests use a Mock db: the rule-based stock shortcut finds no product and hands over to the model."""
    from app import postgres_api
    monkeypatch.setattr(postgres_api, "_find_product", lambda *a: (None, []))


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
    assert db.rollback.call_count == 2  # after the rule-based catalogue lookup, and after the tool read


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


GI = {"id": "p1", "name": "GI clamp", "brand": "Tata", "unit": "pcs", "showcase": 4, "godown": 10, "total": 14}


def _rate_limited(messages):
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    raise httpx.HTTPStatusError("429", request=request, response=httpx.Response(429, request=request, headers={"retry-after": "7"}))


@pytest.mark.parametrize("question", ["GI clamp எவ்ளோ இருக்கு?", "GI clamp stock evlo?",
                                      "GI clamp stock irukka?", "Show GI clamp stock."])
def test_one_item_stock_question_needs_no_llm_even_when_rate_limited(question, monkeypatch):
    from app import postgres_api
    monkeypatch.setattr(postgres_api, "_find_product", lambda db, item, *a: ({"id": "p1"}, []) if item == "gi clamp" else (None, []))
    monkeypatch.setattr(postgres_api, "inventory_list", lambda *a: [GI])
    monkeypatch.setattr(voice, "_model", _rate_limited)
    result = voice.answer(Mock(), question, [])
    assert "GI clamp (Tata), pcs: Showcase 4, godown 10, total 14." == result["reply_en"]
    assert not result.get("unavailable")


def test_ambiguous_stock_question_lists_candidates_and_never_picks(monkeypatch):
    from app import postgres_api
    candidates = [{"id": "a", "name": "GI clamp 1 inch", "brand": "Tata"}, {"id": "b", "name": "GI clamp 3/4 inch", "brand": None}]
    monkeypatch.setattr(postgres_api, "_find_product", lambda *a: (None, candidates))
    monkeypatch.setattr(voice, "_model", lambda *a: pytest.fail("clarification must not need the provider"))
    result = voice.answer(Mock(), "GI clamp evlo irukku", [])
    assert result["reply_en"] == "Which one?\nGI clamp 1 inch (Tata)\nGI clamp 3/4 inch (brand not recorded)"


@pytest.mark.parametrize("question", ["GI clamp evlo vilai?", "how much profit did I make this month"])
def test_price_and_profit_questions_are_not_answered_as_stock(question, monkeypatch):
    from app import postgres_api
    monkeypatch.setattr(postgres_api, "_find_product", lambda *a: ({"id": "p1"}, []))
    monkeypatch.setattr(postgres_api, "inventory_list", lambda *a: [GI])
    monkeypatch.setattr(voice, "_model", _rate_limited)
    result = voice.answer(Mock(), question, [])
    assert result["unavailable"] is True and "Showcase" not in result["reply_en"]
    assert "shorter" not in result["reply_en"]


def _capture_groq(monkeypatch, responses):
    """Fake Groq: records each request body; returns the given (status, headers) in order, then 200s."""
    sent, queue = [], list(responses)
    def post(url, **kwargs):
        sent.append(kwargs["json"])
        status, headers = queue.pop(0) if queue else (200, {})
        request = httpx.Request("POST", url)
        return httpx.Response(status, headers=headers, request=request,
                              json={"choices": [{"message": {"content": "ok"}}]})
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(voice.httpx, "post", post)
    monkeypatch.setattr(voice.time, "sleep", lambda seconds: None)
    return sent


def _tool_names(body):
    return {tool["function"]["name"] for tool in body["tools"]}


@pytest.mark.parametrize("question", ["which customers owe me the most?", "நேத்து என்ன விற்பனை ஆச்சு?"])
def test_read_question_sends_no_change_tools_and_stays_under_token_budget(question, monkeypatch):
    sent = _capture_groq(monkeypatch, [])
    voice._model([{"role": "system", "content": voice.SYSTEM}, {"role": "user", "content": question}])
    names = _tool_names(sent[0])
    assert not names & {"propose_operations", "propose_product_change", "prepare_export", *voice.WRITE_TOOLS}
    assert {"search_products", "stock", "customer_balance", "finance_summary"} <= names
    request_chars = len(json.dumps(sent[0]["tools"])) + len(voice.SYSTEM)
    assert request_chars // 4 <= 3300  # free tier is ~8k tokens/minute; a 2-call question must fit


@pytest.mark.parametrize("question", ["GI clamp price-a 50 aakku", "Kumar paid 500 cash", "export my customers"])
def test_change_question_gets_change_tools(question, monkeypatch):
    sent = _capture_groq(monkeypatch, [])
    voice._model([{"role": "user", "content": question}])
    assert {"propose_operations", "propose_product_change", "prepare_export", "operation_schema"} <= _tool_names(sent[0])


def test_tool_schemas_drop_pydantic_noise_but_keep_required_fields(monkeypatch):
    sent = _capture_groq(monkeypatch, [])
    voice._model([{"role": "user", "content": "change GI clamp price"}])
    text = json.dumps(sent[0]["tools"])
    assert '"title"' not in text and '{"type": "null"}' not in text
    change = next(t for t in sent[0]["tools"] if t["function"]["name"] == "propose_product_change")
    assert change["function"]["parameters"]["required"] == ["record_id"]


def test_short_retry_after_429_is_retried_once(monkeypatch):
    sent = _capture_groq(monkeypatch, [(429, {"retry-after": "2"})])
    assert voice._model([{"role": "user", "content": "sales?"}]) == {"content": "ok"}
    assert len(sent) == 2


def test_long_retry_after_fails_fast(monkeypatch):
    sent = _capture_groq(monkeypatch, [(429, {"retry-after": "60"})])
    with pytest.raises(httpx.HTTPStatusError):
        voice._model([{"role": "user", "content": "sales?"}])
    assert len(sent) == 1


def test_change_rules_are_only_sent_for_change_questions(monkeypatch):
    seen = []
    monkeypatch.setattr(voice, "_model", lambda messages: seen.append(messages[0]["content"]) or {"content": "Which one?"})
    voice.answer(Mock(), "which customers owe me the most?", [])
    voice.answer(Mock(), "Kumar paid 500 cash", [])
    assert "receipt_correct" not in seen[0] and "receipt_correct" in seen[1]


def test_a_large_tool_result_is_trimmed_for_the_model_not_thrown_away():
    rows = [{"id": f"p{i}", "shop_id": "s", "name": f"Item {i}", "showcase": "4.000", "showcase_quantity": "4.000",
             "created_at": "2026-12-12 16:14:58.139+00:00", "note": "x" * 300} for i in range(200)]
    data = json.loads(voice.for_model("stock", rows))
    assert "error" not in data
    assert 0 < len(data["rows"]) < 200 and data["rows_shown"].startswith(f"{len(data['rows'])} of 200")
    first = data["rows"][0]
    assert first["showcase"] == 4 and "showcase_quantity" not in first and "shop_id" not in first and "created_at" not in first
    assert len(json.dumps(data, ensure_ascii=False)) <= voice.MODEL_RESULT_LIMIT


def test_sales_for_the_model_lists_unsold_products_and_drops_bill_rows():
    result = {"total_sales_inr": "100.00", "bills": [{"id": i, "grand_total": "10.00"} for i in range(500)],
              "product_performance": [{"product_id": "a", "product_name": "Fan belt", "units_sold": "3.000"},
                                      {"product_id": "b", "product_name": "Timing belt", "units_sold": "0.000"}]}
    data = json.loads(voice.for_model("sales", result))
    assert data["unsold_products"] == ["Timing belt"]
    assert "bills" not in data and len(data["product_performance"]) == 2


def test_detail_lists_inside_rows_are_cut_before_the_rows():
    suppliers = [{"id": f"s{i}", "name": f"Supplier {i}", "items": [{"id": f"i{j}", "label": "y" * 200} for j in range(40)]}
                 for i in range(3)]
    data = json.loads(voice.for_model("suppliers", suppliers))
    assert len(data["rows"]) == 3 and data["rows"][0]["items_shown"] == "3 of 40"


def test_an_answer_without_any_tool_gets_one_nudge_to_look_it_up(monkeypatch):
    replies = iter([
        {"content": "I need more details."},
        {"tool_calls": [{"id": "c1", "function": {"name": "sales", "arguments": '{"days": 7}'}}]},
        {"content": "Last week you sold 50,471 rupees."},
    ])
    sent = []
    monkeypatch.setattr(voice, "_model", lambda messages: sent.append(list(messages)) or next(replies))
    monkeypatch.setattr(voice, "execute_tool", lambda db, name, raw: {"total_sales_inr": "50471.00"})
    result = voice.answer(Mock(), "Last week evlo vittaan?", [])
    assert result["reply_en"] == "Last week you sold 50,471 rupees."
    assert "Use the tools" in sent[1][-1]["content"]


def test_a_real_clarifying_question_is_not_nudged(monkeypatch):
    calls = []
    monkeypatch.setattr(voice, "_model", lambda messages: calls.append(1) or {"content": "Which brand of fan belt?"})
    assert voice.answer(Mock(), "fan belt price", [])["reply_en"] == "Which brand of fan belt?"
    assert len(calls) == 1


def test_finance_summary_can_cover_the_last_n_days(monkeypatch):
    from app.modules.finance import service as finance
    seen = {}
    monkeypatch.setattr(finance, "summary", lambda db, year, month, all_time=False, days=None: seen.update(days=days) or {"ok": 1})
    voice.execute_tool(SimpleNamespace(info={"shop_id": uuid4()}), "finance_summary", {"days": 7})
    assert seen["days"] == 7


def test_the_spoken_tamil_line_is_split_from_the_shown_answer():
    assert voice.split_spoken("Last week sales were 50,471 rupees.\nSPOKEN: போன வாரம் 50,471 ரூபாய்க்கு விற்றோம்.") == (
        "போன வாரம் 50,471 ரூபாய்க்கு விற்றோம்.", "Last week sales were 50,471 rupees.")
    assert voice.split_spoken("No spoken line here.") == ("", "No spoken line here.")
