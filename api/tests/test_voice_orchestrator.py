
from types import SimpleNamespace

import pytest

from app import voice_orchestrator as orchestrator
from app.voice_schema import OperationAction


def test_empty_utterance_is_rejected():
    result = orchestrator.orchestrate("   ")

    assert result.status == "rejected"
    assert result.interpretation is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("yes", "approve"),
        ("YES", "approve"),
        ("  yes   confirm ", "approve"),
        ("ஆம்", "approve"),
        ("no", "reject"),
        ("cancel", "reject"),
        ("இல்லை", "reject"),
    ],
)
def test_explicit_approval_response_requires_pending_proposal(text, expected):
    result = orchestrator.orchestrate(text, pending=True)

    assert result.status == "approval_response"
    assert result.approval_response == expected
    assert result.interpretation is None


def test_yes_without_pending_proposal_is_not_approval():
    result = orchestrator.orchestrate("yes", pending=False)

    assert result.status != "approval_response"


def test_llm_yes_action_is_neutralised():
    class FakeStatus:
        NEEDS_CLARIFICATION = "needs_clarification"

    operation = SimpleNamespace(
        action=OperationAction.YES,
        status=FakeStatus(),
    )
    metadata = SimpleNamespace(warnings=[])
    interpretation = SimpleNamespace(
        operations=[operation],
        metadata=metadata,
        model_copy=lambda deep=True: interpretation,
    )

    result = orchestrator._neutralise_llm_approval_actions(interpretation)

    assert result.operations[0].action == OperationAction.UNKNOWN
    assert result.operations[0].status == "needs_clarification"
    assert result.metadata.warnings


def test_normalisation_handles_unicode_and_whitespace():
    assert orchestrator._normalise_response("  YES   CONFIRM ") == "yes confirm"


def test_rules_result_skips_llm_for_ordinary_utterance(monkeypatch):
    from app import voice_rules_adapter, voice_llm_interpreter
    from app.voice_schema import (
        InterpretationContext, InterpretationMetadata, InterpretationSource,
        Operation, OperationStatus, OperationTarget, Quantity, QuantityType,
        Utterance, VoiceInterpretation,
    )

    rules = VoiceInterpretation(
        utterance=Utterance(id="u1", original_text="how many anchor bolts are there", normalized_text="how many anchor bolts are there"),
        context=InterpretationContext(),
        operations=[Operation(id="r1", action=OperationAction.ASK_STOCK, target=OperationTarget(), quantity=Quantity(type=QuantityType.UNSPECIFIED), status=OperationStatus.INTERPRETED)],
        metadata=InterpretationMetadata(source=InterpretationSource.RULES),
    )

    monkeypatch.setattr(voice_rules_adapter, "interpret", lambda *a, **k: rules)
    monkeypatch.setattr(voice_llm_interpreter, "interpret", lambda *a, **k: pytest.fail("unexpected LLM call"))
    monkeypatch.setattr(orchestrator.voice_reconciliation, "reconcile", lambda rules, llm: rules)
    monkeypatch.setattr(orchestrator.voice_planner, "build_execution_plan", lambda *a, **k: "plan")
    monkeypatch.setattr(orchestrator.voice_legacy_adapter, "adapt_execution_plan", lambda *a: SimpleNamespace(status="ready"))

    result = orchestrator.orchestrate("how many anchor bolts are there")

    assert result.status == "ready_for_legacy_validation"
    assert result.interpretation.operations[0].action == OperationAction.ASK_STOCK


def test_unknown_rules_result_uses_llm_fallback(monkeypatch):
    from app import voice_rules_adapter, voice_llm_interpreter
    from app.voice_schema import (
        InterpretationContext, InterpretationMetadata, InterpretationSource,
        Operation, OperationTarget, Quantity, QuantityType, Utterance,
        VoiceInterpretation,
    )

    text = "unrecognized sentence"
    unknown = VoiceInterpretation(
        utterance=Utterance(id="u1", original_text=text, normalized_text=text),
        context=InterpretationContext(),
        operations=[Operation(id="r1", action=OperationAction.UNKNOWN)],
        metadata=InterpretationMetadata(source=InterpretationSource.RULES),
    )
    llm = VoiceInterpretation(
        utterance=Utterance(id="u2", original_text=text, normalized_text=text),
        context=InterpretationContext(),
        operations=[Operation(id="l1", action=OperationAction.BRIEFING, quantity=Quantity(type=QuantityType.UNSPECIFIED))],
        metadata=InterpretationMetadata(source=InterpretationSource.LLM),
    )

    monkeypatch.setattr(voice_rules_adapter, "interpret", lambda *a, **k: unknown)
    monkeypatch.setattr(voice_llm_interpreter, "interpret", lambda *a, **k: llm)
    monkeypatch.setattr(orchestrator.voice_reconciliation, "reconcile", lambda rules, model: model)
    monkeypatch.setattr(orchestrator.voice_planner, "build_execution_plan", lambda *a, **k: "plan")
    monkeypatch.setattr(orchestrator.voice_legacy_adapter, "adapt_execution_plan", lambda *a: SimpleNamespace(status="ready"))

    result = orchestrator.orchestrate("unrecognized sentence")

    assert result.status == "ready_for_legacy_validation"
    assert result.interpretation.operations[0].action == OperationAction.BRIEFING


def test_multi_action_llm_result_is_staged_whole(monkeypatch):
    from app import voice_rules_adapter, voice_llm_interpreter
    from app.voice_schema import (
        InterpretationContext, InterpretationMetadata, InterpretationSource,
        Operation, OperationTarget, Quantity, QuantityType, Utterance,
        VoiceInterpretation,
    )

    utterance = Utterance(id="u1", original_text="sell two bolts and move one box", normalized_text="sell two bolts and move one box")
    rules = VoiceInterpretation(utterance=utterance, context=InterpretationContext(), operations=[Operation(id="r1", action=OperationAction.SALE)], metadata=InterpretationMetadata(source=InterpretationSource.RULES))
    llm = VoiceInterpretation(utterance=utterance, context=InterpretationContext(), operations=[Operation(id="l1", action=OperationAction.SALE), Operation(id="l2", action=OperationAction.MOVE)], metadata=InterpretationMetadata(source=InterpretationSource.LLM))
    staged = SimpleNamespace(status="staged", staged_operation_ids=["l1", "l2"], reason="legacy_executor_accepts_one_operation")
    monkeypatch.setattr(voice_rules_adapter, "interpret", lambda *a, **k: rules)
    monkeypatch.setattr(voice_llm_interpreter, "interpret", lambda *a, **k: llm)
    monkeypatch.setattr(orchestrator.voice_reconciliation, "reconcile", lambda *a: None)
    monkeypatch.setattr(orchestrator.voice_planner, "build_execution_plan", lambda *a, **k: "plan")
    monkeypatch.setattr(orchestrator.voice_legacy_adapter, "adapt_execution_plan", lambda *a: staged)

    result = orchestrator.orchestrate("sell two bolts and move one box")

    assert result.status == "staged"
    assert result.legacy.staged_operation_ids == ["l1", "l2"]
