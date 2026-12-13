"""Business rules and transactions. Routes and React never change stock directly."""
import logging
import os
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from rapidfuzz import fuzz
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import briefing, matcher, parser_llm, parser_rules, replies
from .briefing import balances, request_view
from .db import now
from .normalise import normalise, normalize_alias
from .models import (Bill, Customer, CustomerRequest, CustomerRequestHistory, Inventory, Item, ItemAlias,
                     Operation, Proposal, StockMovement, Supplier)

log = logging.getLogger("munshi")
LOCATIONS = ("showcase", "godown")
PROPOSAL_TTL = timedelta(minutes=10)
UNDO_WINDOW = timedelta(seconds=10)
FORGET_WINDOW = timedelta(minutes=10)
BIG_QTY = 50
FOLLOW_UP_TTL = timedelta(minutes=2)
ITEM_INTENTS = ("refused", "move", "shortage", "ask_stock")

# What Munshi understood when it last asked something back ("Edhu?", "Sariya kekkala", "only 20 in godown").
# shortcut: one shop and one server process, so it lives in memory; move it to a table for multi-shop.
_question: dict = {}


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


# ---------- helpers ----------

def _inv(db: Session, item_id: int, location: str) -> Inventory:
    row = db.get(Inventory, (item_id, location))
    if row is None:
        row = Inventory(item_id=item_id, location=location, qty=0)
        db.add(row)
    return row


def _by_name(db: Session, model, name: str | None):
    if not name:
        return None
    return db.scalar(select(model).where(func.lower(model.name) == name.lower()))


def _pending(db: Session) -> Proposal | None:
    return db.scalar(select(Proposal).where(Proposal.status == "awaiting_confirmation", Proposal.expires_at > now())
                     .order_by(Proposal.id.desc()))


def _cancel_pending_proposals(db: Session) -> None:
    pending = db.scalars(select(Proposal).where(Proposal.status == "awaiting_confirmation")).all()
    for proposal in pending:
        if proposal.action.get("type") == "bill":
            bill = db.get(Bill, proposal.action["bill_id"])
            if bill is not None and bill.status == "draft":
                db.delete(bill)
        proposal.status = "cancelled"


def parse(db: Session, text: str, pending: bool) -> dict:
    """Rule parser first: instant, free, predictable. Only a sentence the rules do not understand goes to
    the LLM, and only when a key is set. If the LLM fails, the rule answer stands."""
    customers = db.scalars(select(Customer.name)).all()
    suppliers = db.scalars(select(Supplier.name)).all()
    result = parser_rules.parse(text, pending, customers, suppliers)
    if result["intent"] == "unknown" and parser_llm.provider():
        return parser_llm.parse(text, pending, customers, suppliers) or result
    return result


# ---------- interpret ----------

def interpret(db: Session, text: str, item_id: int | None = None, alternatives: list[str] = ()) -> dict:
    """item_id is sent when the owner taps a candidate after "Edhu?". alternatives: Chrome's other guesses
    of the same speech; the one that fits this shop best is used."""
    heard = _best_guess(db, (text or "").strip(), [a.strip() for a in alternatives if a and a.strip()])
    out, understood = _interpret(db, heard, item_id)
    out["heard"] = heard
    _log_sentence(heard if heard == text else f"{heard}  (guesses: {[text, *alternatives]})", understood, out)
    return out


NO_ITEM_INTENTS = ("briefing", "send_order", "yes", "no", "forget")


def _best_guess(db: Session, first: str, alternatives: list[str]) -> str:
    """Score each guess by how well it fits this shop (read-only: rule parser + catalogue match).
    Chrome's own order breaks ties, so its first guess wins unless another one clearly fits better."""
    guesses = list(dict.fromkeys([first, *alternatives]))
    if len(guesses) == 1:
        return first
    answering = _pending(db) is not None or _open_question() is not None
    customers = db.scalars(select(Customer.name)).all()
    suppliers = db.scalars(select(Supplier.name)).all()

    def fit(text: str) -> int:
        p = parser_rules.parse(text, answering, customers, suppliers)
        score = 0 if p["intent"] == "unknown" else 2
        if p["item"]:
            score += {"auto": 2, "choose": 1, "none": 0}[matcher.match(db, p["item"], p["size"])[0]]
        elif p["intent"] in NO_ITEM_INTENTS:
            score += 2
        return score + bool(p["customer"] or p["supplier"])

    return max(guesses, key=fit)  # max keeps the first of equal scores


def _log_sentence(text: str, understood: dict | None, out: dict) -> None:
    """One line per sentence in `docker compose logs api`: what was heard, understood and replied.
    Used to find parser mistakes from real speech. Stays on this machine."""
    fields = " ".join(f"{k}={v}" for k, v in (understood or {}).items() if v is not None)
    picked = (out.get("proposal") or {}).get("item_label") or (out.get("item") or {}).get("label")
    choices = [c["label"] for c in out.get("candidates", [])]
    log.info("HEARD %r | %s | %s%s -> %s", text, fields or "intent=unknown",
             f"item={picked} " if picked else "", f"choices={choices} " if choices else "", out.get("reply_en"))


def _json_safe(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dict):
        return {key: _json_safe(child) for key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(child) for child in value]
    return value


def _interpret(db: Session, text: str, item_id: int | None) -> tuple[dict, dict | None]:
    pending = _pending(db)
    question = _open_question()
    # One word is fine for "sari" or for answering Munshi's question; otherwise under 2 words = did not hear.
    if len(text.split()) < (1 if pending or question else 2):
        return {"intent": "unknown", **replies.did_not_hear()}, None  # the question stays open for a retry
    p = parse(db, text, pending is not None or question is not None)
    _question.clear()
    if p["intent"] == "no" and question and not pending:
        if not any(p[k] for k in ("qty", "size", "from", "to")):  # "pa", "anna" are not answers
            return {"intent": "no", **replies.cancelled()}, p  # bare "venaam": drop Munshi's question
        p = {**p, "intent": "unknown"}  # "thappu, moonu box": the new value answers the question
    if p["intent"] == "unknown" and question:
        p = _answer(db, question, p)
    out = {"intent": p["intent"], **_handle(db, p, pending, item_id, text)}
    if question and "candidates" in out:
        # The answer did not settle "Edhu?" (often misheard, e.g. "838" for "A38"): ask again from the
        # original question, so the misheard number is not kept for the next answer.
        _question.update(parse=question, at=now())
    return out, p


def _ask(p: dict, reply: dict) -> dict:
    """Munshi is asking something back: remember what was understood so a short answer can finish it."""
    _question.update(parse=p, at=now())
    return reply


def _open_question() -> dict | None:
    if _question and now() - _question["at"] <= FOLLOW_UP_TTL:
        return _question["parse"]
    return None


def _answer(db: Session, question: dict, p: dict) -> dict:
    """A fragment ("8mm", "anju box", "Ravi") fills the open question: new values win, the rest is kept."""
    merged = {**question, **{k: v for k, v in p.items() if v is not None and k != "intent"}}
    if p["item"] and question["item"] and matcher.match(db, p["item"], merged["size"])[0] == "none":
        merged["item"] = question["item"]  # filler words ("andha 8mm", "8mm venum") are not a new item
    return merged


def _handle(db: Session, p: dict, pending: Proposal | None, item_id: int | None, heard: str = "") -> dict:
    intent = p["intent"]
    if intent == "ask_business":
        return {**replies.ask_business(), "intent": intent}
    if intent in ("ask_finance", "ask_balances_summary"):
        return {**replies.ask_business(), "intent": intent}
    if p.get("qty_invalid") and intent in ("move", "sale", "receive_stock", "refused"):
        return {**replies.invalid_quantity(), "intent": intent}
    if intent == "yes":
        return confirm(db, pending.id, str(uuid.uuid4())) if pending else replies.no_pending()
    # "thappu, moonu box", or just "moonu box" / "anju" after "Anju-va, aimbadhu-va?": change only the quantity.
    if pending and pending.action.get("type") == "move" and p["qty"] and (intent == "no" or (intent == "unknown" and not p["item"])):
        a = pending.action
        return _propose_move(db, db.get(Item, a["item_id"]), p["qty"], a["from"], a["to"],
                             checked=p["qty"] == a["qty"])  # same number said again = the big number is right
    if intent == "no" and pending:
        return cancel(db, pending.id)
    if intent == "briefing":
        return briefing.get_briefing(db)
    if intent == "send_order":
        return _send_order(db, p["supplier"]) or _ask(p, replies.did_not_hear())
    if intent == "forget":
        return cancel(db, pending.id) if pending else forget_last_request(db)
    if intent == "add_item":
        return _propose_add_item(db, p)
    if intent in ("add_customer", "add_supplier"):
        return _propose_contact(db, p, "customer" if intent == "add_customer" else "supplier")
    if intent == "sale":
        return _propose_sale(db, p, item_id, heard)
    if intent not in ITEM_INTENTS:
        return replies.did_not_hear()
    if not (p["item"] or item_id):
        return _ask(p, replies.did_not_hear())

    item, early = _resolve_item(db, p, item_id, heard)
    if intent == "refused":
        if early and "candidates" in early:
            return _ask(p, early)
        return _save_request(db, p, item)  # unknown items are saved too: that demand is the point
    if early:
        return _ask(p, early)
    if intent == "move":
        if not (p["qty"] and p["from"] and p["to"]) or p["from"] == p["to"]:
            return _ask(p, replies.did_not_hear())
        out = _propose_move(db, item, p["qty"], p["from"], p["to"])
        return out if "proposal" in out else _ask(p, out)
    if intent == "shortage":
        return shortage(db, item.id)
    b = balances(db, item.id)
    return {**replies.stock_answer(b["showcase"], b["godown"]), "item": briefing.item_view(db, item)}


def _propose_add_item(db: Session, p: dict) -> dict:
    name = (p.get("item") or "").strip()
    if not name:
        return _ask(p, replies.did_not_hear())
    size = p.get("size")
    existing = db.scalar(select(Item).where(func.lower(Item.name) == name.casefold(), Item.size == size))
    if existing:
        return {"reply_ta": f"{existing.label} catalogue-la irukku.",
                "reply_en": f"{existing.label} is already in the catalogue.", "item": briefing.item_view(db, existing)}
    action = {"type": "add_item", "name": name, "size": size, "unit": "pcs",
              "brand": None, "price_inr": None, "reorder_level": 0, "supplier_id": None,
              "aliases": [], "showcase": 0, "godown": 0}
    proposal = Proposal(action=action, expires_at=now() + PROPOSAL_TTL)
    _cancel_pending_proposals(db)
    db.add(proposal)
    db.commit()
    label = f"{name} {size}" if size else name
    return {"intent": "add_item", "confirmation_required": True,
            "reply_ta": f"{label}-a price set pannama add pannattuma? Sariya?",
            "reply_en": f"Add {label} with unknown price and zero stock? Please confirm.",
            "proposal": {"id": proposal.id, "type": "add_item", "item_label": label}}


def _propose_contact(db: Session, p: dict, kind: str) -> dict:
    name = (p.get("contact_name") or p.get("item") or "").strip()
    if not name:
        return _ask(p, replies.did_not_hear())
    model = Customer if kind == "customer" else Supplier
    existing = _by_name(db, model, name)
    if existing:
        return {"reply_ta": f"{existing.name} already contact list-la irukkaaru.",
                "reply_en": f"{existing.name} is already in the {kind} list."}
    action = {"type": "add_contact", "kind": kind, "name": name,
              "phone": p.get("phone") if kind == "customer" else None,
              "whatsapp": p.get("whatsapp") if kind == "supplier" else None}
    proposal = Proposal(action=action, expires_at=now() + PROPOSAL_TTL)
    _cancel_pending_proposals(db)
    db.add(proposal)
    db.commit()
    contact = f"{kind.title()} {name}"
    detail = action["phone"] if kind == "customer" else action["whatsapp"]
    response_detail = f", number {detail}" if detail else ", no number"
    return {"intent": f"add_{kind}", "confirmation_required": True,
            "reply_ta": f"{contact}{response_detail}. Add pannattuma? Sariya?",
            "reply_en": f"Add {contact}{response_detail}? Please confirm.",
            "proposal": {"id": proposal.id, "type": "add_contact", "kind": kind, "name": name}}


def _propose_sale(db: Session, p: dict, item_id: int | None, heard: str, matched: Item | None = None) -> dict:
    from . import management

    item = matched
    if item is None:
        if not (p.get("item") or item_id):
            return _ask(p, replies.did_not_hear())
        item, early = _resolve_item(db, p, item_id, heard)
        if early:
            return _ask(p, early)
    if item is None:
        return _ask(p, replies.did_not_hear())
    if not p.get("qty"):
        return _ask(p, replies.did_not_hear())
    if item.price_inr is None:
        return {"reply_ta": f"{item.label}-oda vilai theriyala. Mudhala price set pannunga.",
                "reply_en": f"Price is not set for {item.label}. Set a price before billing."}
    available = balances(db, item.id)["showcase"]
    if available < p["qty"]:
        return {"reply_ta": f"Showcase-la {available} thaan irukku. Godown-la irundhu maathunga.",
                "reply_en": f"Only {available} in the showcase; move stock from the godown first."}
    customer = _by_name(db, Customer, p.get("customer"))
    bill = management.create_bill(db, {
        "idempotency_key": str(uuid.uuid4()), "customer_id": customer.id if customer else None,
        "lines": [{"item_id": item.id, "qty": p["qty"]}],
    })
    proposal = Proposal(action={"type": "bill", "bill_id": bill["id"], "item_id": item.id,
                                "qty": p["qty"]}, expires_at=now() + PROPOSAL_TTL)
    _cancel_pending_proposals(db)
    db.add(proposal)
    db.commit()
    line = bill["lines"][0]
    return {"intent": "sale", "confirmation_required": True,
            "reply_ta": f"{p['qty']} {item.unit} {item.label}, ₹{line['amount_inr']}. Bill confirm pannattuma?",
            "reply_en": f"Bill {p['qty']} {item.unit} {item.label} for ₹{line['amount_inr']}? Please confirm.",
            "proposal": {"id": proposal.id, "type": "bill", "bill_id": bill["id"],
                         "item_id": item.id, "item_label": item.label, "qty": p["qty"],
                         "unit": item.unit, "amount_inr": line["amount_inr"]},
            "bill": bill}


def _resolve_item(db: Session, p: dict, item_id: int | None, heard: str = "") -> tuple[Item | None, dict | None]:
    if item_id:
        item = db.get(Item, item_id)
        if item is None:
            raise NotFound("item not found")
        _learn_alias(db, item, p["item"], p["size"])
        return item, None
    status, item, candidates = matcher.match(db, p["item"], p["size"])
    if status == "auto":
        return item, None
    if parser_llm.provider():
        # Optional, with a key: the LLM may pick one item from the closest few (never anything else).
        nearby = matcher.shortlist(db, p["item"], p["size"])
        picked = parser_llm.pick_item(heard or p["item"], nearby) if nearby else None
        if picked and _told_apart(heard or p["item"], picked, nearby):
            return picked, None
    if status == "choose":
        return None, {**replies.which_one(), "candidates": [{"item_id": c.id, "label": c.label} for c in candidates]}
    return None, replies.not_in_catalogue()


def _learn_alias(db: Session, item: Item, phrase: str | None, size: str | None) -> None:
    """After an "Edhu?" pick, remember the owner's own word so the next time needs no question."""
    phrase = (phrase or "").lower().strip()
    # Only a short phrase of the owner's own ("lorry filter"). Never a whole sentence, plain catalogue
    # words ("bolt") or sizes: those would silently pick one size the next time.
    if not phrase or size or len(phrase.split()) > 3 or set(phrase.split()) <= set(item.name.lower().split()):
        return
    if db.scalar(select(ItemAlias).where(ItemAlias.alias == phrase)) or \
            db.scalar(select(Item).where(func.lower(Item.name) == phrase)):
        return
    # A pick between sizes of one item ("anchor pole" -> 10 mm) is not a new word: learning it would pick that size silently.
    if db.scalar(select(func.count()).select_from(Item).where(func.lower(Item.name) == item.name.lower())) > 1:
        return
    db.add(ItemAlias(item_id=item.id, alias=phrase, normalized_alias=normalize_alias(phrase), source="voice_learned"))
    db.commit()


def _told_apart(heard: str, picked: Item, nearby: list[Item]) -> bool:
    """Accept the LLM's pick only if the sentence has a word that tells it apart from every other nearby item.
    "hand belt 838" has 38 (A38, not A42); "fan belt" has nothing, so Munshi asks "Edhu?" instead of guessing.
    The same keeps a size that was not said from being picked."""
    said = normalise(heard).lower().split()
    digits = "".join(c for c in normalise(heard) if c.isdigit())

    def was_said(word: str) -> bool:
        code_digits = "".join(c for c in word if c.isdigit())
        if code_digits and len(code_digits) >= 2 and code_digits in digits:
            return True  # "838" heard for "A38"
        return any(w == word or (len(word) >= 4 and fuzz.ratio(w, word) >= 80) for w in said)  # belt/bolt = 75

    # name, not label: a spoken size already narrows the shortlist; a quantity ("12 box") must not pass as 12 mm.
    mine = set(picked.name.lower().split())
    return all(any(was_said(w) for w in mine - set(other.name.lower().split()))
               for other in nearby if other.id != picked.id)


def _save_request(db: Session, p: dict, item: Item | None) -> dict:
    customer = _by_name(db, Customer, p["customer"])
    text = item.label if item else " ".join(filter(None, [p["item"], p["size"]]))
    req = CustomerRequest(item_id=item.id if item else None, item_text=text,
                          customer_id=customer.id if customer else None, count=p["qty"] or 1)
    db.add(req)
    db.flush()
    db.add(CustomerRequestHistory(request_id=req.id, from_status=None, to_status="waiting"))
    db.commit()
    return {**replies.refused_saved(customer.name if customer else None, text), "saved_request_id": req.id}


def _propose_move(db: Session, item: Item, qty: int, frm: str, to: str, checked: bool = False) -> dict:
    have = balances(db, item.id)[frm]
    if qty > have:
        return replies.not_enough(frm, have)
    _cancel_pending_proposals(db)
    action = {"type": "move", "item_id": item.id, "qty": qty, "from": frm, "to": to}
    prop = Proposal(action=action, expires_at=now() + PROPOSAL_TTL)
    db.add(prop)
    db.commit()
    readback = replies.big_number if qty > BIG_QTY and not checked else replies.move_readback
    return {**readback(qty, item.unit, item.label, to),
            "proposal": {"id": prop.id, **action, "item_label": item.label, "unit": item.unit}}


def _send_order(db: Session, supplier_name: str | None) -> dict | None:
    """None when it is unclear which supplier is meant."""
    supplier = _by_name(db, Supplier, supplier_name)
    if supplier is None:
        groups = briefing.reorder_by_supplier(db)
        if len(groups) != 1:  # "anuppu" alone is only clear when one supplier has an order
            return None
        supplier = db.get(Supplier, groups[0]["supplier_id"])
    draft = briefing.order_draft(db, supplier.id)
    if not draft["text"]:
        return replies.nothing_to_order(supplier.name)
    return {**replies.order_ready(supplier.name), "wa_link": draft["wa_link"], "order_text": draft["text"]}


# ---------- writes ----------

def confirm(db: Session, proposal_id: int, idempotency_key: str) -> dict:
    """Same key (or an already-committed proposal) returns the first result and changes nothing."""
    done = db.get(Operation, idempotency_key) or db.scalar(select(Operation).where(Operation.proposal_id == proposal_id))
    if done:
        return done.result
    prop = db.get(Proposal, proposal_id)
    if prop is None:
        raise NotFound("proposal not found")
    if prop.status != "awaiting_confirmation" or prop.expires_at <= now():
        raise Conflict("proposal is cancelled or expired")

    a = prop.action
    if a.get("type") in ("bill", "add_item", "add_contact"):
        from . import management

        if a["type"] == "bill":
            bill = management.complete_bill(db, a["bill_id"], commit=False)
            result = {"ok": True, "intent": "sale", "bill": bill,
                      "reply_ta": f"Bill mudinjiduchu. Total ₹{bill['total_inr']}.",
                      "reply_en": f"Bill completed. Total ₹{bill['total_inr']}."}
        elif a["type"] == "add_item":
            item = management.create_item(db, a, commit=False)
            result = {"ok": True, "intent": "add_item", "item": item,
                      "reply_ta": f"{item['label']} catalogue-la add pannitten.",
                      "reply_en": f"Added {item['label']} to the catalogue."}
        else:
            contact = management.create_contact(db, a["kind"], a, commit=False)
            if a["kind"] == "customer":
                contact = {key: contact.get(key) for key in ("id", "name", "phone")}
            else:
                contact = {"id": contact.get("id"), "name": contact.get("name"),
                           "whatsapp": contact.get("whatsapp") or ""}
            result = {"ok": True, "intent": f"add_{a['kind']}", "contact": contact,
                      "reply_ta": f"{contact['name']} contact list-la add pannitten.",
                      "reply_en": f"Added {contact['name']} to the {a['kind']} list."}
        result = _json_safe(result)
        prop.status = "committed"
        db.add(Operation(idempotency_key=idempotency_key, proposal_id=prop.id, result=result))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.get(Operation, idempotency_key)
            if existing:
                return existing.result
            raise
        return result

    src, dst = _inv(db, a["item_id"], a["from"]), _inv(db, a["item_id"], a["to"])
    if src.qty < a["qty"]:  # recheck at confirm time, stock may have changed
        return {"ok": False, **replies.not_enough(a["from"], src.qty)}
    src.qty -= a["qty"]
    dst.qty += a["qty"]
    db.add(StockMovement(item_id=a["item_id"], from_location=a["from"], to_location=a["to"], qty=a["qty"], reason="move"))
    prop.status = "committed"
    b = balances(db, a["item_id"])
    result = {"ok": True, **replies.move_done(b["showcase"], b["godown"]), "item_id": a["item_id"], "balances": b}
    db.add(Operation(idempotency_key=idempotency_key, proposal_id=prop.id, result=result))
    try:
        db.commit()  # stock change, movement, proposal status and operation in one transaction
    except IntegrityError:  # a double tap with the same key won the race
        db.rollback()
        return db.get(Operation, idempotency_key).result
    return result


def cancel(db: Session, proposal_id: int) -> dict:
    prop = db.get(Proposal, proposal_id)
    if prop is None:
        raise NotFound("proposal not found")
    if prop.status == "awaiting_confirmation":
        if prop.action.get("type") == "bill":
            bill = db.get(Bill, prop.action["bill_id"])
            if bill is not None and bill.status == "draft":
                db.delete(bill)
        prop.status = "cancelled"
        db.commit()
    return replies.cancelled()


def shortage(db: Session, item_id: int) -> dict:
    """Showcase goes to 0, godown is untouched."""
    showcase = _inv(db, item_id, "showcase")
    if showcase.qty:
        db.add(StockMovement(item_id=item_id, from_location="showcase", to_location=None, qty=showcase.qty, reason="shortage"))
        showcase.qty = 0
    db.commit()
    b = balances(db, item_id)
    return {**replies.shortage(b["godown"]), "item_id": item_id, "balances": b}


def receive(db: Session, item_id: int, qty: int, location: str) -> dict:
    """Stock arriving. If the total goes from 0 to above 0, waiting requests become arrived."""
    if qty <= 0 or location not in LOCATIONS:
        raise ValueError("qty must be > 0 and location showcase or godown")
    if db.get(Item, item_id) is None:
        raise NotFound("item not found")
    was_empty = balances(db, item_id)["total"] == 0
    _inv(db, item_id, location).qty += qty
    db.add(StockMovement(item_id=item_id, from_location=None, to_location=location, qty=qty, reason="receive"))
    callbacks = []
    if was_empty:
        for r in db.scalars(select(CustomerRequest).where(CustomerRequest.item_id == item_id,
                                                          CustomerRequest.status == "waiting")).all():
            r.status, r.arrived_at = "arrived", now()
            db.add(CustomerRequestHistory(request_id=r.id, from_status="waiting", to_status="arrived"))
            callbacks.append({**request_view(r), **replies.callback(r.customer.name if r.customer else None, r.item.label)})
    db.commit()
    return {"item_id": item_id, "balances": balances(db, item_id), "callbacks": callbacks}


def _request(db: Session, request_id: int) -> CustomerRequest:
    r = db.get(CustomerRequest, request_id)
    if r is None:
        raise NotFound("request not found")
    return r


def undo_request(db: Session, request_id: int) -> dict:
    r = _request(db, request_id)
    if r.status != "waiting" or now() - r.created_at > UNDO_WINDOW:
        raise Conflict("undo is only possible within 10 seconds")
    db.add(CustomerRequestHistory(request_id=r.id, from_status=r.status, to_status="undone"))
    r.status = "undone"
    db.commit()
    return request_view(r)


def forget_last_request(db: Session) -> dict:
    """"Idha maranthudu": undo the latest waiting request from the last few minutes.
    shortcut: requests only; saved stock moves are not reversed, add that if owners ask for it."""
    r = db.scalars(select(CustomerRequest)
                   .where(CustomerRequest.status == "waiting", CustomerRequest.created_at >= now() - FORGET_WINDOW)
                   .order_by(CustomerRequest.created_at.desc(), CustomerRequest.id.desc())).first()
    if r is None:
        return replies.nothing_to_forget()
    db.add(CustomerRequestHistory(request_id=r.id, from_status=r.status, to_status="undone"))
    r.status = "undone"
    db.commit()
    return {**replies.forgot(r.item_text), "undone_request_id": r.id}


def mark_called(db: Session, request_id: int) -> dict:
    r = _request(db, request_id)
    if r.status not in ("waiting", "arrived"):
        raise Conflict(f"request is {r.status}")
    db.add(CustomerRequestHistory(request_id=r.id, from_status=r.status, to_status="called"))
    r.status, r.called_at = "called", now()
    db.commit()
    return request_view(r)


def list_requests(db: Session, status: str | None = None) -> list[dict]:
    q = select(CustomerRequest).order_by(CustomerRequest.created_at.desc(), CustomerRequest.id.desc())
    q = q.where(CustomerRequest.status == status) if status else q.where(CustomerRequest.status != "undone")
    return [request_view(r) for r in db.scalars(q).all()]


def search_items(db: Session, q: str = "") -> list[dict]:
    items = db.scalars(select(Item).order_by(Item.name, Item.id)).all()
    q = q.strip().lower()
    if q:
        items = [i for i in items if q in i.label.lower() or any(q in a.alias for a in i.aliases)]
    return [briefing.item_view(db, i) for i in items]
