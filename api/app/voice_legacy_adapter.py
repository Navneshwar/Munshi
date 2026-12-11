from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .voice_planner import ExecutionPlan
from .voice_schema import (
    Operation,
    OperationAction,
    QuantityType,
    VoiceInterpretation,
)


LEGACY_SUPPORTED_ACTIONS = {
    OperationAction.REFUSED,
    OperationAction.MOVE,
    OperationAction.SHORTAGE,
    OperationAction.ASK_STOCK,
    OperationAction.ASK_BALANCE,
    OperationAction.SET_CREDIT_POLICY,
    OperationAction.BRIEFING,
    OperationAction.SEND_ORDER,
    OperationAction.SALE,
    OperationAction.RECEIVE_STOCK,
    OperationAction.RECORD_PAYMENT,
    OperationAction.ADD_ITEM,
    OperationAction.ADD_CUSTOMER,
    OperationAction.ADD_SUPPLIER,
    OperationAction.FORGET,
}

ACTIONS_REQUIRING_QUANTITY = {
    OperationAction.MOVE,
    OperationAction.SALE,
    OperationAction.RECEIVE_STOCK,
}


@dataclass(frozen=True)
class LegacyAdapterResult:
    status: str
    operation_id: str | None = None
    payload: dict[str, Any] | None = None
    reason: str | None = None
    staged_operation_ids: list[str] = field(default_factory=list)


def _entity_value(entity: Any) -> str | None:
    if entity is None:
        return None
    return entity.value


def _entity_id(entity: Any) -> str | None:
    if entity is None:
        return None
    return entity.resolved_id


def _legacy_quantity(operation: Operation) -> int | float | None:
    quantity = operation.quantity

    if quantity.type == QuantityType.ABSOLUTE:
        return quantity.value

    return None


def slots_for_operation(operation: Operation) -> dict[str, Any] | None:
    """The legacy executor's flat slots for ONE operation, or None if the legacy executor
    cannot represent it (unsupported action, condition, dependency).

    Missing slots are left as None on purpose: the executor asks the owner for them.
    The spoken unit is carried through unchanged; converting it is the executor's job and
    needs configured data (see voice_units).
    """
    if operation.action not in LEGACY_SUPPORTED_ACTIONS:
        return None
    if operation.condition is not None or operation.depends_on:
        return None

    return {
        "intent": operation.action.value,
        "item": operation.target.product_name,
        "brand": operation.target.brand,
        "item_id": _entity_id(operation.target.product_reference),
        "size": operation.target.variant,
        "qty": _legacy_quantity(operation),
        "unit": operation.quantity.unit,
        "unit_cost": operation.unit_cost,
        "amount_inr": operation.amount_inr,
        "method": operation.payment_method,
        "policy_type": operation.policy_type,
        "from": operation.source_location,
        "to": operation.destination_location,
        "customer": _entity_value(operation.target.customer),
        "supplier": _entity_value(operation.target.supplier),
        "contact_name": operation.contact_name,
        "phone": operation.phone,
        "whatsapp": operation.whatsapp,
    }


def _convert(operation: Operation) -> tuple[dict[str, Any] | None, str | None]:
    if operation.action not in LEGACY_SUPPORTED_ACTIONS:
        return None, f"unsupported_legacy_action:{operation.action.value}"

    if operation.condition is not None:
        return None, "conditional_execution_not_supported_by_legacy_executor"

    if operation.depends_on:
        return None, "dependencies_require_multi_operation_executor"

    if operation.missing_fields:
        return None, "operation_has_missing_fields"

    quantity = _legacy_quantity(operation)

    if (
        operation.action in ACTIONS_REQUIRING_QUANTITY
        and quantity is None
    ):
        return None, f"quantity_requires_resolution:{operation.quantity.type.value}"

    product_reference = operation.target.product_reference

    payload = {
        "intent": operation.action.value,
        "item": operation.target.product_name,
        "brand": operation.target.brand,
        "item_id": _entity_id(product_reference),
        "size": operation.target.variant,
        "qty": quantity,
        "unit": operation.quantity.unit,
        "unit_cost": operation.unit_cost,
        "amount_inr": operation.amount_inr,
        "method": operation.payment_method,
        "policy_type": operation.policy_type,
        "from": operation.source_location,
        "to": operation.destination_location,
        "customer": _entity_value(operation.target.customer),
        "supplier": _entity_value(operation.target.supplier),
        "contact_name": operation.contact_name,
        "phone": operation.phone,
        "whatsapp": operation.whatsapp,
    }

    return payload, None


def adapt_execution_plan(
    interpretation: VoiceInterpretation,
    plan: ExecutionPlan,
) -> LegacyAdapterResult:
    """
    Translate a plan into the legacy executor's flat input shape.

    This adapter never executes operations, accesses the database,
    creates proposals, resolves products, or approves mutations.

    The existing executor supports one operation per request. Therefore,
    multi-operation interpretations are staged rather than partially sent.
    """
    operations = interpretation.operations

    if not operations:
        return LegacyAdapterResult(
            status="rejected",
            reason="empty_interpretation",
        )

    operation_ids = [operation.id for operation in operations]

    if len(operations) != 1:
        return LegacyAdapterResult(
            status="staged",
            reason="legacy_executor_accepts_one_operation",
            staged_operation_ids=operation_ids,
        )

    operation = operations[0]

    if operation.id not in plan.operations:
        return LegacyAdapterResult(
            status="rejected",
            operation_id=operation.id,
            reason="operation_missing_from_execution_plan",
        )

    planned = plan.operations[operation.id]

    # Reject features the legacy executor cannot represent,
    # regardless of the planner's current status.
    if operation.condition is not None:
        return LegacyAdapterResult(
            status="staged",
            operation_id=operation.id,
            reason="conditional_execution_not_supported_by_legacy_executor",
            staged_operation_ids=[operation.id],
        )

    if operation.depends_on:
        return LegacyAdapterResult(
            status="staged",
            operation_id=operation.id,
            reason="dependencies_require_multi_operation_executor",
            staged_operation_ids=[operation.id],
        )


    if planned.status != "ready":
        return LegacyAdapterResult(
            status="staged",
            operation_id=operation.id,
            reason=f"planner_status:{planned.status}",
            staged_operation_ids=[operation.id],
        )

    payload, reason = _convert(operation)

    if reason:
        return LegacyAdapterResult(
            status="staged",
            operation_id=operation.id,
            reason=reason,
            staged_operation_ids=[operation.id],
        )

    return LegacyAdapterResult(
        status="ready",
        operation_id=operation.id,
        payload=payload,
    )
