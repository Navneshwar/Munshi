from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from . import (
    voice_legacy_adapter,
    voice_llm_interpreter,
    voice_planner,
    voice_reconciliation,
    voice_rules_adapter,
)
from .normalise import tamil_to_latin
from .voice_approval import classify_response
from .voice_schema import OperationAction, OperationStatus, VoiceInterpretation


@dataclass
class OrchestrationResult:
    """Non-executing result of interpreting and planning one utterance."""

    status: str
    interpretation: VoiceInterpretation | None = None
    plan: Any | None = None
    legacy: Any | None = None
    approval_response: str | None = None
    warnings: list[str] = field(default_factory=list)


def _normalise_response(text: str) -> str:
    value = unicodedata.normalize("NFKC", text).strip().casefold()
    return " ".join(value.split())


def _explicit_approval_response(
    text: str,
    *,
    pending: bool,
) -> str | None:
    """Recognise an explicit owner yes/no (see voice_approval); never consult the LLM.

    Only an utterance made up entirely of approval or rejection words plus
    harmless fillers qualifies ("sari, move pannu"). A question or any other
    content ("what does approve mean?") is not a decision.
    """
    if not pending:
        return None
    return classify_response(text)


_SENTENCE_BREAK = re.compile(r"(?<=[.?!।])\s+|\n+")
_COMPOUND_CUES = (" and then ", " also ", " plus ", " and ", " apram ", " appuram ", " aprom ", " um ")


def _split_sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_BREAK.split(text) if part and part.strip()]


def _is_compound(original: str) -> tuple[bool, bool]:
    """(compound, multi_sentence). Cues are checked on the Latin-letter form too, so
    Tamil-script sentences are covered; two real sentences are compound without any cue."""
    latin = f" {_normalise_response(tamil_to_latin(original))} "
    spoken = f" {_normalise_response(original)} "
    cue = any(c in latin or c in spoken for c in _COMPOUND_CUES)
    sentences = [s for s in _split_sentences(original) if len(s.split()) >= 2]
    multi_sentence = len(sentences) >= 2
    return cue or multi_sentence, multi_sentence


def _interpret_sentences_with_rules(
    original: str, sentences: list[str], common_args: dict,
) -> VoiceInterpretation | None:
    """Deterministic fallback for a multi-sentence utterance when the LLM gave no split:
    one operation per sentence, in spoken order. A sentence the rules cannot read stays
    in the list as an `unknown` operation, so nothing is silently dropped."""
    base = voice_rules_adapter.interpret(original, **common_args)
    operations = []
    for sentence in sentences:
        piece = voice_rules_adapter.interpret(sentence, **common_args)
        operations.extend(piece.operations)
    if len(operations) < 2:
        return None
    base = base.model_copy(deep=True)
    base.operations = operations
    base.metadata.warnings.append("Multi-sentence utterance split deterministically.")
    return base


def _neutralise_llm_approval_actions(
    interpretation: VoiceInterpretation | None,
) -> VoiceInterpretation | None:
    """An LLM must never produce an executable approval/rejection action."""
    if interpretation is None:
        return None

    result = interpretation.model_copy(deep=True)
    changed = False

    for operation in result.operations:
        if operation.action in {OperationAction.YES, OperationAction.NO}:
            operation.action = OperationAction.UNKNOWN
            operation.status = OperationStatus.NEEDS_CLARIFICATION
            changed = True

    if changed:
        result.metadata.warnings.append(
            "LLM-generated yes/no actions were neutralised. "
            "Owner approval must be validated independently."
        )

    return result


def orchestrate(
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
    facts: dict[str, Any] | None = None,
    prior_statuses: dict[str, str] | None = None,
) -> OrchestrationResult:
    """
    Interpret, reconcile, and plan an utterance.

    This function never accesses the database, resolves products, creates
    proposals, approves operations, or executes business mutations.

    Approval responses are recognised independently of both interpreters.
    The caller must still validate the active proposal and owner identity
    before performing any approval action.
    """
    original = text.strip()
    if not original:
        return OrchestrationResult(
            status="rejected",
            warnings=["Utterance text cannot be empty."],
        )

    approval_response = _explicit_approval_response(
        original,
        pending=pending,
    )
    if approval_response is not None:
        return OrchestrationResult(
            status="approval_response",
            approval_response=approval_response,
            warnings=[
                "Explicit response detected. The caller must validate the "
                "pending proposal before confirming or cancelling it."
            ],
        )

    # A bare "sari"/"vendaam" with no proposal waiting is a yes/no to nothing. Say so
    # instead of sending it through intent parsing (where it could be misread).
    if not pending and classify_response(original) is not None:
        return OrchestrationResult(
            status="no_pending_proposal",
            warnings=["An explicit yes/no was received but no proposal is pending."],
        )

    customers = customers or []
    suppliers = suppliers or []
    brands = brands or []
    warnings: list[str] = []

    common_args = {
        "pending": pending,
        "customers": customers,
        "suppliers": suppliers,
        "brands": brands,
        "session_id": session_id,
        "utterance_id": utterance_id,
        "language_code": language_code,
        "stt_provider": stt_provider,
        "stt_request_id": stt_request_id,
    }

    rules_result = None
    llm_result = None

    # Deterministic interpretation.
    try:
        rules_result = voice_rules_adapter.interpret(
            original,
            **common_args,
        )
    except Exception as exc:
        warnings.append(
            f"Rules interpreter failed: {type(exc).__name__}"
        )

    # Use the LLM as a fallback when rules cannot identify the intent. This
    # keeps deterministic results stable and avoids needless provider calls.
    multi_action_cue, multi_sentence = _is_compound(original)
    if rules_result is None or (
        len(rules_result.operations) == 1
        and rules_result.operations[0].action == OperationAction.UNKNOWN
    ) or multi_action_cue:
        try:
            llm_result = voice_llm_interpreter.interpret(original, **common_args)
            if not multi_action_cue:
                llm_result = _neutralise_llm_approval_actions(llm_result)
        except Exception as exc:
            warnings.append(
                f"LLM interpreter failed: {type(exc).__name__}"
            )

    # Reconcile both independent interpretations.
    try:
        interpretation = voice_reconciliation.reconcile(
            rules_result,
            llm_result,
        )
    except Exception as exc:
        warnings.append(
            f"Interpretation reconciliation failed: {type(exc).__name__}"
        )
        interpretation = None

    if multi_action_cue and llm_result is not None and len(llm_result.operations) > 1:
        # Preserve all distinct actions from the model and let the adapter
        # stage the utterance. It must never dispatch only the first action.
        interpretation = llm_result.model_copy(deep=True)
        if rules_result is not None and rules_result.operations:
            interpretation.metadata.warnings.extend(rules_result.metadata.warnings)
    elif multi_sentence and (interpretation is None or len(interpretation.operations) <= 1):
        # The LLM gave no split (no key, timeout, or it saw one operation). The rule parser
        # reads one operation per utterance and would merge two sentences into one wrong
        # operation, so split the sentences ourselves.
        try:
            split = _interpret_sentences_with_rules(
                original, [s for s in _split_sentences(original) if len(s.split()) >= 2], common_args,
            )
        except Exception as exc:
            warnings.append(f"Sentence split failed: {type(exc).__name__}")
            split = None
        if split is not None:
            interpretation = split

    if interpretation is None:
        return OrchestrationResult(
            status="interpretation_failed",
            warnings=warnings
            + ["No valid canonical interpretation was produced."],
        )

    if session_id and interpretation.context.session_id != session_id:
        return OrchestrationResult(
            status="rejected",
            interpretation=interpretation,
            warnings=warnings
            + ["Interpretation session does not match the requested session."],
        )

    # The rules interpreter can also recognise yes/no. Do not pass those
    # actions into the legacy executor through the normal operation path.
    for operation in interpretation.operations:
        if operation.action in {OperationAction.YES, OperationAction.NO}:
            operation.action = OperationAction.UNKNOWN
            operation.status = OperationStatus.NEEDS_CLARIFICATION
            warnings.append(
                "A yes/no operation was neutralised. Approval handling "
                "must use the independent explicit-response path."
            )

    interpretation.metadata.warnings.extend(warnings)

    # Build a non-executing dependency and condition plan.
    try:
        plan = voice_planner.build_execution_plan(
            interpretation,
            facts=facts,
            prior_statuses=prior_statuses,
        )
    except Exception as exc:
        return OrchestrationResult(
            status="planning_failed",
            interpretation=interpretation,
            warnings=warnings
            + [f"Execution planning failed: {type(exc).__name__}"],
        )

    # The adapter only prepares a legacy payload. It never executes it.
    try:
        legacy = voice_legacy_adapter.adapt_execution_plan(
            interpretation,
            plan,
        )
    except Exception as exc:
        return OrchestrationResult(
            status="adapter_failed",
            interpretation=interpretation,
            plan=plan,
            warnings=warnings
            + [f"Legacy adapter failed: {type(exc).__name__}"],
        )

    if legacy.status == "ready":
        status = "ready_for_legacy_validation"
    elif legacy.status == "staged":
        status = "staged"
    else:
        status = "rejected"

    return OrchestrationResult(
        status=status,
        interpretation=interpretation,
        plan=plan,
        legacy=legacy,
        warnings=warnings,
    )
