from app import parser_llm, parser_rules
from app.evaluator_flows import evaluator_flows


def parse(text, pending=False):
    return parser_rules.parse(text, pending, ["Ravi"], ["Gopal"])


def test_finance_and_balance_evaluator_phrases_have_dedicated_intents():
    assert parse("show my business capital")["intent"] == "ask_finance"
    assert parse("show customer receivables")["intent"] == "ask_balances_summary"
    assert parse("what do I owe suppliers")["intent"] == "ask_balances_summary"


def test_finance_parser_keeps_regular_business_reports_compatible():
    assert parse("show profit this month")["intent"] == "ask_business"


def test_invalid_voice_quantities_are_rejected_before_proposal():
    negative = parse("move -1 pcs fuse from godown to showcase")
    decimal = parse("move 1.5 pcs fuse from godown to showcase")
    assert negative["intent"] == decimal["intent"] == "move"
    assert negative["qty_invalid"] and decimal["qty_invalid"]
    assert negative["qty"] is None and decimal["qty"] is None


def test_valid_whole_quantity_still_parses():
    result = parse("move 5 pcs fuse from godown to showcase")
    assert result["intent"] == "move"
    assert result["qty"] == 5 and not result["qty_invalid"]


def test_direct_pay_language_enters_payment_flow():
    result = parse("pay 500 to supplier Gopal")
    assert result["intent"] == "record_payment"
    assert result["amount_inr"] == 500.0


def test_malformed_quantity_does_not_become_a_sale_quantity():
    result = parse("sell 1.5 Fuse 10A")
    assert result["intent"] == "sale"
    assert result["qty"] is None and result["qty_invalid"]


def test_llm_quantity_cleaning_rejects_fractional_quantities():
    cleaned = parser_llm.clean({"intent": "move", "qty": 1.5}, False, [], [])
    assert cleaned["qty"] is None and cleaned["qty_invalid"]


def test_evaluator_catalogue_has_broad_unique_questions():
    flows = evaluator_flows()
    assert len(flows) == 120
    assert len({flow["question"] for flow in flows}) == len(flows)
    assert {flow["category"] for flow in flows} >= {"finance", "balances", "payments", "safety"}
