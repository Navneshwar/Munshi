from app import voice_rules_adapter
from app.voice_schema import (
    InterpretationSource,
    OperationAction,
    QuantityType,
    ReferenceType,
)


def test_rules_adapter_converts_move(monkeypatch):
    monkeypatch.setattr(
        voice_rules_adapter.parser_rules,
        "normalise",
        lambda text: text.lower(),
    )
    monkeypatch.setattr(
        voice_rules_adapter.parser_rules,
        "parse",
        lambda *args, **kwargs: {
            "intent": "move",
            "item": "anchor bolt",
            "size": "8mm",
            "qty": 2,
            "unit_cost": None,
            "amount_inr": None,
            "method": None,
            "policy_type": None,
            "from": "godown",
            "to": "showcase",
            "customer": None,
            "supplier": None,
            "contact_name": None,
            "phone": None,
            "whatsapp": None,
        },
    )

    result = voice_rules_adapter.interpret(
        "Move 2 boxes of 8mm anchor bolt",
        session_id="session-1",
    )

    assert result.metadata.source == InterpretationSource.RULES
    assert len(result.operations) == 1

    operation = result.operations[0]
    assert operation.action == OperationAction.MOVE
    assert operation.target.product_name == "anchor bolt"
    assert operation.target.variant == "8mm"
    assert operation.quantity.type == QuantityType.ABSOLUTE
    assert operation.quantity.value == 2
    assert operation.source_location == "godown"
    assert operation.destination_location == "showcase"
    assert result.context.session_id == "session-1"


def test_rules_adapter_keeps_unknown_intent(monkeypatch):
    monkeypatch.setattr(
        voice_rules_adapter.parser_rules,
        "normalise",
        lambda text: text,
    )
    monkeypatch.setattr(
        voice_rules_adapter.parser_rules,
        "parse",
        lambda *args, **kwargs: {"intent": "not-a-real-intent"},
    )

    result = voice_rules_adapter.interpret("Some unclear utterance")

    assert result.operations[0].action == OperationAction.UNKNOWN


def test_rules_adapter_does_not_invent_quantity(monkeypatch):
    monkeypatch.setattr(
        voice_rules_adapter.parser_rules,
        "normalise",
        lambda text: text,
    )
    monkeypatch.setattr(
        voice_rules_adapter.parser_rules,
        "parse",
        lambda *args, **kwargs: {
            "intent": "ask_stock",
            "qty": None,
        },
    )

    result = voice_rules_adapter.interpret("How much stock is available?")

    quantity = result.operations[0].quantity
    assert quantity.type == QuantityType.UNSPECIFIED
    assert quantity.value is None


def test_rules_adapter_preserves_customer_reference(monkeypatch):
    monkeypatch.setattr(
        voice_rules_adapter.parser_rules,
        "normalise",
        lambda text: text,
    )
    monkeypatch.setattr(
        voice_rules_adapter.parser_rules,
        "parse",
        lambda *args, **kwargs: {
            "intent": "ask_balance",
            "customer": "Ravi",
        },
    )

    result = voice_rules_adapter.interpret("What does Ravi owe?")

    customer = result.operations[0].target.customer
    assert customer is not None
    assert customer.value == "Ravi"
    assert customer.reference_type == ReferenceType.EXPLICIT


def test_rules_adapter_rejects_empty_text():
    try:
        voice_rules_adapter.interpret("   ")
    except ValueError as exc:
        assert "empty" in str(exc).lower()
    else:
        raise AssertionError("Expected empty text to be rejected")