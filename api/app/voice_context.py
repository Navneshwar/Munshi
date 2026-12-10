
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from .voice_schema import (
    Clarification,
    ClarificationStatus,
    EntityReference,
    Operation,
    OperationCorrection,
    OperationStatus,
    VoiceInterpretation,
)


@dataclass
class OperationRecord:
    operation: Operation
    session_id: str
    approval_state: str = "not_required"
    execution_state: str = "not_started"
    execution_result: dict[str, Any] | None = None
    correction_history: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class SessionState:
    session_id: str
    operations: dict[str, OperationRecord] = field(default_factory=dict)
    entities: dict[str, EntityReference] = field(default_factory=dict)
    clarifications: dict[str, Clarification] = field(default_factory=dict)
    turn_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CorrectionResult:
    applied: bool
    requires_compensation: bool = False
    reason: str | None = None
    operation: Operation | None = None


class VoiceContextManager:
    """
    In-memory session context.

    Responsibilities:
    - Retain operations and entity references by session.
    - Track clarification, approval and execution state.
    - Apply corrections only to eligible operations.
    - Protect completed operations from silent rewriting.

    This class performs no database access, network calls or execution.
    """

    TERMINAL_EXECUTION_STATES = {"completed", "failed", "cancelled"}

    def __init__(self, max_turns: int = 100):
        if max_turns < 1:
            raise ValueError("max_turns must be at least 1")

        self.max_turns = max_turns
        self._sessions: dict[str, SessionState] = {}

    def _session(self, session_id: str) -> SessionState:
        if not session_id:
            raise ValueError("session_id is required")

        if session_id not in self._sessions:
            self._sessions[session_id] = SessionState(session_id=session_id)

        return self._sessions[session_id]

    def ingest(self, interpretation: VoiceInterpretation) -> None:
        session_id = interpretation.context.session_id
        if not session_id:
            raise ValueError("Interpretation must contain a session_id")

        session = self._session(session_id)

        turn_id = interpretation.utterance.id
        if turn_id and turn_id not in session.turn_ids:
            session.turn_ids.append(turn_id)
            session.turn_ids = session.turn_ids[-self.max_turns:]

        for entity in interpretation.context.referenced_entities:
            key = self._entity_key(entity)
            session.entities[key] = entity

        for operation in interpretation.operations:
            existing = session.operations.get(operation.id)

            # Never overwrite a known operation merely because a later
            # interpretation happens to reuse its identifier.
            if existing is None:
                session.operations[operation.id] = OperationRecord(
                    operation=operation,
                    session_id=session_id,
                )

        for clarification in interpretation.clarifications:
            session.clarifications[clarification.id] = clarification

    @staticmethod
    def _entity_key(entity: EntityReference) -> str:
        if entity.resolved_id:
            return f"{entity.entity_type}:id:{entity.resolved_id}"

        return (
            f"{entity.entity_type}:value:"
            f"{(entity.value or '').strip().casefold()}"
        )

    def get_operation(
        self,
        session_id: str,
        operation_id: str,
    ) -> OperationRecord | None:
        return self._session(session_id).operations.get(operation_id)

    def get_operations(self, session_id: str) -> list[OperationRecord]:
        return list(self._session(session_id).operations.values())

    def get_entity(
        self,
        session_id: str,
        entity_type: str,
        reference: str,
    ) -> EntityReference | None:
        session = self._session(session_id)
        needle = reference.strip().casefold()

        for entity in session.entities.values():
            if entity.entity_type != entity_type:
                continue

            if entity.resolved_id and entity.resolved_id == reference:
                return entity

            if (entity.value or "").strip().casefold() == needle:
                return entity

        return None

    def resolve_operation_reference(
        self,
        session_id: str,
        operation_id: str | None = None,
        action: str | None = None,
    ) -> Operation | None:
        """
        Resolve only explicit operation IDs or an unambiguous action match.
        No fuzzy or invented reference resolution is performed.
        """
        session = self._session(session_id)

        if operation_id:
            record = session.operations.get(operation_id)
            return record.operation if record else None

        if not action:
            return None

        matches = [
            record.operation
            for record in session.operations.values()
            if record.operation.action.value == action
        ]

        return matches[0] if len(matches) == 1 else None

    def answer_clarification(
        self,
        session_id: str,
        clarification_id: str,
    ) -> bool:
        session = self._session(session_id)
        clarification = session.clarifications.get(clarification_id)

        if clarification is None:
            return False

        if clarification.status != ClarificationStatus.OPEN:
            return False

        session.clarifications[clarification_id] = (
            clarification.model_copy(
                update={"status": ClarificationStatus.ANSWERED}
            )
        )
        return True

    def cancel_clarification(
        self,
        session_id: str,
        clarification_id: str,
    ) -> bool:
        session = self._session(session_id)
        clarification = session.clarifications.get(clarification_id)

        if clarification is None:
            return False

        if clarification.status != ClarificationStatus.OPEN:
            return False

        session.clarifications[clarification_id] = (
            clarification.model_copy(
                update={"status": ClarificationStatus.CANCELLED}
            )
        )
        return True

    def set_approval_state(
        self,
        session_id: str,
        operation_id: str,
        state: str,
    ) -> bool:
        allowed = {
            "not_required",
            "pending",
            "approved",
            "rejected",
        }
        if state not in allowed:
            raise ValueError(f"Unsupported approval state: {state}")

        record = self.get_operation(session_id, operation_id)
        if record is None:
            return False

        record.approval_state = state
        return True

    def set_execution_result(
        self,
        session_id: str,
        operation_id: str,
        state: str,
        result: dict[str, Any] | None = None,
    ) -> bool:
        allowed = {
            "not_started",
            "running",
            "completed",
            "failed",
            "cancelled",
            "unknown",
        }
        if state not in allowed:
            raise ValueError(f"Unsupported execution state: {state}")

        record = self.get_operation(session_id, operation_id)
        if record is None:
            return False

        # A completed operation cannot be moved backwards by a stale update.
        if record.execution_state == "completed" and state != "completed":
            return False

        record.execution_state = state
        record.execution_result = result
        return True

    def apply_correction(
        self,
        session_id: str,
        correction: OperationCorrection,
    ) -> CorrectionResult:
        record = self.get_operation(
            session_id,
            correction.target_operation_id,
        )

        if record is None:
            return CorrectionResult(
                applied=False,
                reason="target_operation_not_found",
            )

        if record.execution_state == "completed":
            return CorrectionResult(
                applied=False,
                requires_compensation=True,
                reason="completed_operation_requires_compensating_proposal",
                operation=record.operation,
            )

        if record.execution_state in {"running", "unknown"}:
            return CorrectionResult(
                applied=False,
                reason="operation_execution_state_not_safe_to_modify",
                operation=record.operation,
            )

        if record.operation.status == OperationStatus.COMPLETED:
            return CorrectionResult(
                applied=False,
                requires_compensation=True,
                reason="completed_operation_requires_compensating_proposal",
                operation=record.operation,
            )

        correction_type = correction.correction_type.value

        if correction_type == "cancel":
            updated = record.operation.model_copy(
                update={"status": OperationStatus.CANCELLED}
            )

        elif correction_type in {"modify", "replace"}:
            if correction.replacement_operation is not None:
                replacement_data = correction.replacement_operation.model_dump()
            else:
                replacement_data = record.operation.model_dump()

            if correction_type == "modify":
                for field_name, value in correction.corrected_fields.items():
                    if field_name not in replacement_data:
                        return CorrectionResult(
                            applied=False,
                            reason=f"unsupported_correction_field:{field_name}",
                            operation=record.operation,
                        )
                    replacement_data[field_name] = value

            replacement_data["id"] = record.operation.id
            replacement_data["status"] = OperationStatus.INTERPRETED

            try:
                updated = Operation.model_validate(replacement_data)
            except (ValidationError, ValueError, TypeError):
                return CorrectionResult(
                    applied=False,
                    reason="corrected_operation_failed_validation",
                    operation=record.operation,
                )
        else:
            return CorrectionResult(
                applied=False,
                reason="unsupported_correction_type",
                operation=record.operation,
            )

        record.correction_history.append(correction.model_dump(mode="json"))
        record.operation = updated

        return CorrectionResult(
            applied=True,
            operation=updated,
        )

    def open_clarifications(self, session_id: str) -> list[Clarification]:
        session = self._session(session_id)
        return [
            clarification
            for clarification in session.clarifications.values()
            if clarification.status == ClarificationStatus.OPEN
        ]

    def clear_session(self, session_id: str) -> bool:
        """
        Remove in-memory context only. This does not delete persisted records.
        """
        return self._sessions.pop(session_id, None) is not None
