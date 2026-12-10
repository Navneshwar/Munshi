"""Regression tests for the PostgreSQL /interpret voice boundary."""
from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from app import postgres_api
from app.voice_schema import (
    InterpretationContext,
    InterpretationMetadata,
    InterpretationSource,
    Operation,
    OperationAction,
    OperationTarget,
    Quantity,
    QuantityType,
    Utterance,
    VoiceInterpretation,
)


def make_interpretation(
    *, operation_id: str = "op-1", turn_id: str = "turn-1", session_id: str = "session-1"
):
    return VoiceInterpretation(
        schema_version="1.0",
        utterance=Utterance(
            id=turn_id,
            original_text="Move two boxes.",
            normalized_text="move two boxes",
        ),
        context=InterpretationContext(session_id=session_id),
        operations=[
            Operation(
                id=operation_id,
                action=OperationAction.MOVE,
                target=OperationTarget(product_name="anchor bolt"),
                quantity=Quantity(type=QuantityType.ABSOLUTE, value=2, unit="box"),
                source_location="godown",
                destination_location="showcase",
            )
        ],
        metadata=InterpretationMetadata(source=InterpretationSource.RULES),
    )


class FakeDB:
    def __init__(self):
        self.info = {}
        self.committed = False
        self.rolled_back = False

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class EmptyContext:
    TERMINAL_EXECUTION_STATES = {"completed", "failed", "cancelled"}

    def get_operations(self, session_id):
        return []

    def ingest(self, interpretation):
        pass


def _patch_voice_reply_dependencies(monkeypatch, *, parser_intent="yes", approval_response=None):
    from app import parser_llm, parser_rules

    monkeypatch.setattr(postgres_api, "_shop", lambda db: uuid.UUID(int=1))
    monkeypatch.setattr(postgres_api, "_all", lambda *args, **kwargs: [])
    monkeypatch.setattr(postgres_api, "_one", lambda *args, **kwargs: None)
    monkeypatch.setattr(postgres_api, "_pending_proposal", lambda db: {"id": uuid.UUID(int=2)})
    monkeypatch.setattr(postgres_api, "_voice_context_for_session", lambda *args: EmptyContext())
    monkeypatch.setattr(parser_rules, "parse", lambda *args, **kwargs: {"intent": parser_intent})
    monkeypatch.setattr(parser_llm, "provider", lambda: True)
    monkeypatch.setattr(parser_llm, "parse", lambda *args, **kwargs: {"intent": parser_intent})

    def orchestrate(*args, **kwargs):
        return SimpleNamespace(
            status="approval_response" if approval_response else "interpretation_failed",
            interpretation=None,
            legacy=None,
            approval_response=approval_response,
            warnings=[],
        )

    monkeypatch.setattr(postgres_api.voice_orchestrator if hasattr(postgres_api, "voice_orchestrator") else __import__("app.voice_orchestrator", fromlist=["orchestrate"]), "orchestrate", orchestrate, raising=False)


def test_parser_or_llm_yes_cannot_approve_pending_proposal(monkeypatch):
    _patch_voice_reply_dependencies(monkeypatch, parser_intent="yes", approval_response=None)
    monkeypatch.setattr(postgres_api, "_confirm_proposal", lambda *a, **k: pytest.fail("must not confirm"))
    monkeypatch.setattr(postgres_api, "_cancel_proposal", lambda *a, **k: pytest.fail("must not cancel"))
    # A yes-sounding sentence that is not an explicit decision, while a proposal IS pending, must not
    # say "nothing waiting"; it asks the owner to confirm or cancel clearly.
    monkeypatch.setattr("app.replies.confirm_unclear", lambda: {"intent": "unknown", "reply_en": "No explicit approval."})

    result = postgres_api._voice_reply(
        FakeDB(),
        SimpleNamespace(text="maybe yes, but not yet", item_id=None),
        uuid.UUID(int=3),
    )

    assert result["reply_en"] == "No explicit approval."


@pytest.mark.parametrize(
    ("approval_response", "expected"),
    [("approve", "confirmed"), ("reject", "cancelled")],
)
def test_only_orchestrator_exact_phrase_response_decides_pending_proposal(
    monkeypatch, approval_response, expected
):
    _patch_voice_reply_dependencies(
        monkeypatch,
        parser_intent="unknown",
        approval_response=approval_response,
    )
    monkeypatch.setattr(
        postgres_api,
        "_confirm_proposal",
        lambda *a, **k: {"decision": "confirmed"},
    )
    monkeypatch.setattr(
        postgres_api,
        "_cancel_proposal",
        lambda *a, **k: {"decision": "cancelled"},
    )

    result = postgres_api._voice_reply(
        FakeDB(),
        SimpleNamespace(text="yes", item_id=None),
        uuid.UUID(int=3),
    )

    assert result["decision"] == expected


def test_context_restores_canonical_interpretation_from_nested_extracted_slots(monkeypatch):
    interpretation = make_interpretation(session_id=str(uuid.UUID(int=3)))
    monkeypatch.setattr(postgres_api, "_shop", lambda db: uuid.UUID(int=1))
    monkeypatch.setattr(
        postgres_api,
        "_all",
        lambda *args, **kwargs: [
            {"extracted_slots": {
                "voice_turn_id": "turn-1",
                "extracted": {
                    "canonical_interpretation": interpretation.model_dump(mode="json")
                },
            }}
        ],
    )

    manager = postgres_api._voice_context_for_session(FakeDB(), uuid.UUID(int=3))

    record = manager.get_operation(str(uuid.UUID(int=3)), "op-1")
    assert record is not None
    assert record.operation.action == OperationAction.MOVE
    # Canonical interpretation is not proof that the operation executed.
    assert record.execution_state == "not_started"
    assert record.approval_state == "not_required"


def test_interpret_persists_orchestration_metadata_without_undefined_reference(monkeypatch):
    db = FakeDB()
    session_id = uuid.UUID(int=3)
    interpretation = make_interpretation()
    orchestration = SimpleNamespace(
        status="ready_for_legacy_validation",
        interpretation=interpretation,
        approval_response=None,
        warnings=["test warning"],
    )
    captured_turns = []

    monkeypatch.setattr(postgres_api, "_session_id", lambda _db: session_id)
    monkeypatch.setattr(
        postgres_api,
        "_turn",
        lambda *args, **kwargs: captured_turns.append((args, kwargs)),
    )

    def fake_voice_reply(_db, _body, _session_id):
        _db.info["_voice_orchestration"] = orchestration
        return {
            "intent": "move",
            "confirmation_required": True,
            "reply_en": "Please confirm the move.",
        }

    monkeypatch.setattr(postgres_api, "_voice_reply", fake_voice_reply)

    response = postgres_api.interpret(
        postgres_api.InterpretBody(text="Move two boxes."),
        idempotency_key=None,
        db=db,
    )

    assert response["heard"] == "Move two boxes."
    assert db.committed
    outbound = next(call for call in captured_turns if call[0][2] == "outbound")
    persisted_slots = outbound[0][6]
    assert persisted_slots["extracted"]["canonical_interpretation"]["operations"][0]["id"] == "op-1"
    assert persisted_slots["extracted"]["orchestration_status"] == "ready_for_legacy_validation"
    assert persisted_slots["extracted"]["orchestration_warnings"] == ["test warning"]
    assert "_voice_orchestration" not in db.info


def test_context_is_hydrated_before_planning_and_unknown_history_stays_blocked(monkeypatch):
    from app import parser_llm, parser_rules, voice_orchestrator

    loaded = {"value": False}

    class HistoricalContext(EmptyContext):
        def get_operations(self, session_id):
            assert session_id == str(uuid.UUID(int=3))
            return [
                SimpleNamespace(
                    operation=SimpleNamespace(id="previous-op"),
                    execution_state="not_started",
                )
            ]

    def load_context(*args):
        loaded["value"] = True
        return HistoricalContext()

    def orchestrate(*args, **kwargs):
        assert loaded["value"], "context must be hydrated before planning"
        assert kwargs["prior_statuses"] == {"previous-op": "unknown"}
        return SimpleNamespace(
            status="interpretation_failed",
            interpretation=None,
            legacy=None,
            approval_response=None,
            warnings=[],
        )

    monkeypatch.setattr(postgres_api, "_shop", lambda db: uuid.UUID(int=1))
    monkeypatch.setattr(postgres_api, "_all", lambda *args, **kwargs: [])
    monkeypatch.setattr(postgres_api, "_one", lambda *args, **kwargs: None)
    monkeypatch.setattr(postgres_api, "_pending_proposal", lambda db: None)
    monkeypatch.setattr(postgres_api, "_voice_context_for_session", load_context)
    monkeypatch.setattr(parser_rules, "parse", lambda *a, **k: {"intent": "unknown"})
    monkeypatch.setattr(parser_llm, "provider", lambda: False)
    monkeypatch.setattr(voice_orchestrator, "orchestrate", orchestrate)
    monkeypatch.setattr("app.replies.did_not_hear", lambda: {"intent": "unknown", "reply_en": "Unclear."})

    result = postgres_api._voice_reply(
        FakeDB(),
        SimpleNamespace(text="an unclear phrase", item_id=None),
        uuid.UUID(int=3),
    )

    assert result["reply_en"] == "Unclear."


def test_completed_idempotency_key_replays_saved_response(monkeypatch):
    import hashlib
    import json

    body = postgres_api.InterpretBody(text="Move two boxes.")
    request_data = {
        "text": body.text.strip(),
        "item_id": None,
        "alternatives": [],
    }
    request_hash = hashlib.sha256(
        json.dumps(request_data, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    saved = {"heard": body.text, "reply_en": "Saved response."}
    responses = [
        None,
        {
            "operation_type": "voice.interpret",
            "request_hash": request_hash,
            "status": "completed",
        },
        {"response": saved},
    ]

    monkeypatch.setattr(postgres_api, "_shop", lambda db: uuid.UUID(int=1))
    monkeypatch.setattr(postgres_api, "_one", lambda *a, **k: responses.pop(0))
    monkeypatch.setattr(
        postgres_api,
        "_voice_reply",
        lambda *a, **k: pytest.fail("completed idempotent request must not be reinterpreted"),
    )

    result = postgres_api.interpret(body, idempotency_key="voice-key-1", db=FakeDB())

    assert result == saved


def test_idempotency_key_reuse_with_different_request_is_rejected(monkeypatch):
    from fastapi import HTTPException

    body = postgres_api.InterpretBody(text="Move two boxes.")
    responses = [
        None,
        {
            "operation_type": "voice.interpret",
            "request_hash": "not-the-same-request",
            "status": "completed",
        },
    ]

    monkeypatch.setattr(postgres_api, "_shop", lambda db: uuid.UUID(int=1))
    monkeypatch.setattr(postgres_api, "_one", lambda *a, **k: responses.pop(0))

    with pytest.raises(HTTPException) as error:
        postgres_api.interpret(body, idempotency_key="voice-key-1", db=FakeDB())

    assert error.value.status_code == 409
