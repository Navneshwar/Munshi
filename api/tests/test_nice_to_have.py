"""Nice-to-haves: "Idha maranthudu" (forget) and learning the owner's word after an "Edhu?" pick."""
from sqlalchemy import select

from app import actions
from app.models import CustomerRequest, Item, ItemAlias, Proposal


def ask(db, text, item_id=None):
    return actions.interpret(db, text, item_id)


def label_id(db, label):
    return next(i.id for i in db.scalars(select(Item)) if i.label == label)


def test_forget_undoes_the_last_request(db):
    saved = ask(db, "Murugan truck air filter kettaaru, illa")["saved_request_id"]
    out = ask(db, "Idha maranthudu")
    assert out["reply_en"].startswith("OK, forgot")
    assert db.get(CustomerRequest, saved).status == "undone"
    assert ask(db, "Idha maranthudu")["reply_en"] == "Nothing recent to forget."


def test_forget_cancels_a_pending_move(db):
    proposal_id = ask(db, "Godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa")["proposal"]["id"]
    assert ask(db, "Idha maranthudu")["reply_ta"] == "Seri, vittudren."
    assert db.get(Proposal, proposal_id).status == "cancelled"


def test_edhu_pick_teaches_the_owners_word(db):
    assert ask(db, "lorry filter evlo irukku")["reply_ta"] == "Edhu?"
    oil = label_id(db, "Truck oil filter")
    ask(db, "lorry filter evlo irukku", oil)
    out = ask(db, "lorry filter evlo irukku")  # no question the second time
    assert out["item"]["label"] == "Truck oil filter"


def test_catalogue_words_are_never_learned(db):
    # "bolt" is part of the name of all three anchor bolts: learning it would silently pick a size later.
    ask(db, "bolt evlo irukku", label_id(db, "Anchor bolt 8 mm"))
    ask(db, "anchor bolt evlo irukku", label_id(db, "Anchor bolt 8 mm"))
    assert not db.scalar(select(ItemAlias).where(ItemAlias.alias.in_(["bolt", "anchor bolt"])))
    assert ask(db, "bolt evlo irukku")["reply_ta"] == "Edhu?"


def test_long_sentences_are_never_learned(db):
    # Two messages run together must not become a "word" for an item.
    junk = "Murugan truck air filter kettaaru, illaIdha maranthuduGodown-la irundhu anju box anchor bolt showcase-ku eduthutu vaa"
    ask(db, junk, label_id(db, "Anchor bolt 10 mm"))
    assert db.scalar(select(ItemAlias).where(ItemAlias.alias.contains("maranthudu"))) is None


def test_misheard_word_never_picks_a_size_later(db):
    # Chrome heard "anchor pole"; picking 10 mm once must not make "anchor pole" mean 10 mm forever.
    ask(db, "anchor pole evlo irukku", label_id(db, "Anchor bolt 10 mm"))
    assert not db.scalar(select(ItemAlias).where(ItemAlias.alias == "anchor pole"))
    assert ask(db, "anchor pole evlo irukku")["reply_ta"] == "Edhu?"


def test_plain_screw_asks_which_one(db):
    assert ask(db, "screw evlo irukku")["reply_ta"] == "Edhu?"


def _choices(db, text):
    return [c["label"] for c in ask(db, text)["candidates"]]


def test_edhu_never_drops_an_equal_match(db):
    # Owner testing: "cpvc" showed only the elbows; every equally good item must be offered.
    cpvc = _choices(db, "cpvc evlo irukku")
    assert {"CPVC tee 1 inch", "CPVC pipe 3/4 inch", "CPVC elbow 1 inch"} <= set(cpvc)
    assert {"Anchor bolt 8 mm", "Anchor bolt 10 mm", "Anchor bolt 12 mm"} <= set(_choices(db, "bolt evlo irukku"))
    assert len(_choices(db, "tee evlo irukku")) == 3
