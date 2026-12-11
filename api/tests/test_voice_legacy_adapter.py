
import pytest

from app.voice_legacy_adapter import adapt_execution_plan
from app.voice_planner import build_execution_plan
from app.voice_schema import (
    EntityReference,
    InterpretationContext,
    InterpretationMetadata,
    InterpretationSource,
    Operation,
    OperationAction,
    OperationCondition,
    OperationStatus,
    Quantity,
    QuantityType,
    ReferenceType,
    Utterance,
    VoiceInterpretation,
)


def make_operation(
    operation_id="op-1",
    action=OperationAction.MOVE,
    quantity=None,
    dependencies=None,
    condition=None,
    missing_fields=None,
):
    return Operation(
        id=operation_id,
        action=action,
        target={
            "product_name": "anchor bolt",
            "variant": "M10",
            "product_reference": EntityReference(
                entity_type="product",
                value="anchor bolt",
                resolved_id="product-123",
                reference_type=ReferenceType.EXPLICIT,
            ),
        },
        quantity=quantity or Quantity(
            type=QuantityType.ABSOLUTE,
            value=2,
            unit="box",
        ),
        source_location="godown",
        destination_location="showcase",
        depends_on=dependencies or [],
        condition=condition,
        missing_fields=missing_fields or [],
    )


def make_interpretation(operations):
    referenced_operations = list(dict.fromkeys(
        dependency
        for operation in operations
        for dependency in operation.depends_on
    ))

    return VoiceInterpretation(
        schema_version="1.0",
        utterance=Utterance(
            id="turn-1",
            original_text="Move two boxes.",
            normalized_text="move two boxes",
        ),
        context=InterpretationContext(
            session_id="session-1",
            referenced_operations=referenced_operations,
        ),
        operations=operations,
        metadata=InterpretationMetadata(
            source=InterpretationSource.RECONCILED,
        ),
    )


def adapt(operations):
    interpretation = make_interpretation(operations)
    plan = build_execution_plan(interpretation)
    return adapt_execution_plan(interpretation, plan)


def test_single_ready_move_maps_to_legacy_shape():
    result = adapt([make_operation()])

    assert result.status == "ready"
    assert result.operation_id == "op-1"
    assert result.payload["intent"] == "move"
    assert result.payload["item"] == "anchor bolt"
    assert result.payload["item_id"] == "product-123"
    assert result.payload["qty"] == 2
    assert result.payload["from"] == "godown"
    assert result.payload["to"] == "showcase"


def test_multiple_operations_are_staged_not_dropped():
    result = adapt([
        make_operation("op-1"),
        make_operation("op-2"),
    ])

    assert result.status == "staged"
    assert result.reason == "legacy_executor_accepts_one_operation"
    assert result.staged_operation_ids == ["op-1", "op-2"]
    assert result.payload is None


def test_unspecified_quantity_is_not_converted_to_zero():
    operation = make_operation(
        quantity=Quantity(type=QuantityType.UNSPECIFIED)
    )

    result = adapt([operation])

    assert result.status == "staged"
    assert "quantity_requires_resolution" in result.reason


def test_all_quantity_is_not_guessed():
    operation = make_operation(
        quantity=Quantity(type=QuantityType.ALL)
    )

    result = adapt([operation])

    assert result.status == "staged"
    assert result.payload is None


def test_fraction_quantity_is_not_guessed():
    operation = make_operation(
        quantity=Quantity(
            type=QuantityType.FRACTION,
            value=0.5,
            unit="box",
        )
    )

    result = adapt([operation])

    assert result.status == "staged"
    assert result.payload is None


def test_conditional_operation_is_staged():
    operation = make_operation(
        condition=OperationCondition(
            field="inventory.quantity",
            operator="lt",
            value=10,
        )
    )

    result = adapt([operation])

    assert result.status == "staged"
    assert result.reason == (
        "conditional_execution_not_supported_by_legacy_executor"
    )


def test_operation_with_missing_fields_is_staged():
    operation = make_operation(
        missing_fields=["destination_location"]
    )

    result = adapt([operation])

    assert result.status == "staged"
    assert result.reason == "operation_has_missing_fields"


def test_dependency_operation_is_staged():
    operation = make_operation(
        dependencies=["previous-operation"]
    )

    result = adapt([operation])

    assert result.status == "staged"
    assert result.reason == (
        "dependencies_require_multi_operation_executor"
    )


def test_non_ready_planner_status_is_staged():
    operation = make_operation()
    operation.status = OperationStatus.NEEDS_CLARIFICATION

    result = adapt([operation])

    assert result.status == "staged"
    assert result.reason == "planner_status:needs_clarification"


def test_unknown_action_is_not_sent_to_executor():
    operation = make_operation(action=OperationAction.UNKNOWN)

    result = adapt([operation])

    assert result.status == "staged"
    assert result.payload is None


def test_empty_interpretation_is_rejected():
    result = adapt([])

    assert result.status == "rejected"
    assert result.reason == "empty_interpretation"


def test_information_operation_can_map_without_quantity():
    operation = make_operation(
        action=OperationAction.BRIEFING,
        quantity=Quantity(type=QuantityType.UNSPECIFIED),
    )

    result = adapt([operation])

    assert result.status == "ready"
    assert result.payload["intent"] == "briefing"
    assert result.payload["qty"] is None


@pytest.mark.parametrize("action", [OperationAction.YES, OperationAction.NO])
def test_approval_actions_are_never_supported_by_legacy_executor(action):
    operation = make_operation(action=action)

    result = adapt([operation])

    assert result.status == "staged"
    assert result.payload is None
    assert "unsupported_legacy_action" in result.reason
