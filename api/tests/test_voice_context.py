
import pytest

from app.voice_context import VoiceContextManager
from app.voice_schema import (
    Clarification,
    ClarificationStatus,
    CorrectionType,
    EntityReference,
    Operation,
    OperationAction,
    OperationCorrection,
    OperationStatus,
    Quantity,
    QuantityType,
    ReferenceType,
    VoiceInterpretation,
    Utterance,
    InterpretationContext,
    InterpretationMetadata,
    InterpretationSource,
)


def make_operation(
    operation_id="op-1",
    action=OperationAction.MOVE,
    status=OperationStatus.INTERPRETED,
):
    return Operation(
        id=operation_id,
        action=action,
        target={"product_name": "anchor bolt"},
        quantity=Quantity(type=QuantityType.ABSOLUTE, value=2, unit="box"),
        source_location="godown",
        destination_location="showcase",
        status=status,
    )


def make_interpretation(
    operations=None,
    clarifications=None,
    session_id="session-1",
    entities=None,
    turn_id="turn-1",
):
    return VoiceInterpretation(
        schema_version="1.0",
        utterance=Utterance(
            id=turn_id,
            original_text="Move two boxes of anchor bolt.",
            normalized_text="move two boxes of anchor bolt",
        ),
        context=InterpretationContext(
            session_id=session_id,
            referenced_operations=[],
            referenced_entities=entities or [],
        ),
        operations=operations or [],
        clarifications=clarifications or [],
        metadata=InterpretationMetadata(
            source=InterpretationSource.RULES,
        ),
    )


def make_clarification():
    return Clarification(
        id="clar-1",
        operation_id="op-1",
        requested_fields=["source_location"],
        question="Where should I move it from?",
        reason="source_location_missing",
        status=ClarificationStatus.OPEN,
    )


def test_ingest_stores_operations_by_session():
    manager = VoiceContextManager()
    manager.ingest(make_interpretation([make_operation()]))

    assert manager.get_operation("session-1", "op-1") is not None
    assert manager.get_operation("other-session", "op-1") is None


def test_same_operation_id_is_not_overwritten():
    manager = VoiceContextManager()
    first = make_operation()
    manager.ingest(make_interpretation([first]))

    second = make_operation(action=OperationAction.SALE)
    manager.ingest(make_interpretation([second], turn_id="turn-2"))

    record = manager.get_operation("session-1", "op-1")
    assert record.operation.action == OperationAction.MOVE


def test_operation_reference_resolves_explicit_id():
    manager = VoiceContextManager()
    operation = make_operation()
    manager.ingest(make_interpretation([operation]))

    result = manager.resolve_operation_reference(
        "session-1",
        operation_id="op-1",
    )
    assert result.id == "op-1"


def test_unknown_operation_reference_does_not_guess():
    manager = VoiceContextManager()
    manager.ingest(make_interpretation([make_operation()]))

    assert manager.resolve_operation_reference(
        "session-1",
        operation_id="missing",
    ) is None


def test_action_reference_requires_unambiguous_match():
    manager = VoiceContextManager()
    manager.ingest(make_interpretation([
        make_operation("op-1"),
        make_operation("op-2"),
    ]))

    assert manager.resolve_operation_reference(
        "session-1",
        action="move",
    ) is None


def test_action_reference_resolves_single_match():
    manager = VoiceContextManager()
    manager.ingest(make_interpretation([make_operation()]))

    result = manager.resolve_operation_reference(
        "session-1",
        action="move",
    )
    assert result.id == "op-1"


def test_entity_reference_is_stored_and_retrievable():
    manager = VoiceContextManager()
    entity = EntityReference(
        entity_type="product",
        value="anchor bolt",
        resolved_id="product-1",
        reference_type=ReferenceType.EXPLICIT,
    )
    manager.ingest(make_interpretation(entities=[entity]))

    result = manager.get_entity(
        "session-1",
        "product",
        "product-1",
    )
    assert result.value == "anchor bolt"


def test_clarification_can_be_answered_once():
    manager = VoiceContextManager()
    manager.ingest(make_interpretation(
        [make_operation()],
        [make_clarification()],
    ))

    assert manager.answer_clarification("session-1", "clar-1")
    assert not manager.answer_clarification("session-1", "clar-1")
    assert manager.open_clarifications("session-1") == []


def test_clarification_can_be_cancelled():
    manager = VoiceContextManager()
    manager.ingest(make_interpretation(
        [make_operation()],
        [make_clarification()],
    ))

    assert manager.cancel_clarification("session-1", "clar-1")
    assert manager.open_clarifications("session-1") == []


def test_unknown_clarification_returns_false():
    manager = VoiceContextManager()
    assert not manager.answer_clarification("session-1", "missing")


def test_approval_state_is_tracked():
    manager = VoiceContextManager()
    manager.ingest(make_interpretation([make_operation()]))

    assert manager.set_approval_state("session-1", "op-1", "pending")
    assert manager.get_operation("session-1", "op-1").approval_state == "pending"


def test_invalid_approval_state_is_rejected():
    manager = VoiceContextManager()
    with pytest.raises(ValueError):
        manager.set_approval_state("session-1", "op-1", "auto_approved")


def test_execution_result_is_tracked():
    manager = VoiceContextManager()
    manager.ingest(make_interpretation([make_operation()]))

    assert manager.set_execution_result(
        "session-1",
        "op-1",
        "completed",
        {"transaction_id": "txn-1"},
    )
    record = manager.get_operation("session-1", "op-1")
    assert record.execution_result["transaction_id"] == "txn-1"


def test_completed_execution_cannot_be_rewound():
    manager = VoiceContextManager()
    manager.ingest(make_interpretation([make_operation()]))

    manager.set_execution_result("session-1", "op-1", "completed")
    assert not manager.set_execution_result("session-1", "op-1", "running")


def test_cancel_correction_updates_operation_status():
    manager = VoiceContextManager()
    manager.ingest(make_interpretation([make_operation()]))

    correction = OperationCorrection(
        target_operation_id="op-1",
        correction_type=CorrectionType.CANCEL,
        corrected_fields={},
    )
    result = manager.apply_correction("session-1", correction)

    assert result.applied
    assert result.operation.status == OperationStatus.CANCELLED


def test_completed_operation_requires_compensation():
    manager = VoiceContextManager()
    manager.ingest(make_interpretation([make_operation()]))

    manager.set_execution_result("session-1", "op-1", "completed")

    correction = OperationCorrection(
        target_operation_id="op-1",
        correction_type=CorrectionType.CANCEL,
        corrected_fields={},
    )
    result = manager.apply_correction("session-1", correction)

    assert not result.applied
    assert result.requires_compensation


def test_unknown_correction_target_is_rejected():
    manager = VoiceContextManager()
    correction = OperationCorrection(
        target_operation_id="missing",
        correction_type=CorrectionType.CANCEL,
        corrected_fields={},
    )

    result = manager.apply_correction("session-1", correction)
    assert not result.applied
    assert result.reason == "target_operation_not_found"


def test_turn_history_is_bounded():
    manager = VoiceContextManager(max_turns=2)

    for index in range(4):
        manager.ingest(make_interpretation(
            turn_id=f"turn-{index}",
        ))

    session = manager._session("session-1")
    assert session.turn_ids == ["turn-2", "turn-3"]


def test_clear_session_removes_only_requested_session():
    manager = VoiceContextManager()
    manager.ingest(make_interpretation([make_operation()]))

    manager.ingest(make_interpretation(
        [make_operation("op-2")],
        session_id="session-2",
        turn_id="turn-2",
    ))

    assert manager.clear_session("session-1")
    assert manager.get_operation("session-1", "op-1") is None
    assert manager.get_operation("session-2", "op-2") is not None
