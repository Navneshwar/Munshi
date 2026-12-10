
import pytest

from app.voice_planner import (
    DependencyCycleError,
    _topological_order,
    build_execution_plan,
)
from app.voice_schema import (
    ConditionOperator,
    InterpretationContext,
    InterpretationMetadata,
    InterpretationSource,
    Operation,
    OperationAction,
    OperationCondition,
    OperationStatus,
    Quantity,
    QuantityType,
    Utterance,
    VoiceInterpretation,
)


def make_operation(
    operation_id,
    dependencies=None,
    condition=None,
    status=OperationStatus.INTERPRETED,
):
    return Operation(
        id=operation_id,
        action=OperationAction.MOVE,
        target={"product_name": "anchor bolt"},
        quantity=Quantity(
            type=QuantityType.ABSOLUTE,
            value=2,
            unit="box",
        ),
        source_location="godown",
        destination_location="showcase",
        depends_on=dependencies or [],
        condition=condition,
        status=status,
    )


def make_interpretation(
    operations,
    referenced_operations=None,
):
    return VoiceInterpretation(
        schema_version="1.0",
        utterance=Utterance(
            id="turn-1",
            original_text="Move stock.",
            normalized_text="move stock",
        ),
        context=InterpretationContext(
            session_id="session-1",
            referenced_operations=referenced_operations or [],
            referenced_entities=[],
        ),
        operations=operations,
        metadata=InterpretationMetadata(
            source=InterpretationSource.RECONCILED,
        ),
    )


def test_single_operation_is_ready():
    interpretation = make_interpretation([
        make_operation("op-1"),
    ])

    plan = build_execution_plan(interpretation)

    assert plan.ready_operation_ids == ["op-1"]


def test_independent_operations_are_both_ready():
    interpretation = make_interpretation([
        make_operation("op-1"),
        make_operation("op-2"),
    ])

    plan = build_execution_plan(interpretation)

    assert set(plan.ready_operation_ids) == {"op-1", "op-2"}


def test_dependency_orders_operations():
    interpretation = make_interpretation([
        make_operation("op-2", dependencies=["op-1"]),
        make_operation("op-1"),
    ])

    plan = build_execution_plan(interpretation)

    assert plan.ordered_operation_ids.index("op-1") < (
        plan.ordered_operation_ids.index("op-2")
    )


def test_dependent_operation_is_blocked_until_dependency_completes():
    interpretation = make_interpretation([
        make_operation("op-1"),
        make_operation("op-2", dependencies=["op-1"]),
    ])

    plan = build_execution_plan(interpretation)

    assert plan.operations["op-1"].status == "ready"
    assert plan.operations["op-2"].status == "blocked"


def test_completed_dependency_unblocks_dependent():
    interpretation = make_interpretation(
        [make_operation("op-2", dependencies=["op-1"])],
        referenced_operations=["op-1"],
    )

    plan = build_execution_plan(
        interpretation,
        prior_statuses={"op-1": "completed"},
    )

    assert plan.operations["op-2"].status == "ready"


def test_failed_dependency_blocks_dependent():
    interpretation = make_interpretation(
        [make_operation("op-2", dependencies=["op-1"])],
        referenced_operations=["op-1"],
    )

    plan = build_execution_plan(
        interpretation,
        prior_statuses={"op-1": "failed"},
    )

    assert plan.operations["op-2"].status == "blocked"
    assert "dependency_failed" in plan.operations["op-2"].reason


def test_cancelled_dependency_blocks_dependent():
    interpretation = make_interpretation(
        [make_operation("op-2", dependencies=["op-1"])],
        referenced_operations=["op-1"],
    )

    plan = build_execution_plan(
        interpretation,
        prior_statuses={"op-1": "cancelled"},
    )

    assert plan.operations["op-2"].status == "blocked"
    assert "dependency_cancelled" in plan.operations["op-2"].reason


def test_unknown_prior_dependency_is_blocked():
    interpretation = make_interpretation(
        [make_operation("op-2", dependencies=["previous-op"])],
        referenced_operations=["previous-op"],
    )

    plan = build_execution_plan(
        interpretation,
        prior_statuses={"previous-op": "unknown"},
    )

    assert plan.operations["op-2"].status == "blocked"


def test_missing_prior_status_is_blocked():
    interpretation = make_interpretation(
        [make_operation("op-2", dependencies=["previous-op"])],
        referenced_operations=["previous-op"],
    )

    plan = build_execution_plan(interpretation)

    assert plan.operations["op-2"].status == "blocked"


def test_independent_operation_progresses_when_another_is_blocked():
    interpretation = make_interpretation(
        [
            make_operation("op-1", dependencies=["missing"]),
            make_operation("op-2"),
        ],
        referenced_operations=["missing"],
    )

    plan = build_execution_plan(
        interpretation,
        prior_statuses={"missing": "unknown"},
    )

    assert plan.operations["op-1"].status == "blocked"
    assert plan.operations["op-2"].status == "ready"


def test_dependency_cycle_is_rejected():
    operations = {
        "op-1": make_operation("op-1", dependencies=["op-2"]),
        "op-2": make_operation("op-2", dependencies=["op-1"]),
    }

    with pytest.raises(DependencyCycleError):
        _topological_order(operations)


def test_unknown_dependency_is_rejected():
    operations = {
        "op-1": make_operation("op-1", dependencies=["missing"]),
    }

    with pytest.raises(ValueError, match="Unknown dependency"):
        _topological_order(operations)


def test_undeclared_external_dependency_is_rejected():
    operations = {
        "op-1": make_operation("op-1", dependencies=["missing"]),
    }

    with pytest.raises(ValueError, match="Unknown dependency"):
        _topological_order(
            operations,
            external_dependency_ids=set(),
        )


def test_declared_external_dependency_is_allowed_in_graph():
    operations = {
        "op-1": make_operation("op-1", dependencies=["previous-op"]),
    }

    order = _topological_order(
        operations,
        external_dependency_ids={"previous-op"},
    )

    assert order == ["op-1"]


def test_condition_greater_than_passes():
    condition = OperationCondition(
        field="inventory.quantity",
        operator=ConditionOperator.GT,
        value=10,
    )
    interpretation = make_interpretation([
        make_operation("op-1", condition=condition),
    ])

    plan = build_execution_plan(
        interpretation,
        facts={"inventory": {"quantity": 15}},
    )

    assert plan.operations["op-1"].status == "ready"


def test_condition_false_does_not_make_operation_ready():
    condition = OperationCondition(
        field="inventory.quantity",
        operator=ConditionOperator.LT,
        value=10,
    )
    interpretation = make_interpretation([
        make_operation("op-1", condition=condition),
    ])

    plan = build_execution_plan(
        interpretation,
        facts={"inventory": {"quantity": 15}},
    )

    assert plan.operations["op-1"].status == "condition_not_met"


def test_missing_condition_fact_blocks_operation():
    condition = OperationCondition(
        field="inventory.quantity",
        operator=ConditionOperator.LT,
        value=10,
    )
    interpretation = make_interpretation([
        make_operation("op-1", condition=condition),
    ])

    plan = build_execution_plan(interpretation, facts={})

    assert plan.operations["op-1"].status == "blocked"
    assert "condition_fact_unavailable" in plan.operations["op-1"].reason


def test_needs_clarification_is_not_ready():
    interpretation = make_interpretation([
        make_operation(
            "op-1",
            status=OperationStatus.NEEDS_CLARIFICATION,
        ),
    ])

    plan = build_execution_plan(interpretation)

    assert plan.operations["op-1"].status == "needs_clarification"
    assert plan.ready_operation_ids == []


def test_awaiting_approval_is_not_ready():
    interpretation = make_interpretation([
        make_operation(
            "op-1",
            status=OperationStatus.AWAITING_APPROVAL,
        ),
    ])

    plan = build_execution_plan(interpretation)

    assert plan.operations["op-1"].status == "awaiting_approval"
    assert plan.ready_operation_ids == []


def test_cancelled_operation_is_not_ready():
    interpretation = make_interpretation([
        make_operation(
            "op-1",
            status=OperationStatus.CANCELLED,
        ),
    ])

    plan = build_execution_plan(interpretation)

    assert plan.operations["op-1"].status == "cancelled"


def test_completed_operation_remains_completed():
    interpretation = make_interpretation([
        make_operation(
            "op-1",
            status=OperationStatus.COMPLETED,
        ),
    ])

    plan = build_execution_plan(interpretation)

    assert plan.operations["op-1"].status == "completed"


def test_explicitly_blocked_operation_is_never_promoted_to_ready():
    interpretation = make_interpretation([
        make_operation("op-1", status=OperationStatus.BLOCKED),
    ])

    plan = build_execution_plan(interpretation)

    assert plan.operations["op-1"].status == "blocked"
    assert plan.operations["op-1"].reason == "operation_previously_blocked"
    assert plan.ready_operation_ids == []
