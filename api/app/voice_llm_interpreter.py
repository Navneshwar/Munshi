"""Multi-operation LLM interpreter for Munshi.

The LLM proposes structured interpretations only. All returned data is
validated against the canonical schema. This module never executes operations.
"""

from __future__ import annotations

from uuid import uuid4

from pydantic import ValidationError

from . import parser_llm
from .voice_schema import (
    ConditionOperator,
    EntityReference,
    FieldProvenance,
    InterpretationContext,
    InterpretationMetadata,
    InterpretationSource,
    Operation,
    OperationAction,
    OperationCondition,
    OperationTarget,
    OperationStatus,
    Quantity,
    QuantityType,
    ReferenceType,
    Utterance,
    VoiceInterpretation,
)


PROMPT = """
You interpret utterances spoken by a Tamil hardware-shop owner.
The utterance may contain Tamil, Tamil script, Tanglish, or English.

Return ONLY a JSON object with this structure:
{
  "operations": [
    {
      "id": "op1",
      "action": "move",
      "item": "anchor bolt",
      "brand": null,
      "size": "8mm",
      "customer": null,
      "supplier": null,
      "quantity": {"type": "absolute", "value": 2, "unit": "box"},
      "source_location": "godown",
      "destination_location": "showcase",
      "unit_cost": null,
      "amount_inr": null,
      "payment_method": null,
      "policy_type": null,
      "contact_name": null,
      "phone": null,
      "whatsapp": null,
      "condition": null,
      "depends_on": []
    }
  ]
}

Allowed actions:
refused, move, shortage, ask_stock, ask_balance, set_credit_policy,
briefing, send_order, sale, receive_stock, record_payment, add_item,
add_customer, add_supplier, forget, unknown.

Each distinct requested action must be a separate operation.
Preserve the order in which operations were spoken.
Do not merge independent operations.
Do not duplicate an operation.
Do not invent details.

Quantity types:
- absolute: an explicitly stated numeric quantity; include value.
- fraction: an explicitly stated fraction between 0 and 1; include value.
- all: the owner explicitly means all available stock; value must be null.
- remaining: the owner explicitly means the remaining stock; value must be null.
- unspecified: no quantity was stated; value must be null.

Do not calculate inventory quantities.
Do not convert "all" or "remaining" into numeric quantities.

For multiple products sharing one quantity or attribute, apply it only when
the sentence grammar clearly applies that attribute to each product.
Do not assume an attribute applies to every product merely because it is nearby.

Conditions must be explicit. Represent a condition as:
{"field": "stock", "operator": "lt", "value": 10}
Allowed operators: eq, ne, gt, gte, lt, lte.

Dependencies must refer to another operation ID in this same response.
Use dependencies only when one operation explicitly depends on another.

Brand/company must be selected only from the supplied active brand catalogue and must match its canonical spelling exactly; otherwise use null. Never infer or invent a brand.
Customer and supplier names must match the supplied lists exactly.
If a name is unclear, use null.

Locations are limited to godown and showcase.
Unknown values must be null or omitted.
Never create a business mutation approval or claim that an operation was executed.

If the utterance is unclear, return an operation with action "unknown".
If the utterance contains no interpretable operation, return:
{"operations": []}
"""


def _text(value: object, limit: int = 200) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value[:limit] or None


def _number(value: object, *, positive: bool = False) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    if result != result or result in (float("inf"), float("-inf")):
        return None
    if positive and result <= 0:
        return None
    return result


def _quantity(raw: object) -> Quantity:
    if not isinstance(raw, dict):
        return Quantity(type=QuantityType.UNSPECIFIED)

    try:
        kind = QuantityType(raw.get("type", "unspecified"))
    except (ValueError, TypeError):
        return Quantity(type=QuantityType.UNSPECIFIED)

    value = _number(raw.get("value"), positive=True)
    unit = _text(raw.get("unit"), 40)

    if kind == QuantityType.UNSPECIFIED:
        return Quantity(type=kind)

    if kind in (QuantityType.ALL, QuantityType.REMAINING):
        return Quantity(type=kind, unit=unit)

    if value is None:
        return Quantity(type=QuantityType.UNSPECIFIED)

    if kind == QuantityType.FRACTION and value > 1:
        return Quantity(type=QuantityType.UNSPECIFIED)

    return Quantity(type=kind, value=value, unit=unit)


def _entity(entity_type: str, value: object) -> EntityReference | None:
    name = _text(value)
    if not name:
        return None

    return EntityReference(
        entity_type=entity_type,
        value=name,
        reference_type=ReferenceType.EXPLICIT,
    )


def _condition(raw: object) -> OperationCondition | None:
    if not isinstance(raw, dict):
        return None

    field = _text(raw.get("field"), 100)
    value = raw.get("value")

    if not field or isinstance(value, (dict, list)) or value is None:
        return None

    if isinstance(value, str):
        value = value[:200]
    elif isinstance(value, bool):
        pass
    elif isinstance(value, (int, float)):
        value = _number(value)
        if value is None:
            return None
    else:
        return None

    try:
        operator = ConditionOperator(raw.get("operator"))
    except (ValueError, TypeError):
        return None

    return OperationCondition(
        field=field,
        operator=operator,
        value=value,
    )


def _operation(
    raw: dict,
    index: int,
    transcript: str,
    customers: list[str],
    suppliers: list[str],
    brands: list[str],
) -> Operation:
    try:
        action = OperationAction(raw.get("action", "unknown"))
    except (ValueError, TypeError):
        action = OperationAction.UNKNOWN

    item = _text(raw.get("item"))
    size = _text(raw.get("size"), 100)
    raw_brand = _text(raw.get("brand"), 150)
    brand = next((name for name in brands if raw_brand and name.casefold() == raw_brand.casefold()), None)

    customer = _text(raw.get("customer"))
    supplier = _text(raw.get("supplier"))

    # The model cannot introduce arbitrary customer/supplier records here.
    customer = next(
        (name for name in customers if customer and name.casefold() == customer.casefold()),
        None,
    )
    supplier = next(
        (name for name in suppliers if supplier and name.casefold() == supplier.casefold()),
        None,
    )

    source = _text(raw.get("source_location"), 100)
    destination = _text(raw.get("destination_location"), 100)

    if source not in (None, "godown", "showcase"):
        source = None
    if destination not in (None, "godown", "showcase"):
        destination = None

    provenance_fields = [
        "action",
        "item",
        "brand",
        "size",
        "quantity",
        "customer",
        "supplier",
        "source_location",
        "destination_location",
    ]

    return Operation(
        id=f"llm-{index}-{uuid4().hex[:12]}",
        action=action,
        target=OperationTarget(
            product_name=item,
            brand=brand,
            variant=size,
            product_reference=(
                EntityReference(
                    entity_type="product",
                    value=item,
                    reference_type=ReferenceType.UNRESOLVED,
                )
                if item
                else None
            ),
            customer=_entity("customer", customer),
            supplier=_entity("supplier", supplier),
        ),
        quantity=_quantity(raw.get("quantity")),
        source_location=source,
        destination_location=destination,
        unit_cost=_number(raw.get("unit_cost")),
        amount_inr=_number(raw.get("amount_inr"), positive=True),
        payment_method=_text(raw.get("payment_method"), 50),
        policy_type=_text(raw.get("policy_type"), 30),
        contact_name=_text(raw.get("contact_name"), 150),
        phone=_text(raw.get("phone"), 30),
        whatsapp=_text(raw.get("whatsapp"), 30),
        condition=_condition(raw.get("condition")),
        # Dependencies are linked in a second pass after IDs are assigned.
        depends_on=[],
        provenance=[
            FieldProvenance(
                field_name=field,
                source=InterpretationSource.LLM,
                source_text=transcript[:500],
            )
            for field in provenance_fields
            if raw.get(field) is not None
        ],
        status=OperationStatus.INTERPRETED,
    )


def interpret(
    text: str,
    *,
    pending: bool = False,
    customers: list[str] | None = None,
    suppliers: list[str] | None = None,
    brands: list[str] | None = None,
    session_id: str | None = None,
    utterance_id: str | None = None,
    language_code: str | None = None,
    stt_provider: str | None = None,
    stt_request_id: str | None = None,
) -> VoiceInterpretation | None:
    """Interpret one utterance into zero or more canonical operations.

    Returns None when no configured LLM provider can produce a valid result.
    """

    original = text.strip()
    if not original:
        raise ValueError("Utterance text cannot be empty")

    customers = customers or []
    suppliers = suppliers or []
    brands = brands or []

    data = parser_llm._chat(
        PROMPT,
        {
            "sentence": original,
            "pending": pending,
            "customers": customers,
            "suppliers": suppliers,
            "brands": brands,
            "instructions": (
                "Interpret every independent operation in the utterance. "
                "Do not execute anything."
            ),
        },
    )

    if not isinstance(data, dict):
        return None

    raw_operations = data.get("operations")
    if not isinstance(raw_operations, list) or len(raw_operations) > 50:
        return None

    try:
        operations = [
            _operation(
                raw,
                index,
                original,
                customers,
                suppliers,
                brands,
            )
            for index, raw in enumerate(raw_operations, start=1)
            if isinstance(raw, dict)
        ]

        if len(operations) != len(raw_operations):
            return None

        # Resolve dependency references from model-local IDs to canonical IDs.
        raw_ids: dict[str, str] = {}
        for index, raw in enumerate(raw_operations):
            raw_id = _text(raw.get("id"), 100)
            if raw_id:
                if raw_id in raw_ids:
                    return None
                raw_ids[raw_id] = operations[index].id

        for index, raw in enumerate(raw_operations):
            raw_dependencies = raw.get("depends_on", [])
            if not isinstance(raw_dependencies, list):
                return None

            dependencies = []
            for dependency in raw_dependencies:
                if not isinstance(dependency, str) or dependency not in raw_ids:
                    return None
                dependencies.append(raw_ids[dependency])

            operations[index].depends_on = dependencies

        return VoiceInterpretation(
            utterance=Utterance(
                id=utterance_id or f"utterance-{uuid4().hex}",
                original_text=original,
                normalized_text=parser_llm.normalise(original),
                language_code=language_code,
                stt_provider=stt_provider,
                stt_request_id=stt_request_id,
            ),
            context=InterpretationContext(session_id=session_id),
            operations=operations,
            metadata=InterpretationMetadata(
                source=InterpretationSource.LLM,
                warnings=[
                    "LLM output is an interpretation proposal, not authorization to execute."
                ],
            ),
        )
    except (ValidationError, ValueError, TypeError):
        return None