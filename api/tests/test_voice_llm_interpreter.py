from app import voice_llm_interpreter
from app.voice_schema import (
    InterpretationSource,
    OperationAction,
    QuantityType,
)


def mock_llm(monkeypatch, response):
    monkeypatch.setattr(
        voice_llm_interpreter.parser_llm,
        "_chat",
        lambda system, payload: response,
    )
    monkeypatch.setattr(
        voice_llm_interpreter.parser_llm,
        "normalise",
        lambda text: text.lower(),
    )


def test_llm_interprets_multiple_operations(monkeypatch):
    mock_llm(
        monkeypatch,
        {
            "operations": [
                {
                    "id": "first",
                    "action": "ask_stock",
                    "item": "anchor bolt",
                    "quantity": {"type": "unspecified"},
                },
                {
                    "id": "second",
                    "action": "move",
                    "item": "cement",
                    "quantity": {
                        "type": "absolute",
                        "value": 5,
                        "unit": "bags",
                    },
                    "source_location": "godown",
                    "destination_location": "showcase",
                },
            ]
        },
    )

    result = voice_llm_interpreter.interpret(
        "Check anchor bolt stock and move 5 bags of cement to showcase"
    )

    assert result is not None
    assert result.metadata.source == InterpretationSource.LLM
    assert len(result.operations) == 2
    assert result.operations[0].action == OperationAction.ASK_STOCK
    assert result.operations[1].action == OperationAction.MOVE
    assert result.operations[1].quantity.value == 5


def test_llm_preserves_all_quantity_semantics(monkeypatch):
    mock_llm(
        monkeypatch,
        {
            "operations": [
                {
                    "id": "all-stock",
                    "action": "move",
                    "item": "cement",
                    "quantity": {"type": "all", "value": None},
                    "source_location": "godown",
                    "destination_location": "showcase",
                },
                {
                    "id": "remaining-stock",
                    "action": "move",
                    "item": "sand",
                    "quantity": {"type": "remaining", "value": None},
                    "source_location": "godown",
                    "destination_location": "showcase",
                },
            ]
        },
    )

    result = voice_llm_interpreter.interpret("Move all cement and remaining sand")

    assert result is not None
    assert result.operations[0].quantity.type == QuantityType.ALL
    assert result.operations[1].quantity.type == QuantityType.REMAINING


def test_llm_rejects_unknown_customer(monkeypatch):
    mock_llm(
        monkeypatch,
        {
            "operations": [
                {
                    "id": "payment",
                    "action": "record_payment",
                    "customer": "Unknown Person",
                    "quantity": {"type": "unspecified"},
                }
            ]
        },
    )

    result = voice_llm_interpreter.interpret(
        "Unknown Person paid",
        customers=["Ravi"],
    )

    assert result is not None
    assert result.operations[0].target.customer is None


def test_llm_maps_dependencies(monkeypatch):
    mock_llm(
        monkeypatch,
        {
            "operations": [
                {
                    "id": "check",
                    "action": "ask_stock",
                    "item": "cement",
                    "quantity": {"type": "unspecified"},
                    "depends_on": [],
                },
                {
                    "id": "order",
                    "action": "send_order",
                    "item": "cement",
                    "quantity": {"type": "absolute", "value": 5},
                    "depends_on": ["check"],
                },
            ]
        },
    )

    result = voice_llm_interpreter.interpret(
        "Check cement stock, then prepare an order"
    )

    assert result is not None
    assert len(result.operations[1].depends_on) == 1
    assert result.operations[1].depends_on[0] == result.operations[0].id


def test_llm_rejects_unknown_dependency(monkeypatch):
    mock_llm(
        monkeypatch,
        {
            "operations": [
                {
                    "id": "order",
                    "action": "send_order",
                    "quantity": {"type": "unspecified"},
                    "depends_on": ["missing-operation"],
                }
            ]
        },
    )

    result = voice_llm_interpreter.interpret("Prepare an order")

    assert result is None


def test_llm_returns_none_when_provider_fails(monkeypatch):
    monkeypatch.setattr(
        voice_llm_interpreter.parser_llm,
        "_chat",
        lambda system, payload: None,
    )

    result = voice_llm_interpreter.interpret("Move cement")

    assert result is None


def test_llm_rejects_invalid_dependency_cycle(monkeypatch):
    mock_llm(
        monkeypatch,
        {
            "operations": [
                {
                    "id": "a",
                    "action": "ask_stock",
                    "depends_on": ["b"],
                },
                {
                    "id": "b",
                    "action": "send_order",
                    "depends_on": ["a"],
                },
            ]
        },
    )

    result = voice_llm_interpreter.interpret("Check stock and order")

    assert result is None