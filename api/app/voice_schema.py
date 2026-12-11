
"""Canonical schema for Munshi's hybrid voice interpretation pipeline.

Both the deterministic parser and the LLM interpreter must produce this
representation. This module validates interpretation data only; it never
executes business operations or changes inventory.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"


class StrictModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_assignment=True,
    )


class InterpretationSource(str, Enum):
    RULES = "rules"
    LLM = "llm"
    RECONCILED = "reconciled"


class OperationAction(str, Enum):
    REFUSED = "refused"
    MOVE = "move"
    SHORTAGE = "shortage"
    ASK_STOCK = "ask_stock"
    ASK_BALANCE = "ask_balance"
    SET_CREDIT_POLICY = "set_credit_policy"
    BRIEFING = "briefing"
    SEND_ORDER = "send_order"
    SALE = "sale"
    RECEIVE_STOCK = "receive_stock"
    RECORD_PAYMENT = "record_payment"
    ADD_ITEM = "add_item"
    ADD_CUSTOMER = "add_customer"
    ADD_SUPPLIER = "add_supplier"
    YES = "yes"
    NO = "no"
    FORGET = "forget"
    UNKNOWN = "unknown"


class QuantityType(str, Enum):
    ABSOLUTE = "absolute"
    FRACTION = "fraction"
    ALL = "all"
    REMAINING = "remaining"
    UNSPECIFIED = "unspecified"


class ReferenceType(str, Enum):
    EXPLICIT = "explicit"
    CONTEXTUAL = "contextual"
    UNRESOLVED = "unresolved"


class OperationStatus(str, Enum):
    INTERPRETED = "interpreted"
    NEEDS_CLARIFICATION = "needs_clarification"
    BLOCKED = "blocked"
    READY = "ready"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


class CorrectionType(str, Enum):
    MODIFY = "modify"
    CANCEL = "cancel"
    REPLACE = "replace"


class ClarificationStatus(str, Enum):
    OPEN = "open"
    ANSWERED = "answered"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class ConditionOperator(str, Enum):
    EQ = "eq"
    NE = "ne"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"


class Utterance(StrictModel):
    """Transcript provenance. Original and normalized text are both retained."""

    id: str = Field(min_length=1, max_length=100)
    original_text: str = Field(min_length=1, max_length=2000)
    normalized_text: str = Field(min_length=1, max_length=2000)
    language_code: str | None = Field(default=None, max_length=20)
    stt_provider: str | None = Field(default=None, max_length=50)
    stt_request_id: str | None = Field(default=None, max_length=150)
    captured_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class EntityReference(StrictModel):
    """A reference to an entity mentioned or implied by the owner."""

    entity_type: str = Field(min_length=1, max_length=50)
    value: str | None = Field(default=None, max_length=200)
    resolved_id: str | None = Field(default=None, max_length=100)
    reference_type: ReferenceType = ReferenceType.UNRESOLVED


class OperationTarget(StrictModel):
    product_name: str | None = Field(default=None, max_length=200)
    brand: str | None = Field(default=None, max_length=150)
    variant: str | None = Field(default=None, max_length=100)
    product_reference: EntityReference | None = None
    customer: EntityReference | None = None
    supplier: EntityReference | None = None


class Quantity(StrictModel):
    """Quantity meaning, not an inventory calculation."""

    type: QuantityType = QuantityType.UNSPECIFIED
    value: float | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def validate_quantity(self):
        if self.type == QuantityType.UNSPECIFIED:
            if self.value is not None:
                raise ValueError(
                    "Unspecified quantity cannot contain a numeric value"
                )

        elif self.type == QuantityType.ABSOLUTE:
            if self.value is None:
                raise ValueError(
                    "Absolute quantity requires an explicit value"
                )

        elif self.type == QuantityType.FRACTION:
            if self.value is None or self.value > 1:
                raise ValueError(
                    "Fraction quantity must be greater than 0 and at most 1"
                )

        elif self.type in (
            QuantityType.ALL,
            QuantityType.REMAINING,
        ) and self.value is not None:
            raise ValueError(
                "ALL and REMAINING quantities must not contain a value"
            )

        return self


class OperationCondition(StrictModel):
    """A condition that must be evaluated by trusted backend logic."""

    field: str = Field(min_length=1, max_length=100)
    operator: ConditionOperator
    value: str | float | int | bool


class FieldProvenance(StrictModel):
    """Records where an interpreted field came from."""

    field_name: str = Field(min_length=1, max_length=100)
    source: InterpretationSource
    source_text: str | None = Field(default=None, max_length=500)


class Operation(StrictModel):
    """One independently interpretable business or informational operation."""

    id: str = Field(min_length=1, max_length=100)
    action: OperationAction
    target: OperationTarget = Field(default_factory=OperationTarget)
    quantity: Quantity = Field(default_factory=Quantity)

    source_location: str | None = Field(default=None, max_length=100)
    destination_location: str | None = Field(default=None, max_length=100)

    unit_cost: float | None = Field(default=None, ge=0)
    amount_inr: float | None = Field(default=None, gt=0)
    payment_method: str | None = Field(default=None, max_length=50)
    policy_type: str | None = Field(default=None, max_length=30)

    contact_name: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    whatsapp: str | None = Field(default=None, max_length=30)

    condition: OperationCondition | None = None
    depends_on: list[str] = Field(default_factory=list, max_length=20)

    provenance: list[FieldProvenance] = Field(
        default_factory=list,
        max_length=100,
    )
    missing_fields: list[str] = Field(default_factory=list, max_length=30)

    status: OperationStatus = OperationStatus.INTERPRETED

    @model_validator(mode="after")
    def validate_operation(self):
        if self.id in self.depends_on:
            raise ValueError("An operation cannot depend on itself")

        if len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError("Duplicate operation dependencies are not allowed")

        if self.action == OperationAction.MOVE and (
            self.source_location
            and self.destination_location
            and self.source_location.casefold()
            == self.destination_location.casefold()
        ):
            raise ValueError(
                "Source and destination locations must be different"
            )

        return self


class OperationCorrection(StrictModel):
    """A correction must identify an existing interpretation-level operation."""

    target_operation_id: str = Field(min_length=1, max_length=100)
    correction_type: CorrectionType
    replacement_operation: Operation | None = None
    corrected_fields: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_correction(self):
        if (
            self.correction_type == CorrectionType.REPLACE
            and self.replacement_operation is None
        ):
            raise ValueError(
                "Replacement correction requires replacement_operation"
            )

        if (
            self.correction_type != CorrectionType.REPLACE
            and self.replacement_operation is not None
        ):
            raise ValueError(
                "Only replacement corrections may contain a replacement operation"
            )

        return self


class Clarification(StrictModel):
    id: str = Field(min_length=1, max_length=100)
    operation_id: str = Field(min_length=1, max_length=100)
    requested_fields: list[str] = Field(min_length=1, max_length=20)
    question: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=1, max_length=300)
    status: ClarificationStatus = ClarificationStatus.OPEN


class InterpretationContext(StrictModel):
    session_id: str | None = Field(default=None, max_length=100)
    referenced_operations: list[str] = Field(
        default_factory=list,
        max_length=100,
    )
    referenced_entities: list[EntityReference] = Field(
        default_factory=list,
        max_length=100,
    )


class InterpretationMetadata(StrictModel):
    source: InterpretationSource
    model_name: str | None = Field(default=None, max_length=100)
    provider_name: str | None = Field(default=None, max_length=100)
    confidence: float | None = Field(default=None, ge=0, le=1)
    warnings: list[str] = Field(default_factory=list, max_length=50)


class VoiceInterpretation(StrictModel):
    """The canonical output consumed by Munshi's orchestration layer."""

    schema_version: str = SCHEMA_VERSION
    utterance: Utterance
    context: InterpretationContext = Field(
        default_factory=InterpretationContext
    )
    operations: list[Operation] = Field(
        default_factory=list,
        max_length=50,
    )
    corrections: list[OperationCorrection] = Field(
        default_factory=list,
        max_length=30,
    )
    clarifications: list[Clarification] = Field(
        default_factory=list,
        max_length=30,
    )
    metadata: InterpretationMetadata

    @model_validator(mode="after")
    def validate_references_and_dependencies(self):
        operation_ids = [operation.id for operation in self.operations]

        if len(operation_ids) != len(set(operation_ids)):
            raise ValueError("Operation IDs must be unique")

        known_ids = set(operation_ids)
        referenced_ids = set(self.context.referenced_operations)

        # Dependencies may point to current-turn operations or explicitly
        # referenced historical operations from this session.
        allowed_dependency_ids = known_ids | referenced_ids

        for operation in self.operations:
            unknown = set(operation.depends_on) - allowed_dependency_ids
            if unknown:
                raise ValueError(
                    f"Operation {operation.id} has unknown dependencies: "
                    f"{sorted(unknown)}"
                )

        # Only current-turn dependencies form edges in this turn's DAG.
        # Historical dependencies are checked by the planner against
        # trusted persisted operation statuses.
        graph = {
            operation.id: [
                dependency_id
                for dependency_id in operation.depends_on
                if dependency_id in known_ids
            ]
            for operation in self.operations
        }

        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(operation_id: str):
            if operation_id in visiting:
                raise ValueError("Operation dependency cycle detected")

            if operation_id in visited:
                return

            visiting.add(operation_id)

            for dependency_id in graph[operation_id]:
                visit(dependency_id)

            visiting.remove(operation_id)
            visited.add(operation_id)

        for operation_id in graph:
            visit(operation_id)

        # Corrections must refer to a current operation or a previously
        # referenced operation from session context.
        correction_targets = known_ids | referenced_ids

        for correction in self.corrections:
            if correction.target_operation_id not in correction_targets:
                raise ValueError(
                    "Correction references an unknown operation: "
                    f"{correction.target_operation_id}"
                )

        # Clarifications must refer to an operation in this interpretation.
        for clarification in self.clarifications:
            if clarification.operation_id not in known_ids:
                raise ValueError(
                    "Clarification references an unknown operation: "
                    f"{clarification.operation_id}"
                )

        return self
