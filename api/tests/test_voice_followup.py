from app.voice_followup import apply_follow_up, clean_prior, missing_slots

PRIOR_STOCK = {"intent": "ask_stock", "item": None}


def new(**kw):
    base = {"intent": "unknown", "item": None, "qty": None, "unit": None, "from": None, "to": None}
    return {**base, **kw}


def test_item_answer_to_a_stock_question_is_merged():
    out = apply_follow_up(new(item="fuse"), PRIOR_STOCK, item_resolves=True)
    assert out["intent"] == "ask_stock" and out["item"] == "fuse"


def test_unrelated_question_does_not_inherit_the_old_intent():
    out = apply_follow_up(new(item="what is your name"), PRIOR_STOCK, item_resolves=False)
    assert out["intent"] == "unknown"


def test_a_different_understood_request_is_a_new_topic():
    out = apply_follow_up(new(intent="briefing"), PRIOR_STOCK, item_resolves=False)
    assert out["intent"] == "briefing"


def test_explicit_candidate_choice_always_merges():
    out = apply_follow_up(new(), {"intent": "move", "item": "fuse", "qty": 5, "from": "godown", "to": "showcase"},
                          item_resolves=False, explicit_item=False)
    assert out["intent"] == "unknown"  # nothing was missing, so there is nothing to merge
    out = apply_follow_up(new(), {"intent": "move", "item": None, "qty": 5, "from": "godown", "to": "showcase"},
                          item_resolves=False, explicit_item=True)
    assert out["intent"] == "move"


def test_quantity_answer_brings_its_own_unit():
    prior = {"intent": "move", "item": "fuse", "qty": 1, "unit": "box", "from": "godown", "to": "showcase"}
    # nothing missing in prior -> not a follow-up
    assert apply_follow_up(new(qty=10, unit="pcs"), prior, item_resolves=False)["intent"] == "unknown"
    prior_missing = {**prior, "qty": None, "unit": "box"}
    merged = apply_follow_up(new(qty=10), prior_missing, item_resolves=False)
    assert (merged["intent"], merged["qty"], merged["unit"]) == ("move", 10, None)


def test_prior_metadata_is_stripped_and_unusable_prior_is_ignored():
    wrapped = {"extracted": {"intent": "ask_stock", "item": None, "canonical_interpretation": {}, "voice_turn_id": "x"}}
    assert clean_prior(wrapped) == {"intent": "ask_stock", "item": None}
    assert clean_prior({"staged_operation_ids": ["a"], "reason": "r"}) is None
    assert clean_prior(None) is None
    assert missing_slots({"intent": "move", "item": "fuse", "qty": 2}) == ["from", "to"]
