"""Answering Munshi's own question with a short fragment ("8mm", "anju box", "Ravi")."""
from app import actions


def ask(db, text):
    return actions.interpret(db, text)


def test_which_one_answered_with_size_only(db):
    assert ask(db, "Anchor bolt evlo irukku")["reply_ta"] == "Edhu?"
    out = ask(db, "8mm")  # one word is fine while Munshi waits for an answer
    assert out["intent"] == "ask_stock" and out["item"]["label"] == "Anchor bolt 8 mm"


def test_which_one_answered_in_tamil_script(db):
    ask(db, "Anchor bolt evlo irukku")
    out = ask(db, "ஆங்கர் பில்ட் 8mm")  # Chrome hears "bolt" as பில்ட்
    assert out["item"]["label"] == "Anchor bolt 8 mm"


def test_which_one_answer_with_filler_words(db):
    for answer in ("andha 8mm", "8mm venum"):
        ask(db, "Anchor bolt evlo irukku")
        assert ask(db, answer)["item"]["label"] == "Anchor bolt 8 mm", answer


def test_which_one_for_refused_request(db):
    out = ask(db, "Murugan anchor bolt kettaaru illa")
    assert out["reply_ta"] == "Edhu?"
    out = ask(db, "pathu mm")
    assert out["saved_request_id"] and "Anchor bolt 10 mm" in out["reply_en"] and "Murugan" in out["reply_en"]


def test_move_missing_qty_then_qty(db):
    assert "proposal" not in ask(db, "Godown-la irundhu anchor bolt 10 mm showcase-ku eduthutu vaa")
    out = ask(db, "anju box")
    assert out["proposal"]["qty"] == 5 and out["proposal"]["from"] == "godown"


def test_not_enough_then_smaller_qty(db):
    assert "proposal" not in ask(db, "Godown-la irundhu 25 box anchor bolt 10 mm showcase-ku eduthutu vaa")
    assert ask(db, "pathu box")["proposal"]["qty"] == 10


def test_pending_move_qty_changed_without_thappu(db):
    ask(db, "Godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa")
    assert ask(db, "moonu box")["proposal"]["qty"] == 3


def test_big_number_answered(db):
    ask(db, "Godown-la irundhu 55 GI clamp 1/2 inch showcase-ku kondu vaa")
    same = ask(db, "55")  # owner repeats it: accept, plain read-back, no second "Did you say"
    assert same["proposal"]["qty"] == 55 and not same["reply_en"].startswith("Did you say")
    ask(db, "Godown-la irundhu 55 GI clamp 1/2 inch showcase-ku kondu vaa")
    assert ask(db, "anju")["proposal"]["qty"] == 5


def test_send_order_supplier_named_after(db):
    assert "wa_link" not in ask(db, "Order anuppu")  # several suppliers have orders
    assert ask(db, "Ravi")["wa_link"].startswith("https://wa.me/919000000001")


def test_missing_item_then_item(db):
    assert ask(db, "evlo irukku")["reply_en"].startswith("I didn't hear")
    assert ask(db, "kuzhai elbow")["item"]["label"] == "CPVC elbow 3/4 inch"


def test_finished_command_ends_the_question(db):
    ask(db, "Anchor bolt evlo irukku")
    ask(db, "Mukkal inch CPVC elbow theernduchu")  # a full new sentence wins
    assert ask(db, "8mm")["reply_en"].startswith("I didn't hear")


def test_tapping_a_candidate_ends_the_question(db):
    out = ask(db, "Anchor bolt evlo irukku")
    actions.interpret(db, "Anchor bolt evlo irukku", item_id=out["candidates"][0]["item_id"])
    assert ask(db, "8mm")["reply_en"].startswith("I didn't hear")


def test_fragment_without_a_question_is_not_heard(db):
    assert ask(db, "8mm")["reply_en"].startswith("I didn't hear")
    assert ask(db, "ten mm")["reply_en"].startswith("I didn't hear")


def test_no_cancels_an_open_question(db):
    for no in ("venaam", "venaam pa", "vendaam anna"):  # polite filler words must not count as an answer
        assert "thaan irukku" in ask(db, "Godown-la irundhu aimbadhu box anchor bolt 10 mm showcase-ku eduthutu vaa")["reply_ta"]
        out = ask(db, no)
        assert out["reply_ta"] == "Seri, vittudren." and "proposal" not in out, no
        assert ask(db, "anju box")["reply_ta"].startswith("Sariya kekkala")  # the question is gone


def test_thappu_with_a_number_still_answers_the_question(db):
    ask(db, "Godown-la irundhu aimbadhu box anchor bolt 10 mm showcase-ku eduthutu vaa")
    assert ask(db, "thappu, moonu box")["proposal"]["qty"] == 3
