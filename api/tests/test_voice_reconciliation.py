
from copy import deepcopy

import pytest

from app.voice_reconciliation import reconcile
from app.voice_schema import (
    InterpretationSource,
    OperationStatus,
    VoiceInterpretation,
)


def make_interpretation(
    *,
    source: str,
    operations: list[dict],
    text: str = "Move 2 boxes of anchor bolt from godown to showcase.",
    session_id: str = "session-1",
) -> VoiceInterpretation:
    return VoiceInterpretation.model_validate(
        {
            "schema_version": "1.0",
            "utterance": {
                "id": "utterance-1",
                "original_text": text,
                "normalized_text": text.lower(),
                "language_code": "ta-IN",
                "stt_provider": "sarvam",
                "stt_request_id": "request-1",
            },
            "context": {
                "session_id": session_id,
                "referenced_operations": [],
                "referenced_entities": [],
            },
            "operations": operations,
            "corrections": [],
            "clarifications": [],
            "metadata": {
                "source": source,
                "model_name": None,
                "provider_name": None,
                "confidence": None,
                "warnings": [],
            },
        }
    )


def make_operation(
    *,
    operation_id: str,
    product: str = "anchor bolt",
    action: str = "move",
    quantity_type: str = "absolute",
    quantity_value: float | None = 2,
    source_location: str = "godown",
    destination_location: str = "showcase",
    status: str = "interpreted",
) -> dict:
    return {
        "id": operation_id,
        "action": action,
        "target": {
            "product_name": product,
            "variant": None,
            "product_reference": None,
            "customer": None,
            "supplier": None,
        },
        "quantity": {
            "type": quantity_type,
            "value": quantity_value,
            "unit": "box",
        },
        "source_location": source_location,
        "destination_location": destination_location,
        "unit_cost": None,
        "amount_inr": None,
        "payment_method": None,
        "policy_type": None,
        "contact_name": None,
        "phone": None,
        "whatsapp": None,
        "condition": None,
        "depends_on": [],
        "provenance": [],
        "missing_fields": [],
        "status": status,
    }


def test_matching_operations_are_merged_without_duplication():
    rules = make_interpretation(
        source="rules",
        operations=[
            make_operation(operation_id="rules-op-1"),
        ],
    )
    llm = make_interpretation(
        source="llm",
        operations=[
            make_operation(operation_id="llm-op-1"),
        ],
    )

    result = reconcile(rules, llm)

    assert result is not None
    assert len(result.operations) == 1
    assert result.operations[0].action == "move"
    assert result.metadata.source == InterpretationSource.RECONCILED


def test_quantity_conflict_requires_clarification():
    rules = make_interpretation(
        source="rules",
        operations=[
            make_operation(
                operation_id="rules-op-1",
                quantity_type="absolute",
                quantity_value=2,
            ),
        ],
    )
    llm = make_interpretation(
        source="llm",
        operations=[
            make_operation(
                operation_id="llm-op-1",
                quantity_type="absolute",
                quantity_value=5,
            ),
        ],
    )

    result = reconcile(rules, llm)

    assert result is not None
    operation = result.operations[0]

    assert operation.status == OperationStatus.NEEDS_CLARIFICATION
    assert operation.quantity.value == 2
    assert "quantity.value" in operation.missing_fields
    assert any("quantity.value" in warning for warning in result.metadata.warnings)


def test_quantity_type_conflict_preserves_valid_schema_value():
    rules = make_interpretation(
        source="rules",
        operations=[
            make_operation(
                operation_id="rules-op-1",
                quantity_type="absolute",
                quantity_value=2,
            ),
        ],
    )
    llm = make_interpretation(
        source="llm",
        operations=[
            make_operation(
                operation_id="llm-op-1",
                quantity_type="fraction",
                quantity_value=0.5,
            ),
        ],
    )

    result = reconcile(rules, llm)

    assert result is not None
    operation = result.operations[0]

    assert operation.status == OperationStatus.NEEDS_CLARIFICATION
    assert operation.quantity.type.value == "absolute"
    assert "quantity.type" in operation.missing_fields


def test_llm_only_operations_are_preserved():
    rules = make_interpretation(
        source="rules",
        operations=[
            make_operation(operation_id="rules-op-1"),
        ],
    )

    llm_operations = [
        make_operation(operation_id="llm-op-1"),
        make_operation(
            operation_id="llm-op-2",
            product="cement",
            action="sale",
            quantity_value=3,
        ),
    ]
    llm = make_interpretation(source="llm", operations=llm_operations)

    result = reconcile(rules, llm)

    assert result is not None
    assert len(result.operations) == 2
    assert any(
        operation.target.product_name == "cement"
        for operation in result.operations
    )
    assert any("additional operation" in warning for warning in result.metadata.warnings)


def test_rules_result_is_used_when_llm_is_unavailable():
    rules = make_interpretation(
        source="rules",
        operations=[make_operation(operation_id="rules-op-1")],
    )

    result = reconcile(rules, None)

    assert result is not None
    assert len(result.operations) == 1
    assert result.metadata.source == InterpretationSource.RECONCILED
    assert any("LLM interpreter unavailable" in warning for warning in result.metadata.warnings)


def test_llm_result_is_used_when_rules_are_unavailable():
    llm = make_interpretation(
        source="llm",
        operations=[make_operation(operation_id="llm-op-1")],
    )

    result = reconcile(None, llm)

    assert result is not None
    assert len(result.operations) == 1
    assert result.metadata.source == InterpretationSource.RECONCILED
    assert any("Rules interpreter unavailable" in warning for warning in result.metadata.warnings)


def test_returns_none_when_both_interpreters_are_unavailable():
    assert reconcile(None, None) is None


def test_different_utterances_are_rejected():
    rules = make_interpretation(
        source="rules",
        operations=[make_operation(operation_id="rules-op-1")],
    )
    llm = make_interpretation(
        source="llm",
        operations=[make_operation(operation_id="llm-op-1")],
        text="Sell 2 boxes of anchor bolt.",
    )

    with pytest.raises(ValueError, match="different utterances"):
        reconcile(rules, llm)


def test_different_sessions_are_rejected():
    rules = make_interpretation(
        source="rules",
        operations=[make_operation(operation_id="rules-op-1")],
    )
    llm = make_interpretation(
        source="llm",
        operations=[make_operation(operation_id="llm-op-1")],
        session_id="session-2",
    )

    with pytest.raises(ValueError, match="different sessions"):
        reconcile(rules, llm)


def test_different_products_are_not_silently_merged():
    rules = make_interpretation(
        source="rules",
        operations=[
            make_operation(operation_id="rules-op-1", product="anchor bolt"),
        ],
    )
    llm = make_interpretation(
        source="llm",
        operations=[
            make_operation(operation_id="llm-op-1", product="cement"),
        ],
    )

    result = reconcile(rules, llm)

    assert result is not None
    assert len(result.operations) == 2
    assert {op.target.product_name for op in result.operations} == {
        "anchor bolt",
        "cement",
    }


def test_unknown_rules_action_is_replaced_by_single_llm_fallback():
    rules = make_interpretation(
        source="rules",
        operations=[
            make_operation(
                operation_id="rules-op-1",
                action="unknown",
                product="anchor bolt",
            ),
        ],
    )
    llm = make_interpretation(
        source="llm",
        operations=[
            make_operation(
                operation_id="llm-op-1",
                action="move",
                product="anchor bolt",
            ),
        ],
    )

    result = reconcile(rules, llm)

    assert result is not None
    assert len(result.operations) == 1
    assert result.operations[0].action.value == "move"
    assert result.operations[0].status == OperationStatus.INTERPRETED


def test_unknown_action_does_not_merge_different_explicit_products():
    rules = make_interpretation(
        source="rules",
        operations=[
            make_operation(
                operation_id="rules-op-1",
                action="unknown",
                product="anchor bolt",
            ),
        ],
    )
    llm = make_interpretation(
        source="llm",
        operations=[
            make_operation(
                operation_id="llm-op-1",
                action="move",
                product="cement",
            ),
        ],
    )

    result = reconcile(rules, llm)

    assert result is not None
    assert len(result.operations) == 2
