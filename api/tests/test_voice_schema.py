
"""Tests for Munshi's canonical voice interpretation schema."""

import pytest
from pydantic import ValidationError

from app.voice_schema import (
    Clarification,
    ClarificationStatus,
    ConditionOperator,
    CorrectionType,
    InterpretationContext,
    InterpretationMetadata,
    InterpretationSource,
    Operation,
    OperationAction,
    OperationCondition,
    OperationCorrection,
    OperationStatus,
    Quantity,
    QuantityType,
    ReferenceType,
    EntityReference,
    Utterance,
    VoiceInterpretation,
)


def make_utterance(
    original_text: str = "2 box anchor bolt move pannidu",
    normalized_text: str = "2 box anchor bolt move pannidu",
) -> Utterance:
    return Utterance(
        id="utterance-001",
        original_text=original_text,
        normalized_text=normalized_text,
        language_code="ta-IN",
        stt_provider="sarvam",
        stt_request_id="sarvam-request-001",
    )


def make_metadata(
    source: InterpretationSource = InterpretationSource.RULES,
) -> InterpretationMetadata:
    return InterpretationMetadata(
        source=source,
        provider_name="test-provider",
        confidence=0.95,
    )


def make_operation(
    operation_id: str = "operation-001",
    action: OperationAction = OperationAction.MOVE,
    **overrides,
) -> Operation:
    values = {
        "id": operation_id,
        "action": action,
        "target": {
            "product_name": "Anchor bolt",
            "product_reference": {
                "entity_type": "product",
                "value": "Anchor bolt",
                "reference_type": ReferenceType.EXPLICIT,
            },
        },
        "quantity": {
            "type": QuantityType.ABSOLUTE,
            "value": 2,
            "unit": "box",
        },
        "source_location": "godown",
        "destination_location": "showcase",
    }
    values.update(overrides)
    return Operation(**values)


def make_interpretation(
    operations=None,
    corrections=None,
    clarifications=None,
    context=None,
):
    return VoiceInterpretation(
        utterance=make_utterance(),
        context=context or InterpretationContext(session_id="session-001"),
        operations=operations if operations is not None else [
            make_operation()
        ],
        corrections=corrections or [],
        clarifications=clarifications or [],
        metadata=make_metadata(),
    )


# ---------------------------------------------------------------------
# Utterance tests
# ---------------------------------------------------------------------


def test_original_and_normalized_transcripts_are_preserved():
    utterance = make_utterance(
        original_text="Anchor bolt எவ்வளோ இருக்கு?",
        normalized_text="anchor bolt evvalo irukku",
    )

    assert utterance.original_text == "Anchor bolt எவ்வளோ இருக்கு?"
    assert utterance.normalized_text == "anchor bolt evvalo irukku"
    assert utterance.stt_provider == "sarvam"


def test_empty_original_transcript_is_rejected():
    with pytest.raises(ValidationError):
        make_utterance(original_text="")


# ---------------------------------------------------------------------
# Quantity tests
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("quantity_type", "value", "unit"),
    [
        (QuantityType.ABSOLUTE, 2, "box"),
        (QuantityType.FRACTION, 0.5, "box"),
        (QuantityType.ALL, None, "box"),
        (QuantityType.REMAINING, None, "box"),
        (QuantityType.UNSPECIFIED, None, None),
    ],
)
def test_valid_quantity_types(quantity_type, value, unit):
    quantity = Quantity(
        type=quantity_type,
        value=value,
        unit=unit,
    )

    assert quantity.type == quantity_type
    assert quantity.value == value


def test_absolute_quantity_requires_value():
    with pytest.raises(ValidationError):
        Quantity(type=QuantityType.ABSOLUTE)


def test_fraction_must_not_exceed_one():
    with pytest.raises(ValidationError):
        Quantity(
            type=QuantityType.FRACTION,
            value=1.5,
        )


def test_fraction_must_be_positive():
    with pytest.raises(ValidationError):
        Quantity(
            type=QuantityType.FRACTION,
            value=0,
        )


def test_all_quantity_must_not_have_numeric_value():
    with pytest.raises(ValidationError):
        Quantity(
            type=QuantityType.ALL,
            value=5,
        )


def test_remaining_quantity_must_not_have_numeric_value():
    with pytest.raises(ValidationError):
        Quantity(
            type=QuantityType.REMAINING,
            value=5,
        )


def test_unspecified_quantity_must_not_have_numeric_value():
    with pytest.raises(ValidationError):
        Quantity(
            type=QuantityType.UNSPECIFIED,
            value=3,
        )


# ---------------------------------------------------------------------
# Operation tests
# ---------------------------------------------------------------------


def test_valid_move_operation():
    operation = make_operation()

    assert operation.action == OperationAction.MOVE
    assert operation.source_location == "godown"
    assert operation.destination_location == "showcase"
    assert operation.quantity.value == 2


def test_operation_cannot_depend_on_itself():
    with pytest.raises(ValidationError):
        make_operation(depends_on=["operation-001"])


def test_duplicate_dependencies_are_rejected():
    with pytest.raises(ValidationError):
        make_operation(
            depends_on=["operation-002", "operation-002"]
        )


def test_move_cannot_have_same_source_and_destination():
    with pytest.raises(ValidationError):
        make_operation(
            source_location="godown",
            destination_location="godown",
        )


def test_unknown_operation_fields_are_rejected():
    with pytest.raises(ValidationError):
        make_operation(untrusted_execution_command="delete inventory")


# ---------------------------------------------------------------------
# Conditions
# ---------------------------------------------------------------------


def test_valid_stock_condition():
    condition = OperationCondition(
        field="stock_quantity",
        operator=ConditionOperator.LT,
        value=10,
    )

    assert condition.field == "stock_quantity"
    assert condition.operator == ConditionOperator.LT
    assert condition.value == 10


# ---------------------------------------------------------------------
# Interpretation tests
# ---------------------------------------------------------------------


def test_valid_single_operation_interpretation():
    interpretation = make_interpretation()

    assert len(interpretation.operations) == 1
    assert interpretation.operations[0].id == "operation-001"
    assert interpretation.schema_version == "1.0"


def test_multiple_independent_operations_are_valid():
    first = make_operation(operation_id="operation-001")

    second = make_operation(
        operation_id="operation-002",
        action=OperationAction.ASK_STOCK,
        quantity=Quantity(),
        source_location=None,
        destination_location=None,
    )

    interpretation = make_interpretation(
        operations=[first, second]
    )

    assert len(interpretation.operations) == 2


def test_duplicate_operation_ids_are_rejected():
    first = make_operation(operation_id="duplicate")
    second = make_operation(operation_id="duplicate")

    with pytest.raises(ValidationError):
        make_interpretation(operations=[first, second])


def test_unknown_dependency_is_rejected():
    operation = make_operation(
        depends_on=["operation-does-not-exist"]
    )

    with pytest.raises(ValidationError):
        make_interpretation(operations=[operation])


def test_valid_dependency_is_accepted():
    first = make_operation(operation_id="operation-001")

    second = make_operation(
        operation_id="operation-002",
        depends_on=["operation-001"],
    )

    interpretation = make_interpretation(
        operations=[first, second]
    )

    assert interpretation.operations[1].depends_on == [
        "operation-001"
    ]


def test_dependency_cycle_is_rejected():
    first = make_operation(
        operation_id="operation-001",
        depends_on=["operation-002"],
    )

    second = make_operation(
        operation_id="operation-002",
        depends_on=["operation-001"],
    )

    with pytest.raises(ValidationError, match="cycle"):
        make_interpretation(operations=[first, second])


# ---------------------------------------------------------------------
# Correction tests
# ---------------------------------------------------------------------


def test_correction_can_reference_previous_session_operation():
    correction = OperationCorrection(
        target_operation_id="previous-operation-001",
        correction_type=CorrectionType.MODIFY,
        corrected_fields={"quantity": 3},
    )

    interpretation = make_interpretation(
        corrections=[correction],
        context=InterpretationContext(
            session_id="session-001",
            referenced_operations=["previous-operation-001"],
        ),
    )

    assert interpretation.corrections[0].target_operation_id == (
        "previous-operation-001"
    )


def test_correction_cannot_reference_unknown_operation():
    correction = OperationCorrection(
        target_operation_id="unknown-operation",
        correction_type=CorrectionType.CANCEL,
    )

    with pytest.raises(ValidationError, match="unknown operation"):
        make_interpretation(corrections=[correction])


def test_replace_correction_requires_replacement_operation():
    with pytest.raises(ValidationError):
        OperationCorrection(
            target_operation_id="operation-001",
            correction_type=CorrectionType.REPLACE,
        )


def test_modify_correction_does_not_accept_replacement_operation():
    with pytest.raises(ValidationError):
        OperationCorrection(
            target_operation_id="operation-001",
            correction_type=CorrectionType.MODIFY,
            replacement_operation=make_operation(
                operation_id="operation-002"
            ),
        )


# ---------------------------------------------------------------------
# Clarification tests
# ---------------------------------------------------------------------


def test_valid_clarification():
    clarification = Clarification(
        id="clarification-001",
        operation_id="operation-001",
        requested_fields=["quantity"],
        question="How many boxes?",
        reason="Quantity was not specified.",
        status=ClarificationStatus.OPEN,
    )

    interpretation = make_interpretation(
        clarifications=[clarification]
    )

    assert interpretation.clarifications[0].status == (
        ClarificationStatus.OPEN
    )


def test_clarification_cannot_reference_unknown_operation():
    clarification = Clarification(
        id="clarification-001",
        operation_id="unknown-operation",
        requested_fields=["quantity"],
        question="How many boxes?",
        reason="Quantity is missing.",
    )

    with pytest.raises(ValidationError, match="unknown operation"):
        make_interpretation(clarifications=[clarification])


def test_clarification_requires_requested_fields():
    with pytest.raises(ValidationError):
        Clarification(
            id="clarification-001",
            operation_id="operation-001",
            requested_fields=[],
            question="How many boxes?",
            reason="Quantity is missing.",
        )


# ---------------------------------------------------------------------
# Serialization tests
# ---------------------------------------------------------------------


def test_interpretation_can_be_serialized_to_json():
    interpretation = make_interpretation()

    serialized = interpretation.model_dump(mode="json")

    assert serialized["schema_version"] == "1.0"
    assert serialized["utterance"]["original_text"]
    assert serialized["utterance"]["normalized_text"]
    assert serialized["operations"][0]["action"] == "move"


def test_interpretation_can_be_reconstructed_from_json():
    original = make_interpretation()

    serialized = original.model_dump(mode="json")
    reconstructed = VoiceInterpretation.model_validate(serialized)

    assert reconstructed == original
