
from __future__ import annotations

from copy import deepcopy
from typing import Any
import re
import unicodedata

from pydantic import ValidationError

from .voice_schema import (
    FieldProvenance,
    InterpretationSource,
    Operation,
    OperationStatus,
    VoiceInterpretation,
)


# These fields can change the meaning or business impact of an operation.
# If both interpreters provide different non-empty values, require clarification.
CRITICAL_FIELDS = {
    "action",
    "target.product_name",
    "target.brand",
    "target.variant",
    "target.customer",
    "target.supplier",
    "quantity.type",
    "quantity.value",
    "quantity.unit",
    "source_location",
    "destination_location",
    "unit_cost",
    "amount_inr",
    "payment_method",
    "policy_type",
    "condition",
    "depends_on",
}

MERGE_FIELDS = (
    "action",
    "target.product_name",
    "target.brand",
    "target.variant",
    "target.product_reference",
    "target.customer",
    "target.supplier",
    "quantity.type",
    "quantity.value",
    "quantity.unit",
    "source_location",
    "destination_location",
    "unit_cost",
    "amount_inr",
    "payment_method",
    "policy_type",
    "contact_name",
    "phone",
    "whatsapp",
    "condition",
    "depends_on",
)


def _dump(model: Any) -> dict:
    return model.model_dump(mode="json", exclude_none=False)


def _normalise(value: Any) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).casefold()
    return re.sub(r"[\W_]+", " ", text).strip()


def _get(data: dict, path: str) -> Any:
    current: Any = data
    for part in path.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def _set(data: dict, path: str, value: Any) -> None:
    parts = path.split(".")
    current = data
    for part in parts[:-1]:
        child = current.get(part)
        if not isinstance(child, dict):
            child = {}
            current[part] = child
        current = child
    current[parts[-1]] = value


def _has_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return True


def _same_value(left: Any, right: Any) -> bool:
    if isinstance(left, dict) and isinstance(right, dict):
        return left == right
    if isinstance(left, str) and isinstance(right, str):
        return _normalise(left) == _normalise(right)
    return left == right


def _operation_identity(operation: Operation) -> tuple[str, str]:
    data = _dump(operation)
    action = str(data.get("action") or "")
    product = _normalise(_get(data, "target.product_name"))
    return action, product


def _can_match(left: Operation, right: Operation, left_count: int, right_count: int) -> bool:
    left_action, left_product = _operation_identity(left)
    right_action, right_product = _operation_identity(right)

    # UNKNOWN is a deterministic parser's explicit signal that it could
    # not classify the utterance. In a one-to-one fallback, let the LLM
    # propose the action instead of treating UNKNOWN as a conflicting action.
    if left_action != right_action and "unknown" not in {left_action, right_action}:
        return False

    # Strong match: same explicitly named product. If both names exist and
    # differ, never align the operations merely because one action is unknown.
    if left_product and right_product:
        return left_product == right_product

    # Missing product identity is only safe to align when there is exactly
    # one operation on each side.
    return left_count == 1 and right_count == 1


def _provenance_entries(
    operation_data: dict,
    path: str,
) -> list[dict]:
    entries = operation_data.get("provenance") or []
    return [
        entry
        for entry in entries
        if entry.get("field_name") == path
    ]


def _merge_provenance(
    left_data: dict,
    right_data: dict,
    path: str,
    conflicts: bool,
) -> list[dict]:
    result: list[dict] = []
    seen: set[tuple[str, str]] = set()

    for source_data in (left_data, right_data):
        for entry in _provenance_entries(source_data, path):
            key = (
                str(entry.get("source")),
                str(entry.get("source_text") or ""),
            )
            if key not in seen:
                seen.add(key)
                result.append(entry)

    if not result:
        return []

    if conflicts:
        return result

    return result


def _merge_operation(
    rules_operation: Operation,
    llm_operation: Operation,
) -> tuple[Operation, list[str]]:
    rules_data = _dump(rules_operation)
    llm_data = _dump(llm_operation)
    merged = deepcopy(rules_data)

    conflicts: list[str] = []

    for path in MERGE_FIELDS:
        rules_value = _get(rules_data, path)
        llm_value = _get(llm_data, path)

        if path == "action":
            if rules_value == "unknown" and llm_value not in (None, "unknown"):
                _set(merged, path, llm_value)
                continue
            if llm_value == "unknown":
                continue

        if not _has_value(rules_value) and _has_value(llm_value):
            _set(merged, path, llm_value)
            continue

        if _has_value(rules_value) and not _has_value(llm_value):
            continue

        if not _has_value(rules_value) and not _has_value(llm_value):
            continue

        if _same_value(rules_value, llm_value):
            continue

        if path in CRITICAL_FIELDS:
            conflicts.append(path)

            # Retain provisional values for required schema fields.
            # The operation is marked NEEDS_CLARIFICATION, so it cannot
            # be treated as an executable instruction.
            if not (
                path == "action"
                or path.startswith("quantity.")
            ):
                _set(merged, path, None)

    # Keep provenance from both interpretations, including disagreements.
    provenance: list[dict] = []
    seen: set[tuple[str, str, str]] = set()

    for entry in (rules_data.get("provenance") or []) + (
        llm_data.get("provenance") or []
    ):
        key = (
            str(entry.get("field_name")),
            str(entry.get("source")),
            str(entry.get("source_text") or ""),
        )
        if key not in seen:
            seen.add(key)
            provenance.append(entry)

    merged["provenance"] = provenance

    missing = list(merged.get("missing_fields") or [])
    for conflict in conflicts:
        if conflict not in missing:
            missing.append(conflict)
    merged["missing_fields"] = missing

    if conflicts:
        merged["status"] = OperationStatus.NEEDS_CLARIFICATION.value
    elif (
        rules_data.get("status") == OperationStatus.NEEDS_CLARIFICATION.value
        or llm_data.get("status") == OperationStatus.NEEDS_CLARIFICATION.value
    ):
        merged["status"] = OperationStatus.NEEDS_CLARIFICATION.value

    merged["id"] = rules_data["id"]

    return Operation.model_validate(merged), conflicts


def reconcile(
    rules_result: VoiceInterpretation | None,
    llm_result: VoiceInterpretation | None,
) -> VoiceInterpretation | None:
    """
    Reconcile deterministic and LLM interpretations.

    This function is deliberately pure:
    - no database access
    - no product lookup
    - no approval handling
    - no inventory mutations

    Returns None only when neither interpreter supplied a usable result.
    """

    if rules_result is None and llm_result is None:
        return None

    if rules_result is None:
        result = llm_result.model_copy(deep=True)
        result.metadata.source = InterpretationSource.RECONCILED
        result.metadata.warnings.append(
            "Rules interpreter unavailable; using LLM interpretation."
        )
        return result

    if llm_result is None:
        result = rules_result.model_copy(deep=True)
        result.metadata.source = InterpretationSource.RECONCILED
        result.metadata.warnings.append(
            "LLM interpreter unavailable; using deterministic rules interpretation."
        )
        return result

    if rules_result.utterance.original_text != llm_result.utterance.original_text:
        raise ValueError("Cannot reconcile interpretations from different utterances.")

    if rules_result.context.session_id != llm_result.context.session_id:
        raise ValueError("Cannot reconcile interpretations from different sessions.")

    rules_operations = list(rules_result.operations)
    llm_operations = list(llm_result.operations)

    merged_operations: list[Operation] = []
    used_llm_indices: set[int] = set()
    warnings: list[str] = []

    for rules_operation in rules_operations:
        match_index = None

        for index, llm_operation in enumerate(llm_operations):
            if index in used_llm_indices:
                continue

            if _can_match(
                rules_operation,
                llm_operation,
                len(rules_operations),
                len(llm_operations),
            ):
                match_index = index
                break

        if match_index is None:
            merged_operations.append(rules_operation.model_copy(deep=True))
            continue

        used_llm_indices.add(match_index)
        llm_operation = llm_operations[match_index]
        merged, conflicts = _merge_operation(
            rules_operation,
            llm_operation,
        )
        # UNKNOWN has no semantic action to preserve. Use the matched LLM
        # action while retaining deterministic fields and identity.
        if _operation_identity(rules_operation)[0] == "unknown":
            merged.action = llm_operation.action
        merged_operations.append(merged)

        if conflicts:
            warnings.append(
                f"Operation {merged.id} has conflicting fields requiring clarification: "
                + ", ".join(conflicts)
            )

    # Preserve LLM-only operations. Never silently discard an operation.
    for index, operation in enumerate(llm_operations):
        if index not in used_llm_indices:
            merged_operations.append(operation.model_copy(deep=True))
            warnings.append(
                f"LLM identified an additional operation ({operation.id}) "
                "not matched by the rules interpreter."
            )

    # Carry clarification requests from both interpreters.
    clarifications = []
    clarification_ids: set[str] = set()

    for interpretation in (rules_result, llm_result):
        for clarification in interpretation.clarifications:
            if clarification.id not in clarification_ids:
                clarification_ids.add(clarification.id)
                clarifications.append(clarification.model_copy(deep=True))

    # Carry corrections without inventing or applying them.
    corrections = []
    correction_keys: set[tuple[str, str]] = set()

    for interpretation in (rules_result, llm_result):
        for correction in interpretation.corrections:
            key = (correction.target_operation_id, correction.correction_type.value)
            if key not in correction_keys:
                correction_keys.add(key)
                corrections.append(correction.model_copy(deep=True))

    # Merge context references without replacing existing references.
    referenced_operations = []
    seen_operation_refs: set[str] = set()

    for interpretation in (rules_result, llm_result):
        for reference in interpretation.context.referenced_operations:
            key = str(reference)
            if key not in seen_operation_refs:
                seen_operation_refs.add(key)
                referenced_operations.append(reference)

    referenced_entities = []
    seen_entity_refs: set[tuple[str, str, str | None]] = set()

    for interpretation in (rules_result, llm_result):
        for reference in interpretation.context.referenced_entities:
            key = (
                str(reference.entity_type),
                str(reference.value),
                str(reference.resolved_id),
            )
            if key not in seen_entity_refs:
                seen_entity_refs.add(key)
                referenced_entities.append(reference)

    # Preserve the rules interpretation's utterance as the common source.
    # The two interpreters must already have agreed on its original text.
    result_data = _dump(rules_result)
    result_data["operations"] = [_dump(item) for item in merged_operations]
    result_data["clarifications"] = [_dump(item) for item in clarifications]
    result_data["corrections"] = [_dump(item) for item in corrections]
    result_data["context"]["referenced_operations"] = referenced_operations
    result_data["context"]["referenced_entities"] = [
        _dump(item) for item in referenced_entities
    ]
    result_data["metadata"]["source"] = InterpretationSource.RECONCILED.value
    result_data["metadata"]["warnings"] = list(
        dict.fromkeys(
            (rules_result.metadata.warnings or [])
            + (llm_result.metadata.warnings or [])
            + warnings
        )
    )

    try:
        return VoiceInterpretation.model_validate(result_data)
    except (ValidationError, ValueError, TypeError):
        # A malformed reconciliation must not reach the executor.
        return None
