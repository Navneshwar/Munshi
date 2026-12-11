"""Adapter from the legacy deterministic parser to the canonical voice schema.

This module interprets data only. It never resolves database entities,
executes operations, or changes business state.
"""

from __future__ import annotations

from uuid import uuid4

from . import parser_rules
from .voice_schema import (
    EntityReference,
    FieldProvenance,
    InterpretationContext,
    InterpretationMetadata,
    InterpretationSource,
    Operation,
    OperationAction,
    OperationTarget,
    Quantity,
    QuantityType,
    ReferenceType,
    Utterance,
    VoiceInterpretation,
)


def _optional_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None


def _entity(entity_type: str, value: object) -> EntityReference | None:
    text = _optional_text(value)
    if not text:
        return None

    return EntityReference(
        entity_type=entity_type,
        value=text,
        resolved_id=None,
        reference_type=ReferenceType.EXPLICIT,
    )


def _quantity(value: object, unit: object = None) -> Quantity:
    # bool is a subclass of int in Python; reject it explicitly.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return Quantity(type=QuantityType.UNSPECIFIED)

    if value <= 0:
        return Quantity(type=QuantityType.UNSPECIFIED)

    return Quantity(
        type=QuantityType.ABSOLUTE,
        value=float(value),
        unit=_optional_text(unit),  # the spoken unit is kept; it is never dropped or converted here
    )


def _provenance(data: dict, transcript: str) -> list[FieldProvenance]:
    fields = (
        "intent",
        "item",
        "brand",
        "size",
        "qty",
        "unit",
        "unit_cost",
        "amount_inr",
        "method",
        "policy_type",
        "from",
        "to",
        "customer",
        "supplier",
        "contact_name",
        "phone",
        "whatsapp",
    )

    return [
        FieldProvenance(
            field_name=field,
            source=InterpretationSource.RULES,
            source_text=transcript[:500],
        )
        for field in fields
        if data.get(field) is not None
    ]


def interpret(
    text: str,
    *,
    pending: bool = False,
    customers: list[str] | None = None,
    brands: list[str] | None = None,
    suppliers: list[str] | None = None,
    session_id: str | None = None,
    utterance_id: str | None = None,
    language_code: str | None = None,
    stt_provider: str | None = None,
    stt_request_id: str | None = None,
) -> VoiceInterpretation:
    """Convert one legacy rules-parser result into VoiceInterpretation."""

    original = text.strip()
    if not original:
        raise ValueError("Utterance text cannot be empty")

    customers = customers or []
    brands = brands or []
    suppliers = suppliers or []

    # parser_rules imports the same normalise function it uses internally.
    normalized = parser_rules.normalise(original)

    parsed = parser_rules.parse(
        original,
        pending=pending,
        customers=customers,
        suppliers=suppliers,
        brands=brands,
    )

    action_value = parsed.get("intent", "unknown")
    try:
        action = OperationAction(action_value)
    except (ValueError, TypeError):
        action = OperationAction.UNKNOWN

    item = _optional_text(parsed.get("item"))
    size = _optional_text(parsed.get("size"))

    target = OperationTarget(
        product_name=item,
        brand=_optional_text(parsed.get("brand")),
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
        customer=_entity("customer", parsed.get("customer")),
        supplier=_entity("supplier", parsed.get("supplier")),
    )

    operation = Operation(
        id=f"rules-{uuid4().hex}",
        action=action,
        target=target,
        quantity=_quantity(parsed.get("qty"), parsed.get("unit")),
        source_location=_optional_text(parsed.get("from")),
        destination_location=_optional_text(parsed.get("to")),
        unit_cost=parsed.get("unit_cost"),
        amount_inr=parsed.get("amount_inr"),
        payment_method=_optional_text(parsed.get("method")),
        policy_type=_optional_text(parsed.get("policy_type")),
        contact_name=_optional_text(parsed.get("contact_name")),
        phone=_optional_text(parsed.get("phone")),
        whatsapp=_optional_text(parsed.get("whatsapp")),
        provenance=_provenance(parsed, original),
    )

    return VoiceInterpretation(
        utterance=Utterance(
            id=utterance_id or f"utterance-{uuid4().hex}",
            original_text=original,
            normalized_text=normalized or original,
            language_code=language_code,
            stt_provider=stt_provider,
            stt_request_id=stt_request_id,
        ),
        context=InterpretationContext(session_id=session_id),
        operations=[operation],
        metadata=InterpretationMetadata(
            source=InterpretationSource.RULES,
            warnings=[
                "The deterministic parser currently emits one operation per utterance."
            ],
        ),
    )
