"""#1 Chrome's top guesses: keep the one that fits the shop. #3 LLM picks an item from a shortlist."""
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import actions, parser_llm
from app.main import app
from app.models import Item


def label_id(db, label):
    return next(i.id for i in db.scalars(select(Item)) if i.label == label)


# ---------- #1: several guesses from Chrome ----------

def test_the_guess_that_fits_the_catalogue_wins(db):
    # Chrome's first guess was the misheard one (from the sentence log); its second was right.
    out = actions.interpret(db, "Murugan hand belt 838 kettaaru illa",
                            alternatives=["Murugan fan belt a38 kettaaru illa"])
    assert out["heard"] == "Murugan fan belt a38 kettaaru illa"
    assert "Fan belt A38" in out["reply_en"]


def test_chromes_first_guess_wins_a_tie(db):
    out = actions.interpret(db, "Anchor bolt 10 mm evlo irukku", alternatives=["Anchor bolt 10 mm evlo iruku"])
    assert out["heard"] == "Anchor bolt 10 mm evlo irukku"


def test_a_guess_that_means_nothing_never_beats_one_that_does(db):
    out = actions.interpret(db, "hmm hmm", alternatives=["Innaikku enna order pannanum"])
    assert out["intent"] == "briefing"


def test_api_limits_the_number_of_guesses(db):
    client = TestClient(app)
    assert client.post("/api/interpret", json={"text": "a b", "alternatives": ["x"] * 6}).status_code == 422


# ---------- #3: LLM picks from a shortlist ----------

def fake_llm(monkeypatch, answer):
    calls = []

    def pick(text, items):
        calls.append([i.label for i in items])
        return answer(items)

    monkeypatch.setattr(parser_llm, "provider", lambda: ("key", "url", "model"))
    monkeypatch.setattr(parser_llm, "pick_item", pick)
    return calls


def test_llm_settles_which_one_from_the_shortlist(db, monkeypatch):
    calls = fake_llm(monkeypatch, lambda items: next(i for i in items if i.label == "Fan belt A38"))
    out = actions.interpret(db, "hand belt 838 evlo irukku")
    assert out["item"]["label"] == "Fan belt A38"
    assert "Fan belt A38" in calls[0] and len(calls[0]) <= 10


def test_llm_not_sure_means_edhu_as_before(db, monkeypatch):
    fake_llm(monkeypatch, lambda items: None)
    assert actions.interpret(db, "fan belt evlo irukku")["reply_ta"] == "Edhu?"


def test_no_key_means_no_llm_call(db, monkeypatch):
    monkeypatch.setattr(parser_llm, "pick_item", lambda *a: (_ for _ in ()).throw(AssertionError("called")))
    assert actions.interpret(db, "fan belt evlo irukku")["reply_ta"] == "Edhu?"


def test_pick_item_rejects_ids_not_on_the_shortlist(db, monkeypatch):
    items = db.scalars(select(Item).limit(3)).all()
    monkeypatch.setattr(parser_llm, "_chat", lambda system, payload: {"item_id": 99999})
    assert parser_llm.pick_item("anything", items) is None
    monkeypatch.setattr(parser_llm, "_chat", lambda system, payload: {"item_id": items[1].id})
    assert parser_llm.pick_item("anything", items) == items[1]


# Found with the local model on 28 Nov: it picked Fan belt A38 for "fan belt evlo irukku".
def test_llm_guess_without_a_telling_word_is_refused(db, monkeypatch):
    fake_llm(monkeypatch, lambda items: next(i for i in items if i.label == "Fan belt A38"))
    assert actions.interpret(db, "fan belt evlo irukku")["reply_ta"] == "Edhu?"  # A38 or A42 was never said


def test_llm_never_picks_a_size_that_was_not_said(db, monkeypatch):
    fake_llm(monkeypatch, lambda items: next(i for i in items if i.label == "CPVC elbow 1 inch"))
    assert actions.interpret(db, "CPVC elbow evlo irukku")["reply_ta"] == "Edhu?"


# Review of PR #19: a spoken quantity ("12 box") must not count as the size 12 mm.
def test_a_quantity_is_not_taken_for_a_size(db, monkeypatch):
    fake_llm(monkeypatch, lambda items: next(i for i in items if i.label == "Anchor bolt 12 mm"))
    assert actions.interpret(db, "12 box anchor bolt evlo irukku")["reply_ta"] == "Edhu?"


# Review of PR #19: "belt" vs "bolt" scores exactly 75, so a near-miss word must not count as said.
def test_bolt_is_not_heard_as_belt():
    picked, other = Item(id=1, name="V belt"), Item(id=2, name="Hose pipe")
    assert not actions._told_apart("bolt evlo irukku", picked, [picked, other])
