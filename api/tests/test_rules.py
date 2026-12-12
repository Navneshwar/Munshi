from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import actions, briefing, matcher
from app.main import app
from app.models import Customer, CustomerRequest, Item, StockMovement


def item(db, name, size=None):
    return db.scalar(select(Item).where(Item.name == name, Item.size == size))


def propose(db, text):
    out = actions.interpret(db, text)
    assert "proposal" in out, out
    return out["proposal"]


# ---------- moves ----------

def test_move_is_proposed_then_committed(db):
    bolt = item(db, "Anchor bolt", "10 mm")  # showcase 4, godown 20
    p = propose(db, "Godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa")
    assert briefing.balances(db, bolt.id)["showcase"] == 4  # nothing saved before confirm
    out = actions.confirm(db, p["id"], "key-1")
    assert out["ok"] and out["balances"] == {"showcase": 9, "godown": 15, "total": 24}
    assert out["reply_ta"] == "Seri, maathitten. Showcase-la 9, godown-la 15."


def test_move_more_than_source_is_rejected(db):
    out = actions.interpret(db, "Godown-la irundhu 25 box anchor bolt 10 mm showcase-ku eduthutu vaa")
    assert "proposal" not in out and "20" in out["reply_en"]


def test_stock_rechecked_at_confirm_and_never_negative(db):
    bolt = item(db, "Anchor bolt", "10 mm")
    p = propose(db, "Godown-la irundhu 15 box anchor bolt 10 mm showcase-ku eduthutu vaa")
    actions._inv(db, bolt.id, "godown").qty = 5  # stock changed after the proposal
    db.commit()
    out = actions.confirm(db, p["id"], "key-2")
    assert out["ok"] is False
    assert briefing.balances(db, bolt.id) == {"showcase": 4, "godown": 5, "total": 9}
    assert not db.scalars(select(StockMovement).where(StockMovement.reason == "move")).all()


def test_confirm_is_idempotent(db):
    bolt = item(db, "Anchor bolt", "10 mm")
    p = propose(db, "Godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa")
    first = actions.confirm(db, p["id"], "same")
    assert actions.confirm(db, p["id"], "same") == first
    assert actions.confirm(db, p["id"], "another-key") == first  # proposal already committed
    assert briefing.balances(db, bolt.id)["showcase"] == 9


def test_voice_yes_confirms_and_thappu_changes_qty(db):
    propose(db, "Godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa")
    changed = actions.interpret(db, "Thappu, moonu box")
    assert changed["proposal"]["qty"] == 3
    out = actions.interpret(db, "sari")
    assert out["balances"]["showcase"] == 7


def test_big_quantity_asks_again(db):
    out = actions.interpret(db, "Godown-la irundhu 60 GI clamp 3/4 inch showcase-ku kondu vaa")
    assert "proposal" not in out  # only 50 in godown
    out = actions.interpret(db, "Godown-la irundhu 55 GI clamp 1/2 inch showcase-ku kondu vaa")
    assert out["reply_en"].startswith("Did you say 55?")


def test_cancel(db):
    p = propose(db, "Godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa")
    assert actions.interpret(db, "venaam")["reply_en"] == "OK, cancelled."
    with pytest.raises(actions.Conflict):
        actions.confirm(db, p["id"], "late")


# ---------- shortage, stock, matching ----------

def test_shortage_zeroes_showcase_only(db):
    out = actions.interpret(db, "Mukkal inch CPVC elbow theernduchu")
    assert out["balances"] == {"showcase": 0, "godown": 10, "total": 10}
    assert out["reply_ta"] == "Seri. Godown-la 10 irukku."


def test_ask_without_size_shows_chooser(db):
    out = actions.interpret(db, "Anchor bolt evlo irukku?")
    assert out["reply_ta"] == "Edhu?" and len(out["candidates"]) == 3
    chosen = actions.interpret(db, "Anchor bolt evlo irukku?", item_id=out["candidates"][0]["item_id"])
    assert "mottham" in chosen["reply_ta"]


def test_size_is_never_swapped(db):
    status, _, _ = matcher.match(db, "cpvc elbow", "2 inch")
    assert status == "none"
    status, found, _ = matcher.match(db, "cpvc elbow", "3/4 inch")
    assert status == "auto" and found.size == "3/4 inch"


def test_alias_match(db):
    status, found, _ = matcher.match(db, "kuzhai elbow")
    assert status == "auto" and found.label == "CPVC elbow 3/4 inch"


def test_short_input_is_not_heard(db):
    assert actions.interpret(db, "anchor")["reply_en"].startswith("I didn't hear")


# ---------- requests and callbacks ----------

def test_refused_saves_without_changing_stock(db):
    air = item(db, "Truck air filter")
    out = actions.interpret(db, "Murugan truck air filter kettaaru, illa.")
    assert out["reply_ta"] == "Murugan-ku Truck air filter illa-nu note pannitten."
    req = db.get(CustomerRequest, out["saved_request_id"])
    assert (req.item_id, req.customer.name, req.status) == (air.id, "Murugan", "waiting")
    assert briefing.balances(db, air.id)["total"] == 0


def test_refused_unknown_item_still_saved(db):
    out = actions.interpret(db, "Senthil welding rod kettaaru illa")
    req = db.get(CustomerRequest, out["saved_request_id"])
    assert req.item_id is None and req.item_text == "welding rod"


def test_callback_when_stock_arrives(db):
    air = item(db, "Truck air filter")
    rid = actions.interpret(db, "Murugan truck air filter kettaaru, illa.")["saved_request_id"]
    out = actions.receive(db, air.id, 4, "godown")
    assert [c["id"] for c in out["callbacks"]] == [rid]
    assert out["callbacks"][0]["reply_ta"] == "Murugan kettha Truck air filter vandhuduchu. Call pannunga."
    assert actions.receive(db, air.id, 2, "godown")["callbacks"] == []  # only on 0 -> above 0
    assert actions.mark_called(db, rid)["status"] == "called"


def test_undo_only_within_10_seconds(db):
    rid = actions.interpret(db, "Murugan truck air filter kettaaru, illa.")["saved_request_id"]
    assert actions.undo_request(db, rid)["status"] == "undone"
    rid2 = actions.interpret(db, "Arul oil filter kettaaru, illa.")["saved_request_id"]
    req = db.get(CustomerRequest, rid2)
    req.created_at -= timedelta(seconds=11)
    db.commit()
    with pytest.raises(actions.Conflict):
        actions.undo_request(db, rid2)


# ---------- briefing and orders ----------

def test_request_value_unknown_without_price(db):
    rid = actions.interpret(db, "Pandi hacksaw blade kettaaru illa")["saved_request_id"]
    view = next(r for r in actions.list_requests(db) if r["id"] == rid)
    assert view["value_inr"] is None


def test_reorder_qty_and_whatsapp_draft(db):
    b = briefing.get_briefing(db)
    selvam = next(g for g in b["reorder"] if g["supplier"] == "Selvam")
    lines = {l["label"]: l["qty"] for l in selvam["lines"]}
    assert lines["Anchor bolt 12 mm"] == 2 * 5 - 4
    assert lines["GI clamp 1 inch"] == 50
    draft = briefing.order_draft(db, selvam["supplier_id"])
    assert draft["text"].startswith("Vanakkam Selvam, order:\n1. ")
    assert draft["text"].endswith("\n- Munshi")
    assert draft["wa_link"].startswith("https://wa.me/919000000002?text=Vanakkam")


def test_send_order_by_voice(db):
    out = actions.interpret(db, "Ravi-ku anuppu")
    assert out["wa_link"].startswith("https://wa.me/919000000001")


# ---------- API smoke test (no keys) ----------

def test_api_without_keys(db):
    client = TestClient(app)
    assert client.get("/api/health").json() == {"ok": True, "keys": {
        "openai": False, "groq": False, "gemini": False, "elevenlabs": False,
        "sarvam": False, "krisp": False, "voice_stt_provider": "sarvam",
        "voice_stt_ready": False, "voice_tts_ready": False, "local_ai": False, "google_tts": False,
    }}
    sample = client.post("/api/sample-data").json()
    assert sample["status"] == "already_loaded" and sample["loaded"] is False  # idempotent
    assert sample["counts"]["items"] > 0 and sample["counts"]["suppliers"] == 3
    assert client.post("/api/stt", content=b"x").status_code == 501
    assert client.post("/api/interpret", json={"text": "Anchor bolt 10 mm evlo irukku"}).status_code == 200
    assert client.post("/api/requests/9999/undo").status_code == 404
    assert len(client.get("/api/items", params={"q": "elbow"}).json()) == 3


def test_customer_and_supplier_directories(db):
    customer = db.scalar(select(Customer).where(Customer.name == "Murugan"))
    air_filter = item(db, "Truck air filter")
    db.add(CustomerRequest(customer_id=customer.id, item_id=air_filter.id, item_text=air_filter.label, count=2))
    db.add(CustomerRequest(customer_id=customer.id, item_id=air_filter.id, item_text=air_filter.label, count=9,
                           status="undone"))  # undone = never happened, so not in the history
    db.commit()

    client = TestClient(app)
    customers = client.get("/api/customers").json()
    murugan = next(row for row in customers if row["name"] == "Murugan")
    assert murugan["phone"] == customer.phone
    assert [(row["item"], row["count"]) for row in murugan["requests"]] == [("Truck air filter", 2)]

    suppliers = client.get("/api/suppliers").json()
    kumar = next(row for row in suppliers if row["name"] == "Kumar")
    assert kumar["whatsapp"] and any(row["label"] == "Truck air filter" for row in kumar["items"])


def test_insights_count_only_real_records(db):
    murugan = db.scalar(select(Customer).where(Customer.name == "Murugan"))
    filt = item(db, "Truck air filter")
    db.add_all([CustomerRequest(customer_id=murugan.id, item_id=filt.id, item_text=filt.label, count=2, status="called"),
                CustomerRequest(item_id=filt.id, item_text=filt.label, count=1),
                CustomerRequest(item_id=filt.id, item_text=filt.label, count=5, status="undone"),
                CustomerRequest(item_id=None, item_text="tractor seat", count=1)])
    db.commit()
    actions.receive(db, filt.id, 3, "godown")

    data = TestClient(app).get("/api/insights").json()
    price = filt.price_inr
    assert data["turned_away_count"] == 3  # undone is left out
    assert data["turned_away_value_inr"] == 3 * price
    assert data["turned_away_unknown_count"] == 1  # unknown price is never guessed
    assert (data["called_back_count"], data["called_back_value_inr"]) == (1, 2 * price)
    assert data["most_asked"][0] == {"item": "Truck air filter", "count": 3}
    assert data["deliveries"] == 1


def test_briefing_english_uses_singular_for_one():
    from app import replies
    assert replies.briefing_summary(1, 1)["reply_en"] == "1 item to reorder. 1 customer waiting."
    assert replies.briefing_summary(2, 0)["reply_en"] == "2 items to reorder. 0 customers waiting."


def test_briefing_speaks_lost_value_and_who_to_call(db):
    air = item(db, "Truck air filter")
    murugan = db.scalar(select(Customer).where(Customer.name == "Murugan"))
    actions.interpret(db, "Senthil truck air filter kettaaru illa")
    actions.interpret(db, "Truck oil filter kettaanga illa")
    actions.interpret(db, "tractor seat kettaanga illa")  # not in catalogue: value unknown, never guessed
    db.add(CustomerRequest(customer_id=murugan.id, item_id=air.id, item_text=air.label, count=1, status="arrived"))
    db.commit()

    b = briefing.get_briefing(db)
    value = air.price_inr + item(db, "Truck oil filter").price_inr
    assert f"{value} rupees sales thirumbi varalaam." in b["reply_ta"]
    assert f"₹{value} of sales can be won back." in b["reply_en"]
    assert b["reply_ta"].endswith("Murugan-ku call pannunga.")
    assert b["reply_en"].endswith("Call Murugan.")


def test_briefing_stays_short_when_nothing_is_lost(db):
    b = briefing.get_briefing(db)
    assert "rupees" not in b["reply_ta"] and "call" not in b["reply_ta"]


def test_llm_is_asked_only_when_rules_do_not_understand(db, monkeypatch):
    calls = []

    def fake_llm(text, pending, customers, suppliers):
        calls.append(text)
        return {"intent": "ask_stock", "item": "anchor bolt", "size": "10 mm", "qty": None,
                "from": None, "to": None, "customer": None, "supplier": None}

    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(actions.parser_llm, "parse", fake_llm)
    assert actions.parse(db, "Anchor bolt 10 mm evlo irukku", False)["intent"] == "ask_stock"
    assert calls == []  # rules understood it: no LLM call, no cost, no delay
    assert actions.parse(db, "anchor bolt 10 mm kai la evlo varum paaru", False)["intent"] == "ask_stock"
    actions.parse(db, "pathu mm bolt nilamai sollu", False)
    assert calls == ["pathu mm bolt nilamai sollu"]


def test_llm_failure_keeps_the_rule_answer(db, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(actions.parser_llm, "parse", lambda *a: None)  # LLM down
    assert actions.parse(db, "pathu mm bolt nilamai sollu", False)["intent"] == "unknown"


def test_every_sentence_is_logged_with_what_was_understood(db, caplog):
    caplog.set_level("INFO", logger="munshi")
    actions.interpret(db, "Mukkal inch CPVC elbow theernduchu")
    actions.interpret(db, "hmm")
    lines = [r.getMessage() for r in caplog.records if r.name == "munshi"]
    assert len(lines) == 2
    assert "Mukkal inch CPVC elbow theernduchu" in lines[0] and "intent=shortage" in lines[0]
    assert "size=3/4 inch" in lines[0] and "Noted." in lines[0]
    assert "'hmm'" in lines[1] and "didn't hear" in lines[1]


def test_sale_phrases():
    from app import parser_rules
    assert parser_rules.parse("bill pannu rendu anchor bolt")["intent"] == "sale"
    p = parser_rules.parse("sell pannitten anju screw")
    assert (p["intent"], p["item"], p["qty"]) == ("sale", "screw", 5)
