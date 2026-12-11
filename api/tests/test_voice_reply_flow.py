"""End-to-end through postgres_api._voice_reply (real orchestrator, real rule parser), with the
database helpers faked. Covers the reported voice failures. No LLM key is configured, so these
also prove the no-key path behaves."""
from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app import parser_llm, postgres_api

SHOWCASE, GODOWN = uuid.UUID(int=11), uuid.UUID(int=12)
FUSE = {"id": uuid.UUID(int=21), "name": "Fuse 10A", "base_unit": "pcs"}
PENDING = {"id": uuid.UUID(int=2)}


class FakeDB:
    def __init__(self):
        self.info = {}


class Harness:
    def __init__(self, monkeypatch, *, pending=None, prior=None):
        self.confirmed, self.cancelled, self.saved = [], [], []
        m = monkeypatch
        m.setattr(postgres_api, "_shop", lambda db: uuid.UUID(int=1))
        m.setattr(postgres_api, "_all", self._all)
        m.setattr(postgres_api, "_one", lambda *a, **k: None)
        m.setattr(postgres_api, "_pending_proposal", lambda db: pending)
        m.setattr(postgres_api, "_voice_context_for_session", lambda *a: SimpleNamespace(
            TERMINAL_EXECUTION_STATES=set(), get_operations=lambda s: [], ingest=lambda i: None))
        m.setattr(postgres_api, "_recent_clarification", lambda db, sid: prior)
        m.setattr(postgres_api, "_find_product", self._find)
        m.setattr(postgres_api, "_locations", lambda db: {"showcase": SHOWCASE, "godown": GODOWN})
        m.setattr(postgres_api, "_legacy_item", lambda db, pid: {"id": pid, "label": "Fuse 10A"})
        m.setattr(postgres_api, "_save_voice_proposal", self._save)
        m.setattr(postgres_api, "_confirm_proposal", lambda db, pid, key, commit=True: self.confirmed.append(pid) or {"decision": "confirmed"})
        m.setattr(postgres_api, "_cancel_proposal", lambda db, pid, commit=True: self.cancelled.append(pid) or {"decision": "cancelled"})
        m.setattr(parser_llm, "provider", lambda: None)  # no key: rules + deterministic split only

    def _all(self, db, sql, **kw):
        if "inventory_balances" in sql:
            return [{"location_id": GODOWN, "quantity": Decimal(20)}, {"location_id": SHOWCASE, "quantity": Decimal(2)}]
        return []

    @staticmethod
    def _find(db, phrase, size=None, brand=None):
        return (FUSE, []) if phrase and "fuse" in phrase.lower() else (None, [])

    def _save(self, db, proposal_type, entity_type, entity_id, payload):
        self.saved.append(payload)
        return {"id": uuid.UUID(int=99)}

    def say(self, text, item_id=None):
        return postgres_api._voice_reply(FakeDB(), SimpleNamespace(text=text, item_id=item_id), uuid.UUID(int=3))


@pytest.mark.parametrize("text", ["சரி", "சரி, move பண்ணு", "ஆமாம் move பண்ணு", "yes", "confirm"])
def test_approval_with_a_pending_proposal_confirms_exactly_once(monkeypatch, text):
    h = Harness(monkeypatch, pending=PENDING)
    assert h.say(text) == {"decision": "confirmed"}
    assert h.confirmed == [PENDING["id"]] and h.cancelled == [] and h.saved == []


@pytest.mark.parametrize("text", ["வேண்டாம்", "வேண்டாம், cancel பண்ணு", "இல்லை", "no", "cancel"])
def test_rejection_cancels_the_pending_proposal(monkeypatch, text):
    h = Harness(monkeypatch, pending=PENDING)
    assert h.say(text) == {"decision": "cancelled"}
    assert h.cancelled == [PENDING["id"]] and h.confirmed == []


@pytest.mark.parametrize("text", ["What does approve mean?", "I don't know whether to approve", "Tell me what cancel means"])
def test_sentences_that_merely_mention_approval_do_nothing(monkeypatch, text):
    h = Harness(monkeypatch, pending=PENDING)
    h.say(text)
    assert h.confirmed == [] and h.cancelled == [] and h.saved == []


@pytest.mark.parametrize("text", ["சரி", "சரி, move பண்ணு", "ஆமாம் move பண்ணு", "yes", "வேண்டாம்", "cancel"])
def test_yes_or_no_without_a_pending_proposal_executes_nothing(monkeypatch, text):
    h = Harness(monkeypatch, pending=None)
    out = h.say(text)
    assert out["reply_en"] == "Nothing waiting for confirmation."
    assert h.confirmed == [] and h.cancelled == [] and h.saved == []


def test_unclear_yes_while_pending_does_not_claim_nothing_is_waiting(monkeypatch):
    h = Harness(monkeypatch, pending=PENDING)
    out = h.say("ok ok sari but wait")
    assert "Nothing waiting" not in out.get("reply_en", "")
    assert h.confirmed == [] and h.cancelled == []


def test_show_my_stock_asks_which_product_without_an_llm(monkeypatch):
    out = Harness(monkeypatch).say("Show my stock.")
    assert out["intent"] == "ask_stock"
    assert out["reply_en"] == "Which product's stock would you like to check?"
    assert out["_clarification_slots"]["intent"] == "ask_stock"


def test_followup_product_answers_the_pending_stock_question(monkeypatch):
    prior = {"intent": "ask_stock", "item": None}
    out = Harness(monkeypatch, prior=prior).say("Fuse 10A.")
    assert out["intent"] == "ask_stock" and out["item"]["label"] == "Fuse 10A"
    assert out["reply_en"].startswith("Showcase 2, godown 20")


def test_unrelated_question_does_not_inherit_ask_stock(monkeypatch):
    prior = {"intent": "ask_stock", "item": None}
    out = Harness(monkeypatch, prior=prior).say("What is your name?")
    assert out["intent"] == "unknown"
    assert "stock" not in out["reply_en"].lower()


def test_one_box_is_never_silently_one_pcs(monkeypatch):
    h = Harness(monkeypatch)
    out = h.say("Fuse 10A ஒரு box godown-ல இருந்து showcase-க்கு move பண்ணு.")
    assert h.saved == [] and "proposal" not in out
    assert "box" in out["reply_en"] and "pcs" in out["reply_en"] and "Move 1 pcs" not in out["reply_en"]
    assert out["_clarification_slots"]["unit"] == "box"


def test_five_box_also_asks(monkeypatch):
    h = Harness(monkeypatch)
    out = h.say("Godown-ல இருந்து fuse 5 box showcase-க்கு move பண்ணு.")
    assert h.saved == [] and "5 pcs" not in out["reply_en"]


def test_pcs_is_proposed_with_the_exact_quantity(monkeypatch):
    h = Harness(monkeypatch)
    out = h.say("Godown-ல இருந்து fuse 5 pcs showcase-க்கு move பண்ணு.")
    assert out["reply_en"] == "Move 5 pcs of Fuse 10A to showcase. OK?"
    assert h.saved[0]["quantity"] == 5 and h.saved[0]["from"] == "godown" and h.saved[0]["to"] == "showcase"
    assert out["proposal"]["unit"] == "pcs"


def test_answering_the_pcs_question_completes_the_move(monkeypatch):
    prior = {"intent": "move", "item": "fuse", "qty": 1, "unit": "box", "from": "godown", "to": "showcase"}
    # The owner now says only "10 pcs": a quantity answer with its own unit. Nothing was missing in `prior`
    # except that the conversion was unknown, so the prior must carry qty=None for the follow-up to apply.
    prior = {**prior, "qty": None, "unit": "box"}
    out = Harness(monkeypatch, prior=prior).say("10 pcs")
    assert out["reply_en"] == "Move 10 pcs of Fuse 10A to showcase. OK?"


def test_two_sentences_are_never_reduced_to_one_action(monkeypatch):
    h = Harness(monkeypatch)
    out = h.say("Fire belt எவ்வளோ இருக்கு? Godown-ல இருந்து 2 box fuse box-அ showcase-க்கு move பண்ணு.")
    assert out.get("staged") is True
    assert h.saved == [] and h.confirmed == []
    text = out["reply_en"]
    assert "I have not done any of them" in text and "ask stock" in text and "move" in text
    assert out["intent"] == "unknown"


def test_english_compound_request_is_not_dropped(monkeypatch):
    h = Harness(monkeypatch)
    out = h.say("Check Fan Belt A42 stock. Move 2 pcs Fuse 10A from godown to showcase.")
    assert out.get("staged") is True and h.saved == []
