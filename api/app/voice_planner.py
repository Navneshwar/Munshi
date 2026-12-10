
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .voice_schema import (
    Operation,
    OperationStatus,
    VoiceInterpretation,
)


@dataclass(frozen=True)
class PlannedOperation:
    operation_id: str
    status: str
    reason: str | None = None
    dependencies: tuple[str, ...] = ()


@dataclass
class ExecutionPlan:
    ordered_operation_ids: list[str] = field(default_factory=list)
    operations: dict[str, PlannedOperation] = field(default_factory=dict)
    cycle: list[str] = field(default_factory=list)

    @property
    def ready_operation_ids(self) -> list[str]:
        return [
            operation_id
            for operation_id in self.ordered_operation_ids
            if self.operations[operation_id].status == "ready"
        ]

    @property
    def blocked_operation_ids(self) -> list[str]:
        return [
            operation_id
            for operation_id in self.ordered_operation_ids
            if self.operations[operation_id].status == "blocked"
        ]

    @property
    def clarification_operation_ids(self) -> list[str]:
        return [
            operation_id
            for operation_id in self.ordered_operation_ids
            if self.operations[operation_id].status == "needs_clarification"
        ]


class DependencyCycleError(ValueError):
    def __init__(self, cycle: list[str]):
        self.cycle = cycle
        super().__init__(
            "Operation dependency cycle detected: " + " -> ".join(cycle)
        )


def _get_fact(facts: dict[str, Any], path: str) -> tuple[bool, Any]:
    """
    Supports dotted fact paths, for example:
    inventory.quantity
    inventory.anchor_bolt.quantity
    """
    current: Any = facts

    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return False, None
        current = current[part]

    return True, current


def _compare(left: Any, operator: str, right: Any) -> bool:
    try:
        if operator == "eq":
            return left == right
        if operator == "ne":
            return left != right
        if operator == "gt":
            return left > right
        if operator == "gte":
            return left >= right
        if operator == "lt":
            return left < right
        if operator == "lte":
            return left <= right
    except (TypeError, ValueError):
        return False

    return False


def _condition_result(
    operation: Operation,
    facts: dict[str, Any],
) -> tuple[bool | None, str | None]:
    condition = operation.condition
    if condition is None:
        return True, None

    found, actual = _get_fact(facts, condition.field)
    if not found:
        return None, f"condition_fact_unavailable:{condition.field}"

    passed = _compare(
        actual,
        condition.operator.value,
        condition.value,
    )

    if not passed:
        return False, "condition_not_satisfied"

    return True, None


def _topological_order(
    operations: dict[str, Operation],
    external_dependency_ids: set[str] | None = None,
) -> list[str]:
    """
    Stable Kahn topological sort.

    Current-turn dependencies become graph edges.
    Declared historical dependencies are external prerequisites and are
    evaluated separately using prior_statuses.

    Raises ValueError for undeclared dependencies and DependencyCycleError
    for cycles in the current-turn dependency graph.
    """
    external_dependency_ids = external_dependency_ids or set()

    indegree = {
        operation_id: 0
        for operation_id in operations
    }

    dependents: dict[str, list[str]] = {
        operation_id: []
        for operation_id in operations
    }

    for operation_id, operation in operations.items():
        for dependency_id in operation.depends_on:
            if dependency_id in operations:
                indegree[operation_id] += 1
                dependents[dependency_id].append(operation_id)

            elif dependency_id not in external_dependency_ids:
                raise ValueError(
                    f"Unknown dependency {dependency_id!r} "
                    f"for operation {operation_id!r}"
                )

    ready = [
        operation_id
        for operation_id in operations
        if indegree[operation_id] == 0
    ]

    order: list[str] = []

    while ready:
        current = ready.pop(0)
        order.append(current)

        for dependent_id in dependents[current]:
            indegree[dependent_id] -= 1

            if indegree[dependent_id] == 0:
                ready.append(dependent_id)

    if len(order) != len(operations):
        remaining = [
            operation_id
            for operation_id, degree in indegree.items()
            if degree > 0
        ]
        raise DependencyCycleError(remaining)

    return order


def build_execution_plan(
    interpretation: VoiceInterpretation,
    facts: dict[str, Any] | None = None,
    prior_statuses: dict[str, str] | None = None,
) -> ExecutionPlan:
    """
    Build a non-executing plan for the interpretation.

    facts:
        Backend-provided read-only snapshot used to evaluate conditions.

    prior_statuses:
        Trusted states for prerequisite operations from earlier turns.
        Values include completed, failed, cancelled, ready, blocked,
        needs_clarification, awaiting_approval, running and unknown.

    Historical dependencies must be explicitly declared in
    interpretation.context.referenced_operations.

    This function does not resolve products, approve proposals, reserve stock,
    call external services, or mutate inventory.
    """
    facts = facts or {}
    prior_statuses = prior_statuses or {}

    operations = {
        operation.id: operation
        for operation in interpretation.operations
    }

    external_dependency_ids = set(
        interpretation.context.referenced_operations
    )

    order = _topological_order(
        operations,
        external_dependency_ids=external_dependency_ids,
    )

    planned: dict[str, PlannedOperation] = {}

    for operation_id in order:
        operation = operations[operation_id]
        dependencies = tuple(operation.depends_on)

        if operation.status == OperationStatus.CANCELLED:
            planned[operation_id] = PlannedOperation(
                operation_id,
                "cancelled",
                "operation_cancelled",
                dependencies,
            )
            continue

        if operation.status == OperationStatus.COMPLETED:
            planned[operation_id] = PlannedOperation(
                operation_id,
                "completed",
                None,
                dependencies,
            )
            continue

        if operation.status == OperationStatus.FAILED:
            planned[operation_id] = PlannedOperation(
                operation_id,
                "failed",
                "operation_previously_failed",
                dependencies,
            )
            continue

        if operation.status == OperationStatus.BLOCKED:
            planned[operation_id] = PlannedOperation(
                operation_id,
                "blocked",
                "operation_previously_blocked",
                dependencies,
            )
            continue

        if operation.status == OperationStatus.NEEDS_CLARIFICATION:
            planned[operation_id] = PlannedOperation(
                operation_id,
                "needs_clarification",
                "operation_requires_clarification",
                dependencies,
            )
            continue

        if operation.status == OperationStatus.AWAITING_APPROVAL:
            planned[operation_id] = PlannedOperation(
                operation_id,
                "awaiting_approval",
                "owner_approval_required",
                dependencies,
            )
            continue

        dependency_problem = None

        for dependency_id in dependencies:
            dependency = planned.get(dependency_id)

            if dependency is not None:
                dependency_status = dependency.status
            else:
                # This is a historical dependency. Its status must come
                # from trusted session/database state.
                dependency_status = prior_statuses.get(
                    dependency_id,
                    "unknown",
                )

            if dependency_status == "completed":
                continue

            if dependency_status in {"failed", "cancelled"}:
                dependency_problem = (
                    f"dependency_{dependency_status}:{dependency_id}"
                )
                break

            dependency_problem = (
                f"dependency_not_completed:{dependency_id}"
            )
            break

        if dependency_problem:
            planned[operation_id] = PlannedOperation(
                operation_id,
                "blocked",
                dependency_problem,
                dependencies,
            )
            continue

        condition_passed, condition_reason = _condition_result(
            operation,
            facts,
        )

        if condition_passed is None:
            planned[operation_id] = PlannedOperation(
                operation_id,
                "blocked",
                condition_reason,
                dependencies,
            )
        elif condition_passed is False:
            planned[operation_id] = PlannedOperation(
                operation_id,
                "condition_not_met",
                condition_reason,
                dependencies,
            )
        else:
            planned[operation_id] = PlannedOperation(
                operation_id,
                "ready",
                None,
                dependencies,
            )

    return ExecutionPlan(
        ordered_operation_ids=order,
        operations=planned,
    )
