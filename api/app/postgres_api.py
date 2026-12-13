"""PostgreSQL API for the shop-scoped UUID schema.

The original SQLite prototype remains available to its unit tests. Runtime
PostgreSQL requests use this module so queries target the approved DDL.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import unicodedata
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import Response
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import auth
from .evaluator_flows import evaluator_flows
from .auth_api import require_owner
from .db import DEFAULT_SHOP_ID, SessionLocal, get_db
from .modules.billing import service as billing_service
from .modules.inventory import service as inventory_service
from .modules.purchasing import service as purchasing_service
from .sample_history import add_history as add_sample_history

router = APIRouter()


@router.get("/evaluator/flows")
def evaluator_flow_catalogue() -> list[dict]:
    return evaluator_flows()


def _shop(db: Session) -> uuid.UUID:
    return db.info["shop_id"]


def _identity_text(value: Any) -> str:
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())


def _identity_decimal(value: Any) -> str | None:
    if value is None or value == "":
        return None
    number = Decimal(str(value))
    return format(number.normalize(), "f")


def _product_identity_key(name: Any, brand: Any, size_value: Any, size_unit: Any,
                          variant: Any, base_unit: Any) -> str:
    identity = [
        _identity_text(name),
        _identity_text(brand),
        _identity_decimal(size_value),
        _identity_text(size_unit),
        _identity_text(variant),
        _identity_text(base_unit),
    ]
    return hashlib.sha256(json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def _assert_product_identity_available(db: Session, *, name: str, brand: str,
                                       size_value: Any, size_unit: str | None,
                                       variant: str | None, base_unit: str,
                                       exclude_id: uuid.UUID | None = None) -> str:
    clean_name, clean_brand = name.strip(), (brand or "").strip()
    if not clean_name:
        raise HTTPException(422, "product name is required")
    if not clean_brand:
        raise HTTPException(422, "Brand / Company is required")
    key = _product_identity_key(clean_name, clean_brand, size_value, size_unit, variant, base_unit)
    sql = """SELECT id,name,brand,size_value,size_unit,variant,base_unit,identity_key
             FROM products WHERE shop_id=:shop AND (identity_key=:key OR identity_key IS NULL)"""
    params: dict[str, Any] = {"shop": _shop(db), "key": key}
    if exclude_id is not None:
        sql += " AND id<>:exclude_id"
        params["exclude_id"] = exclude_id
    for existing in _all(db, sql, **params):
        existing_key = existing["identity_key"] or _product_identity_key(
            existing["name"], existing["brand"], existing["size_value"],
            existing["size_unit"], existing["variant"], existing["base_unit"])
        if existing_key == key:
            detail = f"{clean_name} ({clean_brand}) already exists with the same size, variant and unit. Use the existing product instead."
            raise HTTPException(409, detail)
    return key


def _brand_has_operational_history(db: Session, product_id: uuid.UUID) -> bool:
    row = _one(db, """SELECT (
        EXISTS(SELECT 1 FROM stock_movements WHERE shop_id=:shop AND product_id=:id) OR
        EXISTS(SELECT 1 FROM stock_batches WHERE shop_id=:shop AND product_id=:id) OR
        EXISTS(SELECT 1 FROM inventory_balances WHERE shop_id=:shop AND product_id=:id AND quantity<>0) OR
        EXISTS(SELECT 1 FROM sales_bill_lines WHERE shop_id=:shop AND product_id=:id) OR
        EXISTS(SELECT 1 FROM purchase_bill_lines WHERE shop_id=:shop AND product_id=:id) OR
        EXISTS(SELECT 1 FROM customer_requests WHERE shop_id=:shop AND resolved_product_id=:id) OR
        EXISTS(SELECT 1 FROM supplier_products WHERE shop_id=:shop AND product_id=:id) OR
        EXISTS(SELECT 1 FROM product_price_history WHERE shop_id=:shop AND product_id=:id) OR
        EXISTS(SELECT 1 FROM price_observations WHERE shop_id=:shop AND product_id=:id) OR
        EXISTS(SELECT 1 FROM price_proposals WHERE shop_id=:shop AND product_id=:id)
    ) AS has_history""", shop=_shop(db), id=product_id)
    return bool(row and row["has_history"])


def _reorder_level(db: Session, product_id: uuid.UUID) -> Decimal:
    value = db.execute(text("SELECT minimum_quantity FROM inventory_reorder_thresholds WHERE shop_id=:shop AND product_id=:product"),
                       {"shop": _shop(db), "product": product_id}).scalar_one_or_none()
    return Decimal(value or 0)


def _set_reorder_level(db: Session, product_id: uuid.UUID, quantity: Decimal) -> None:
    db.execute(text("""INSERT INTO inventory_reorder_thresholds(shop_id,product_id,minimum_quantity)
        VALUES(:shop,:product,:quantity) ON CONFLICT(shop_id,product_id) DO UPDATE
        SET minimum_quantity=EXCLUDED.minimum_quantity,updated_at=now()"""),
        {"shop": _shop(db), "product": product_id, "quantity": quantity})


def _one(db: Session, sql: str, **params: Any) -> dict | None:
    row = db.execute(text(sql), params).mappings().first()
    return dict(row) if row else None


def _all(db: Session, sql: str, **params: Any) -> list[dict]:
    return [dict(row) for row in db.execute(text(sql), params).mappings().all()]


def _audit(db: Session, event: str, entity_type: str, entity_id: uuid.UUID,
           description: str, before: dict | None = None, after: dict | None = None) -> None:
    db.execute(text("""INSERT INTO audit_events(shop_id,actor_id,event_type,entity_type,entity_id,description,
        before_state,after_state) VALUES(:shop,:actor,:event,:type,:id,:description,CAST(:before AS jsonb),CAST(:after AS jsonb))"""),
        {"shop": _shop(db), "actor": db.info.get("user_id"), "event": event, "type": entity_type, "id": entity_id,
         "description": description, "before": json.dumps(before, default=str) if before is not None else None,
         "after": json.dumps(after, default=str) if after is not None else None})


def _locations(db: Session) -> dict[str, uuid.UUID]:
    rows = _all(db, """SELECT id, name FROM stock_locations WHERE shop_id=:shop
                       AND name IN ('Showcase','Godown')""", shop=_shop(db))
    found = {r["name"].lower(): r["id"] for r in rows}
    for name in ("Showcase", "Godown"):
        if name.lower() not in found:
            row = _one(db, """INSERT INTO stock_locations(shop_id,name,location_type)
                               VALUES(:shop,:name,:kind) RETURNING id""",
                       shop=_shop(db), name=name, kind="showcase" if name == "Showcase" else "storage")
            found[name.lower()] = row["id"]
    return found


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    brand: str = Field(min_length=1, max_length=200)
    variant: str | None = None
    product_code: str | None = None
    category_id: uuid.UUID | None = None
    size_value: Decimal | None = Field(default=None, gt=0)
    size_unit: str | None = None
    base_unit: str = "pcs"
    reorder_level: Decimal = Field(default=Decimal("0"), ge=0)
    description: str | None = None
    current_selling_price: Decimal | None = Field(default=None, ge=0)
    tax_rate: Decimal | None = Field(default=None, ge=0, le=100)
    aliases: list[str] = Field(default_factory=list, max_length=30)


class ProductPatch(BaseModel):
    name: str | None = None
    brand: str | None = Field(default=None, max_length=200)
    variant: str | None = None
    product_code: str | None = None
    category_id: uuid.UUID | None = None
    size_value: Decimal | None = None
    size_unit: str | None = None
    base_unit: str | None = None
    reorder_level: Decimal | None = Field(default=None, ge=0)
    description: str | None = None
    current_selling_price: Decimal | None = Field(default=None, ge=0)
    tax_rate: Decimal | None = Field(default=None, ge=0, le=100)
    aliases: list[str] | None = Field(default=None, max_length=30)
    status: str | None = None


class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str | None = None
    phone_consent: bool | None = None  # customers only: they agreed to be contacted on this number
    whatsapp: str | None = None
    email: str | None = None
    address: str | None = None
    customer_type: str | None = None
    contact_person: str | None = None
    payment_terms: str | None = None
    credit_period_days: int | None = Field(default=None, ge=0)
    credit_limit: Decimal | None = Field(default=None, ge=0)
    notes: str | None = None


class ContactPatch(BaseModel):
    name: str | None = None
    phone: str | None = None
    phone_consent: bool | None = None  # customers only: they agreed to be contacted on this number
    whatsapp: str | None = None
    email: str | None = None
    address: str | None = None
    customer_type: str | None = None
    contact_person: str | None = None
    payment_terms: str | None = None
    credit_period_days: int | None = None
    credit_limit: Decimal | None = None
    notes: str | None = None


class RequestIn(BaseModel):
    customer_id: uuid.UUID | None = None
    requested_product_text: str | None = Field(default=None, min_length=1, max_length=500, validation_alias=AliasChoices("requested_product_text", "item_text"))
    resolved_product_id: uuid.UUID | None = Field(default=None, validation_alias=AliasChoices("resolved_product_id", "item_id"))
    quantity: Decimal | None = Field(default=None, gt=0, validation_alias=AliasChoices("quantity", "count"))
    unit: str | None = None
    notes: str | None = None


class BillLineIn(BaseModel):
    product_id: uuid.UUID = Field(validation_alias=AliasChoices("product_id", "item_id"))
    quantity: Decimal = Field(gt=0, validation_alias=AliasChoices("quantity", "qty"))


class BillIn(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=200)
    customer_id: uuid.UUID | None = None
    bill_type: Literal["cash", "credit"] | None = None
    lines: list[BillLineIn] = Field(min_length=1, max_length=100)


class PurchaseLineIn(BaseModel):
    product_id: uuid.UUID
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit_cost: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    unit: str = Field(min_length=1, max_length=40)
    description: str | None = None
    discount: Decimal = Field(default=Decimal("0"), ge=0)
    tax: Decimal = Field(default=Decimal("0"), ge=0)
    tax_percent: Decimal | None = Field(default=None, ge=0, le=100)


class PurchaseIn(BaseModel):
    supplier_id: uuid.UUID
    bill_number: str | None = None
    bill_date: date
    due_date: date | None = None
    payment_terms_snapshot: str | None = None
    lines: list[PurchaseLineIn] = Field(min_length=1, max_length=100)


class TransferBody(BaseModel):
    product_id: uuid.UUID = Field(validation_alias=AliasChoices("product_id", "item_id"))
    quantity: Decimal = Field(gt=0, validation_alias=AliasChoices("quantity", "qty"))
    source: str = Field(validation_alias=AliasChoices("source", "from"))
    destination: str = Field(validation_alias=AliasChoices("destination", "to"))


class RequestStatusBody(BaseModel):
    status: str


class SettingsBody(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    shop_name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=20, pattern=r"^\+?[0-9 -]{6,19}$")
    address: str | None = Field(default=None, max_length=300)
    gstin: str | None = Field(default=None, pattern=r"^[0-9]{2}[A-Z0-9]{13}$")
    owner_whatsapp: str | None = Field(default=None, max_length=20, pattern=r"^\+?[0-9 -]{6,19}$")
    default_reorder_level: Decimal | None = Field(default=None, ge=0, le=100000, max_digits=14, decimal_places=3)
    confirm_quantity_above: int | None = Field(default=None, ge=1, le=100000)
    language: str | None = None
    units: dict[str, str] | None = None

    @field_validator("phone", "address", "gstin", "owner_whatsapp", mode="before")
    @classmethod
    def blank_is_none(cls, value, info):
        if isinstance(value, str):
            value = value.strip() or None
        return value.upper() if info.field_name == "gstin" and value else value


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    parent_id: uuid.UUID | None = None


class PriceIn(BaseModel):
    price: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class SupplierProductIn(BaseModel):
    product_id: uuid.UUID
    supplier_product_name: str | None = None
    supplier_product_code: str | None = None
    quoted_price: Decimal | None = Field(default=None, ge=0)
    currency_code: str = "INR"
    moq: Decimal | None = Field(default=None, gt=0)
    lead_time_days: int | None = Field(default=None, ge=0)


class InterpretBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)  # a long recording is sent in pieces and joined
    item_id: uuid.UUID | None = None
    alternatives: list[str] = Field(default_factory=list, max_length=5)


class ConfirmBody(BaseModel):
    proposal_id: uuid.UUID
    idempotency_key: str = Field(min_length=1, max_length=200)


class AskBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    session_id: uuid.UUID | None = None


@router.post("/ask")
def ask_munshi(body: AskBody, db: Session = Depends(get_db)):
    from .voice_conversation import answer

    message = body.text.strip()
    if not message:
        raise HTTPException(422, "Please enter a question.")
    actor = str(db.info.get("user_id") or "demo")
    session_id = body.session_id
    history = []
    if session_id:
        owned = _one(db, """SELECT id FROM conversation_turns WHERE shop_id=:shop AND session_id=:session
            AND extracted_slots->>'ask_actor'=:actor LIMIT 1""", shop=_shop(db), session=session_id, actor=actor)
        if not owned:
            raise HTTPException(404, "Conversation not found.")
        turns = _all(db, """SELECT direction,transcript FROM conversation_turns
            WHERE shop_id=:shop AND session_id=:session AND extracted_slots->>'ask_actor'=:actor
            ORDER BY created_at DESC,id DESC LIMIT 12""", shop=_shop(db), session=session_id, actor=actor)
        history = [{"role": "user" if t["direction"] == "inbound" else "assistant", "content": t["transcript"]}
                   for t in reversed(turns)]
    else:
        session_id = _one(db, """INSERT INTO conversation_sessions(shop_id,channel,ended_at)
            VALUES(:shop,'talk',now()) RETURNING id""", shop=_shop(db))["id"]
    _turn(db, session_id, "inbound", message, slots={"ask_actor": actor})
    db.commit()
    from .voice_approval import classify_response
    decision = classify_response(message)
    if decision is not None:
        pending = _pending_proposal(db)
        if pending:
            bound = pending["payload_json"].get("session_id") or pending["payload_json"].get("_voice_session")
            if bound and bound != str(session_id):
                result = {"reply_ta": "", "reply_en": "This proposal belongs to another conversation. Please use its original Confirm or Cancel control."}
            else:
                result = _confirm_proposal(db, pending["id"], str(uuid.uuid4())) if decision == "approve" else _cancel_proposal(db, pending["id"])
        else:
            from .replies import no_pending
            result = no_pending()
    else:
        db.info["_ask_session"] = str(session_id)
        import re
        db.info["voice_language"] = "ta" if re.search(r"[\u0b80-\u0bff]", message) else "tanglish" if re.search(r"\b(maathu|pannu|venum|evlo|enna|kitta|irukku)\b", message, re.I) else "en"
        result = answer(db, message, history)
    _turn(db, session_id, "outbound", result["reply_en"], "ask", "answered", {"ask_actor": actor, "sources": result.get("sources", [])})
    db.commit()
    return {"heard": message, "session_id": session_id, **result}


class CancelBody(BaseModel):
    proposal_id: uuid.UUID


@router.get("/health")
def health(request: Request):
    # Public for Render and uptime monitors; the shop id and key status only go to signed-in members.
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        db.info["shop_id"] = DEFAULT_SHOP_ID
        if auth.enabled():
            try:
                auth.authenticate(db, request)
            except HTTPException:
                return {"ok": True}
        return _health_details(db)
    finally:
        db.close()


def _health_details(db: Session) -> dict:
    from . import parser_llm

    stt_provider = os.environ.get("VOICE_STT_PROVIDER", "sarvam").strip().lower()
    stt_keys = {"groq": "GROQ_API_KEY", "sarvam": "SARVAM_API_KEY",
                "openai": "OPENAI_API_KEY", "elevenlabs": "ELEVENLABS_API_KEY"}
    return {"ok": True, "database": "postgresql", "shop_id": str(_shop(db)),
            "keys": {"openai": bool(os.environ.get("OPENAI_API_KEY")),
                     "groq": bool(os.environ.get("GROQ_API_KEY")),
                     "gemini": bool(os.environ.get("GEMINI_API_KEY")),
                     "elevenlabs": bool(os.environ.get("ELEVENLABS_API_KEY")),
                     "sarvam": bool(os.environ.get("SARVAM_API_KEY")),
                     "krisp": bool(os.environ.get("KRISP_API_KEY")),
                     "voice_stt_provider": stt_provider,
                     "voice_stt_ready": bool(os.environ.get(stt_keys.get(stt_provider, ""))),
                     "voice_tts_ready": bool(os.environ.get("SARVAM_API_KEY")),
                     "local_ai": parser_llm.local_model_ready(), "google_tts": False}}


def _session_id(db: Session) -> uuid.UUID:
    row = _one(db, "SELECT id FROM conversation_sessions WHERE shop_id=:shop AND actor_id IS NOT DISTINCT FROM CAST(:actor AS uuid) AND ended_at IS NULL ORDER BY started_at DESC LIMIT 1",
               shop=_shop(db), actor=db.info.get("user_id"))
    if row:
        return row["id"]
    row = _one(db, "INSERT INTO conversation_sessions(shop_id,actor_id,channel) VALUES(:shop,:actor,'talk') RETURNING id", shop=_shop(db), actor=db.info.get("user_id"))
    return row["id"]


def _turn(db: Session, session_id: uuid.UUID, direction: str, transcript: str, intent: str | None = None,
          status: str | None = None, slots: dict | None = None) -> None:
    db.execute(text("""INSERT INTO conversation_turns(shop_id,session_id,direction,transcript,intent_name,status,extracted_slots)
        VALUES(:shop,:session,:direction,:transcript,:intent,:status,CAST(:slots AS jsonb))"""),
        {"shop": _shop(db), "session": session_id, "direction": direction, "transcript": transcript,
        "intent": intent, "status": status, "slots": json.dumps(slots or {}, default=str)})


def _find_product(db: Session, phrase: str | None, requested_size: str | None = None, requested_brand: str | None = None):
    if not phrase:
        return None, []
    from rapidfuzz import fuzz
    from .normalise import sound

    normalized = " ".join(phrase.casefold().split())
    size_value = size_unit = None
    if requested_size:
        size_value, size_unit = _parse_legacy_size(requested_size)
    products = _all(db, """SELECT p.*, COALESCE((SELECT jsonb_agg(a.alias)
          FROM product_aliases a WHERE a.shop_id=p.shop_id AND a.product_id=p.id),'[]'::jsonb) AS aliases
        FROM products p WHERE p.shop_id=:shop AND p.status='active'
          AND (:has_size=false OR (p.size_value=:size_value AND lower(p.size_unit)=lower(:size_unit)))
        ORDER BY p.name,p.id""", shop=_shop(db), has_size=bool(requested_size),
        size_value=size_value, size_unit=size_unit)
    if requested_brand:
        wanted_brand = requested_brand.strip().casefold()
        products = [p for p in products if str(p.get("brand") or "").strip().casefold() == wanted_brand]
    exact = [p for p in products if normalized == " ".join(p["name"].casefold().split()) or
             normalized in {" ".join(a.casefold().split()) for a in p["aliases"]}]
    if len(exact) == 1:
        return exact[0], []
    if len(exact) > 1:
        return None, exact
    # Do not let fuzzy matching select one of several same-name products from
    # different brands. The caller must ask the owner to specify the brand.
    if not requested_brand:
        name_matches = [p for p in products if normalized == " ".join(str(p["name"]).casefold().split())]
        if len({str(p.get("brand") or "").casefold() for p in name_matches}) > 1:
            return None, name_matches
    short_query = len(normalized.split()) == 1 and len(normalized) <= 4
    def score(candidate: str) -> float:
        return max(fuzz.token_set_ratio(normalized, candidate.casefold()),
                   fuzz.token_set_ratio(sound(normalized), sound(candidate.casefold())))
    scored = []
    for product in products:
        options = [product["name"]]
        if not short_query:
            options.extend(product["aliases"])
        value = max((score(option) for option in options), default=0)
        if value >= 60:
            scored.append((value, product))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["name"].casefold()))
    if not scored:
        return None, []
    best = scored[0][0]
    second = scored[1][0] if len(scored) > 1 else 0
    if best >= 85 and best-second >= 10:
        return scored[0][1], []
    cutoff = scored[min(2, len(scored)-1)][0]
    return None, [product for value, product in scored if value >= cutoff][:8]


def _learn_voice_alias(db: Session, product: dict, phrase: str | None, size: str | None) -> None:
    """Remember a short owner-selected phrase, without learning a size or generic product word."""
    from .normalise import normalize_alias

    phrase = (phrase or "").strip()
    words = set(phrase.casefold().split())
    if not phrase or size or len(words) > 3 or words <= set(product["name"].casefold().split()):
        return
    normalized = normalize_alias(phrase)
    if not normalized or _one(db, "SELECT 1 FROM product_aliases WHERE shop_id=:shop AND normalized_alias=:alias",
                              shop=_shop(db), alias=normalized):
        return
    same_name = _one(db, "SELECT count(*) AS count FROM products WHERE shop_id=:shop AND lower(name)=lower(:name)",
                     shop=_shop(db), name=product["name"])
    if same_name and same_name["count"] > 1:
        return
    row = _one(db, """INSERT INTO product_aliases(shop_id,product_id,alias,normalized_alias,language,source)
        VALUES(:shop,:product,:alias,:normalized,'tanglish','voice_learned') RETURNING id""",
        shop=_shop(db), product=product["id"], alias=phrase, normalized=normalized)
    if row:
        _audit(db, "catalogue.voice_alias_learned", "product", product["id"],
               "Learned an owner-selected product phrase", after={"alias": phrase})


def _save_proposal(db: Session, proposal_type: str, entity_type: str, entity_id: uuid.UUID,
                   payload: dict) -> dict:
    encoded = json.dumps(payload, sort_keys=True, default=str)
    row = _one(db, """INSERT INTO approval_proposals(shop_id,proposal_type,entity_type,entity_id,payload_json,
        payload_hash,status,expires_at) VALUES(:shop,:type,:entity,:id,CAST(:payload AS jsonb),:hash,'pending',now()+interval '10 minutes') RETURNING *""",
        shop=_shop(db), type=proposal_type, entity=entity_type, id=entity_id, payload=encoded,
        hash=hashlib.sha256(encoded.encode()).hexdigest())
    _audit(db, "approval.proposed", "approval_proposal", row["id"], f"Proposed {proposal_type}", after=payload)
    return row


def _pending_proposal(db: Session):
    return _one(db, """SELECT * FROM approval_proposals WHERE shop_id=:shop AND status='pending'
        AND COALESCE(payload_json->>'actor',payload_json->>'_voice_actor','demo')=:actor
        AND (expires_at IS NULL OR expires_at>now()) ORDER BY created_at DESC LIMIT 1""", shop=_shop(db), actor=str(db.info.get("user_id") or "demo"))


def _voice_context_for_session(db: Session, session_id: uuid.UUID):
    """Rebuild the lightweight context manager from persisted turns."""
    from .voice_context import VoiceContextManager
    from .voice_schema import VoiceInterpretation

    manager = VoiceContextManager()
    # Fetch the newest bounded window, then replay it chronologically so the
    # context manager retains the most recent operations and references.
    turns = _all(db, """SELECT extracted_slots FROM conversation_turns
        WHERE shop_id=:shop AND session_id=:session AND direction='outbound'
        ORDER BY created_at DESC LIMIT 100""", shop=_shop(db), session=session_id)
    for turn in reversed(turns):
        slots = turn.get("extracted_slots") or {}
        if not isinstance(slots, dict):
            continue
        # Current records wrap application slots under `extracted`; older
        # records may have stored canonical_interpretation at the top level.
        extracted = slots.get("extracted")
        canonical = None
        if isinstance(extracted, dict):
            canonical = extracted.get("canonical_interpretation")
        if not isinstance(canonical, dict):
            canonical = slots.get("canonical_interpretation")
        if not isinstance(canonical, dict):
            continue
        try:
            interpretation = VoiceInterpretation.model_validate(canonical)
            if interpretation.context.session_id != str(session_id):
                continue
            manager.ingest(interpretation)
        except (ValueError, TypeError):
            # An older or invalid snapshot must not break a new voice turn.
            continue
    return manager


FOLLOW_UP_TTL_SECONDS = 120  # Munshi's last question can be answered for two minutes (same as actions.py)


def _recent_clarification(db: Session, session_id: uuid.UUID) -> dict | None:
    """Slots saved with Munshi's latest question, but only if that question is still open:
    it was the most recent thing Munshi said in this session and was asked recently."""
    from . import voice_followup

    row = _one(db, """SELECT status, extracted_slots FROM conversation_turns
        WHERE shop_id=:shop AND session_id=:session AND direction='outbound'
          AND created_at > now() - (:ttl * interval '1 second')
        ORDER BY created_at DESC LIMIT 1""", shop=_shop(db), session=session_id, ttl=FOLLOW_UP_TTL_SECONDS)
    if not row or row.get("status") != "clarification":
        return None
    return voice_followup.clean_prior(row.get("extracted_slots"))


def _item_resolves(db: Session, parsed: dict) -> bool:
    """True when the spoken item phrase is recognised by the catalogue (one product or candidates)."""
    if not parsed.get("item"):
        return False
    product, candidates = _find_product(db, parsed["item"], parsed.get("size"), parsed.get("brand"))
    return product is not None or bool(candidates)


def _unit_conversions(db: Session, product: dict) -> dict:
    """Configured packaging for a product: {"box": 10} means 1 box = 10 base units.

    The code I was given has no packaging/conversion table (products only carry base_unit), so
    nothing is configured and every non-base unit is clarified, never guessed. When a packaging
    source exists, read it here; voice_units.resolve_quantity already applies it.
    """
    return {}


def _plain_number(value: Decimal | int | float):
    value = Decimal(str(value))
    return int(value) if value == value.to_integral_value() else float(value)


def _describe_operation(operation) -> str:
    """One short English line for an operation, used only when we refuse to run several at once."""
    if operation.action.value == "unknown":
        return "something I could not understand"
    parts = [operation.action.value.replace("_", " ")]
    quantity = operation.quantity
    if quantity.value:
        parts.append(f"{quantity.value:g}" + (f" {quantity.unit}" if quantity.unit else ""))
    if operation.target.product_name:
        parts.append(operation.target.product_name)
    if operation.source_location or operation.destination_location:
        parts.append(f"from {operation.source_location or '?'} to {operation.destination_location or '?'}")
    return " ".join(parts)


def _save_voice_proposal(db: Session, *args, **kwargs) -> dict:
    """Save a voice proposal. A NEW proposal supersedes older pending ones: the owner has moved on,
    and a forgotten proposal must not be approvable by a later, unrelated "sari"."""
    auth.require_owner_role(db)
    actor = str(db.info.get("user_id") or "demo")
    for stale in _all(db, "SELECT id FROM approval_proposals WHERE shop_id=:shop AND status='pending' AND COALESCE(payload_json->>'actor',payload_json->>'_voice_actor','demo')=:actor", shop=_shop(db), actor=actor):
        _cancel_proposal(db, stale["id"], commit=False)
    args = list(args)
    args[3] = {**args[3], "_voice_actor": actor, "_voice_session": str(db.info.get("_voice_session") or "")}
    return _save_proposal(db, *args, **kwargs)


def _voice_reply(db: Session, body: InterpretBody, session_id: uuid.UUID) -> dict:
    from . import parser_llm, parser_rules, replies, voice_followup, voice_legacy_adapter, voice_orchestrator, voice_units
    from .voice_schema import OperationAction
    db.info["_voice_session"] = session_id

    # Session.info is used only to return non-persisted orchestration metadata
    # to the /interpret handler. Clear it first to prevent stale reuse.
    db.info.pop("_voice_orchestration", None)

    names = [x["name"] for x in _all(db, "SELECT name FROM customers WHERE shop_id=:shop AND status='active'", shop=_shop(db))]
    suppliers = [x["name"] for x in _all(db, "SELECT name FROM suppliers WHERE shop_id=:shop AND status='active'", shop=_shop(db))]
    brands = [x["brand"] for x in _all(db, "SELECT DISTINCT brand FROM products WHERE shop_id=:shop AND status='active' AND brand IS NOT NULL AND btrim(brand)<>'' ORDER BY brand", shop=_shop(db))]
    pending = _pending_proposal(db)
    text_input = body.text.strip()
    # A report-style question goes to Ask Munshi (the app sends it there). Decided before the
    # orchestrator so it costs no LLM call here and can never become a sale or other change.
    if parser_rules.parse(text_input, pending is not None, names, suppliers, brands)["intent"] == "ask_business":
        return {**replies.ask_business(), "intent": "ask_business"}

    # Hydrate context BEFORE planning. Persisted canonical interpretations do
    # not contain trusted execution/approval outcomes, so every restored
    # historical operation remains unknown unless a trusted state source is
    # added explicitly in a future schema-backed change.
    context = _voice_context_for_session(db, session_id)
    prior_statuses = {
        record.operation.id: (
            record.execution_state
            if record.execution_state in context.TERMINAL_EXECUTION_STATES
            else "unknown"
        )
        for record in context.get_operations(str(session_id))
    }

    orchestration = voice_orchestrator.orchestrate(
        text_input,
        pending=pending is not None,
        customers=names,
        suppliers=suppliers,
        brands=brands,
        session_id=str(session_id),
        prior_statuses=prior_statuses,
    )
    db.info["_voice_orchestration"] = orchestration
    if orchestration.interpretation is not None:
        context.ingest(orchestration.interpretation)

    # 1. Approval is decided first, before any interpretation or context merge.
    #    Only the deterministic detector in the orchestrator may authorise it, and only
    #    against a proposal that is actually pending. _confirm_proposal re-checks the
    #    proposal (shop, status, expiry, payload hash) under a row lock.
    if pending and orchestration.approval_response == "approve":
        return _confirm_proposal(db, pending["id"], str(uuid.uuid4()), commit=False)
    if pending and orchestration.approval_response == "reject":
        return _cancel_proposal(db, pending["id"], commit=False)
    if orchestration.status == "no_pending_proposal":
        return replies.no_pending()

    # 2. Several requests in one utterance. The legacy executor runs one operation, so run
    #    none, and say truthfully what was heard. Never execute only the first.
    interpretation = orchestration.interpretation
    operations = list(interpretation.operations) if interpretation is not None else []
    if len(operations) > 1:
        bill = _voice_multi_line_bill(db, operations)
        if bill is not None:
            return bill
        legacy = orchestration.legacy
        return {
            "intent": "unknown",
            **replies.several_requests([_describe_operation(op) for op in operations]),
            "staged": True,
            "_clarification_slots": {"staged_operation_ids": [op.id for op in operations],
                                     "reason": getattr(legacy, "reason", None)},
        }

    # 3. Interpret THIS utterance on its own first; old context is applied afterwards.
    parsed = parser_rules.parse(text_input, pending is not None, names, suppliers, brands)
    if parsed["intent"] == "unknown" and len(operations) == 1:
        slots = voice_legacy_adapter.slots_for_operation(operations[0])
        if slots is not None and slots["intent"] != "unknown":
            parsed = dict(slots)  # the canonical (LLM + rules) reading of this one operation
        elif slots is None and operations[0].action != OperationAction.UNKNOWN:
            # Understood, but conditional/dependent/unsupported: say so instead of guessing.
            return {**replies.not_supported_yet(), "intent": "unknown"}
    if parsed["intent"] == "unknown" and parser_llm.provider():
        parsed = parser_llm.parse(text_input, pending is not None, names, suppliers, brands) or parsed
    if isinstance(parsed.get("qty"), float) and parsed["qty"].is_integer():
        parsed["qty"] = int(parsed["qty"])

    if parsed.get("qty_invalid") and parsed.get("intent") in ("move", "sale", "receive_stock", "refused"):
        return {**replies.invalid_quantity(), "intent": parsed["intent"], "_clarification_slots": parsed}

    # 4. Context: merge Munshi's open question only if this utterance really answers it.
    prior = _recent_clarification(db, session_id)
    if prior is not None:
        parsed = voice_followup.apply_follow_up(
            parsed, prior,
            item_resolves=bool(body.item_id) or _item_resolves(db, parsed),
            explicit_item=bool(body.item_id),
        )
    if body.item_id:
        parsed["item_id"] = str(body.item_id)

    intent = parsed["intent"]
    if intent == "ask_finance":
        from .modules.finance import service as finance_service
        current = datetime.now(ZoneInfo("Asia/Kolkata"))
        all_time = bool(re.search(r"\b(all\s+time|overall|so\s+far)\b", text_input, re.I))
        report = finance_service.summary(db, current.year, current.month, all_time=all_time)
        return {**replies.finance_summary(Decimal(report["capital_balance"]), Decimal(report["sales_before_tax"]),
                                           Decimal(report["expenses"]), Decimal(report["profit_on_known_costs"])),
                "intent": intent, "finance": report}
    if intent == "ask_balances_summary":
        from .modules.payments import service as payments_service
        report = payments_service.balances_summary(db)
        return {**replies.balances_summary(
                    Decimal(report["total_receivable_inr"]), Decimal(report["total_payable_inr"]),
                    [(row["name"], Decimal(row["outstanding"])) for row in report["customers"]],
                    [(row["name"], Decimal(row["outstanding"])) for row in report["suppliers"]]),
                "intent": intent, "balances": report}
    if intent in ("yes", "no"):
        # A yes/no-sounding sentence that was not an explicit decision. Do not claim
        # "nothing waiting" if a proposal IS waiting.
        return replies.confirm_unclear() if pending else replies.no_pending()
    if intent == "briefing":
        return {"intent": intent, **get_briefing(db)}
    if intent == "send_order":
        supplier_name = parsed.get("supplier")
        supplier = _one(db, "SELECT id,name FROM suppliers WHERE shop_id=:shop AND status='active' AND lower(name)=lower(:name) LIMIT 1",
                        shop=_shop(db), name=supplier_name or "") if supplier_name else None
        groups = _reorder_groups(db)
        if supplier is None and len(groups) == 1:
            supplier = {"id": groups[0]["supplier_id"], "name": groups[0]["supplier"]}
        if supplier is None:
            return {"intent": intent, "reply_ta": "Endha supplier-ku order venum?", "reply_en": "Which supplier should I prepare an order for?",
                    "_clarification_slots": parsed}
        draft = supplier_order_draft(supplier["id"], db)
        return {"intent": intent, "reply_ta": f"{supplier['name']}-ku order ready.",
                "reply_en": f"Order draft for {supplier['name']} is ready.", **draft}
    if intent == "record_payment":
        amount = parsed.get("amount_inr")
        method = parsed.get("method")
        customer_name, supplier_name = parsed.get("customer"), parsed.get("supplier")
        if amount is None or amount <= 0:
            return {"intent": intent, "reply_ta": "Evlo amount?", "reply_en": "What amount was paid?",
                    "_clarification_slots": parsed}
        if not method:
            return {"intent": intent, "reply_ta": "Cash-aa, UPI-aa, illa bank transfer-aa?", "reply_en": "Was it cash, UPI, or a bank transfer?",
                    "_clarification_slots": parsed}
        if bool(customer_name) == bool(supplier_name):
            return {"intent": intent, "reply_ta": "Yaar payment panninaanga? Customer-aa supplier-aa?", "reply_en": "Who made the payment, a customer or a supplier?",
                    "_clarification_slots": parsed}
        counterparty_type = "customer" if customer_name else "supplier"
        table, name = ("customers", customer_name) if customer_name else ("suppliers", supplier_name)
        contact = _one(db, f"SELECT id,name FROM {table} WHERE shop_id=:shop AND status='active' AND lower(name)=lower(:name) LIMIT 1",
                       shop=_shop(db), name=name)
        if not contact:
            return {"intent": intent, "reply_ta": "Andha customer/supplier active list-la illa.",
                    "reply_en": "That customer or supplier is not in the active records.", "_clarification_slots": parsed}
        direction = "in" if counterparty_type == "customer" else "out"
        payload = {"type": "payment", "counterparty_type": counterparty_type,
                   "customer_id": str(contact["id"]) if counterparty_type == "customer" else None,
                   "supplier_id": str(contact["id"]) if counterparty_type == "supplier" else None,
                   "direction": direction, "amount": str(Decimal(str(amount))), "method": method}
        prop = _save_voice_proposal(db, "payment", f"{counterparty_type}_payment", contact["id"], payload)
        return {"intent": intent, "confirmation_required": True,
                "reply_ta": f"{contact['name']}-oda ₹{amount:g} {method} payment-a note pannattuma?",
                "reply_en": f"Record a ₹{amount:g} {method} payment from {contact['name']}?" if direction == "in"
                            else f"Record a ₹{amount:g} {method} payment to {contact['name']}?",
                "proposal": {"id": prop["id"], "type": "payment", "kind": counterparty_type,
                             "name": contact["name"], "amount_inr": float(amount), "method": method}}
    if intent == "ask_balance":
        customer_name, supplier_name = parsed.get("customer"), parsed.get("supplier")
        if bool(customer_name) == bool(supplier_name):
            return {"intent": intent, "reply_ta": "Endha customer illa supplier balance venum?",
                    "reply_en": "Which customer's or supplier's balance should I check?",
                    "_clarification_slots": parsed}
        if customer_name:
            customer = _one(db, "SELECT id,name FROM customers WHERE shop_id=:shop AND status='active' AND lower(name)=lower(:name) LIMIT 1",
                            shop=_shop(db), name=customer_name)
            if not customer:
                return {"intent": intent, "reply_ta": "Andha customer active list-la illa.",
                        "reply_en": "That customer is not in the active records."}
            from .modules.credit import service as credit_service

            balance = credit_service.customer_credit(db, customer["id"])
        else:
            supplier = _one(db, "SELECT id,name FROM suppliers WHERE shop_id=:shop AND status='active' AND lower(name)=lower(:name) LIMIT 1",
                            shop=_shop(db), name=supplier_name)
            if not supplier:
                return {"intent": intent, "reply_ta": "Andha supplier active list-la illa.",
                        "reply_en": "That supplier is not in the active records."}
            from .modules.payments import service as payments_service

            balance = payments_service.supplier_outstanding(db, supplier["id"])
        outstanding = Decimal(balance["outstanding"])
        return {"intent": intent, "balance_inr": float(outstanding),
                "reply_ta": f"{customer_name or supplier_name}-oda balance ₹{outstanding:.2f}.",
                "reply_en": f"The outstanding balance for {customer_name or supplier_name} is ₹{outstanding:.2f}."}
    if intent == "set_credit_policy":
        customer_name = parsed.get("customer")
        policy_type, amount = parsed.get("policy_type"), parsed.get("amount_inr")
        if not customer_name:
            return {"intent": intent, "reply_ta": "Endha customer-ku credit limit maathanum?",
                    "reply_en": "Which customer should have a credit limit change?", "_clarification_slots": parsed}
        if policy_type not in ("weekly", "monthly") or amount is None:
            return {"intent": intent, "reply_ta": "Weekly-aa monthly-aa, limit amount evlo?",
                    "reply_en": "Should the limit be weekly or monthly, and what is the amount?",
                    "_clarification_slots": parsed}
        customer = _one(db, "SELECT id,name FROM customers WHERE shop_id=:shop AND status='active' AND lower(name)=lower(:name) LIMIT 1",
                        shop=_shop(db), name=customer_name)
        if not customer:
            return {"intent": intent, "reply_ta": "Andha customer active list-la illa.",
                    "reply_en": "That customer is not in the active records."}
        timezone_name = _one(db, "SELECT timezone FROM shops WHERE id=:shop", shop=_shop(db))["timezone"]
        payload = {"type": "credit_policy", "customer_id": str(customer["id"]),
                   "policy_type": policy_type, "limit_amount": str(Decimal(str(amount))),
                   "period_timezone": timezone_name}
        prop = _save_voice_proposal(db, "credit_policy", "customer", customer["id"], payload)
        return {"intent": intent, "confirmation_required": True,
                "reply_ta": f"{customer['name']}-ku {policy_type} credit limit ₹{amount:g}-a set pannattuma?",
                "reply_en": f"Set {customer['name']}'s {policy_type} credit limit to ₹{amount:g}?",
                "proposal": {"id": prop["id"], "type": "credit_policy", "kind": "customer",
                             "customer_id": customer["id"], "name": customer["name"],
                             "amount_inr": float(amount), "policy_type": policy_type}}
    if intent == "forget":
        # Turned-away requests never change stock, so forgetting one is instant (CLAUDE.md rule 5).
        row = _one(db, """WITH target AS (SELECT id FROM customer_requests WHERE shop_id=:shop AND status IN ('open','waiting')
            AND requested_at>=now()-interval '10 minutes' ORDER BY requested_at DESC LIMIT 1 FOR UPDATE)
            UPDATE customer_requests r SET status='cancelled' FROM target WHERE r.shop_id=:shop AND r.id=target.id
            RETURNING r.id,r.requested_product_text""",
            shop=_shop(db))
        if not row:
            return {"intent": intent, "reply_ta": "Maraka edhuvum illa.", "reply_en": "Nothing recent to forget."}
        _audit(db, "customer_request.cancelled", "customer_request", row["id"], "Forgot recent request")
        return {"intent": intent, "reply_ta": "Seri, note-a maranthutten.", "reply_en": "OK, removed the recent request."}
    if intent in ("ask_stock", "shortage", "move", "sale", "receive_stock", "refused"):
        if intent == "move" and (not parsed.get("qty") or not parsed.get("from") or not parsed.get("to")):
            return {"intent": intent, "reply_ta": "Evlo, enga irundhu enga-ku maathanum?", "reply_en": "How many should I move, and between which locations?",
                    "_clarification_slots": parsed}
        if intent == "sale" and not parsed.get("qty"):
            return {"intent": intent, "reply_ta": "Ethana item bill podanum?", "reply_en": "What quantity should I put on the bill?",
                    "_clarification_slots": parsed}
        if intent == "receive_stock" and (not parsed.get("qty") or parsed.get("unit_cost") is None):
            return {"intent": intent, "reply_ta": "Evlo stock vandhudhu, oru unit cost evlo?", "reply_en": "How much stock arrived, and what is the cost per unit?",
                    "_clarification_slots": parsed}
        product, candidates = (None, []) if body.item_id else _find_product(db, parsed.get("item"), parsed.get("size"), parsed.get("brand"))
        chosen_id = body.item_id or (uuid.UUID(parsed["item_id"]) if parsed.get("item_id") else None)
        if chosen_id:
            product = _one(db, "SELECT * FROM products WHERE shop_id=:shop AND id=:id AND status='active'", shop=_shop(db), id=chosen_id)
            if product and parsed.get("brand") and str(product.get("brand") or "").casefold() != str(parsed["brand"]).casefold():
                return {**replies.which_one(), "intent": intent,
                        "candidates": [{"item_id": product["id"], "label": f"{product['name']} ({product.get('brand') or 'Brand not recorded'})"}],
                        "_clarification_slots": parsed}
        if candidates:
            return {**replies.which_one(), "intent": intent,
                    "candidates": [{"item_id": x["id"], "label": f"{x['name']} ({x.get('brand') or 'Brand not recorded'})"} for x in candidates],
                    "_clarification_slots": parsed}

        if intent == "ask_stock" and not parsed.get("item") and not chosen_id:
            return {
                "intent": intent,
                "reply_ta": "Endha product-oda stock paakanum?",
                "reply_en": "Which product's stock would you like to check?",
                "_clarification_slots": parsed,
            }

        if product is None:
            return {**(replies.not_in_catalogue() if intent == "refused" else replies.did_not_hear()),
                    "intent": intent, "_clarification_slots": parsed}
        if body.item_id:
            _learn_voice_alias(db, product, parsed.get("item"), parsed.get("size"))
        # The owner's spoken unit is kept. It is converted only with configured packaging,
        # otherwise Munshi asks. "1 box" must never silently become "1 pcs".
        spoken = ""
        if intent in ("move", "sale", "receive_stock", "refused") and parsed.get("qty") is not None:
            resolved = voice_units.resolve_quantity(parsed["qty"], parsed.get("unit"), product["base_unit"],
                                                    _unit_conversions(db, product))
            if resolved.status == "needs_conversion":
                return {**replies.unit_needs_conversion(product["name"], resolved.spoken_unit, product["base_unit"]),
                        "intent": intent, "_clarification_slots": parsed}
            parsed["qty"] = _plain_number(resolved.base_quantity)
            spoken = f" ({resolved.spoken_text})" if resolved.spoken_text else ""
        if intent == "receive_stock":
            supplier_name = parsed.get("supplier")
            supplier = _one(db, "SELECT id,name FROM suppliers WHERE shop_id=:shop AND status='active' AND lower(name)=lower(:name) LIMIT 1",
                            shop=_shop(db), name=supplier_name or "") if supplier_name else None
            if supplier is None:
                active_suppliers = _all(db, "SELECT id,name FROM suppliers WHERE shop_id=:shop AND status='active' ORDER BY name", shop=_shop(db))
                if len(active_suppliers) == 1:
                    supplier = active_suppliers[0]
                else:
                    return {"intent": intent, "reply_ta": "Endha supplier stock anuppinaanga?", "reply_en": "Which supplier delivered this stock?",
                            "_clarification_slots": parsed}
            quantity = Decimal(str(parsed["qty"]))
            unit_cost = Decimal(str(parsed["unit_cost"]))
            draft = purchasing_service.create(db, {"supplier_id": supplier["id"], "bill_date": date.today(),
                "lines": [{"product_id": product["id"], "quantity": quantity, "unit": product["base_unit"],
                           "unit_cost": unit_cost, "description": product["name"]}]}, transactional=False)
            prop = _save_voice_proposal(db, "purchase_receipt", "purchase_bill", draft["id"],
                {"type": "purchase", "purchase_id": str(draft["id"]), "product_id": str(product["id"]),
                 "quantity": str(quantity), "supplier_id": str(supplier["id"])})
            return {"intent": intent, "confirmation_required": True,
                "reply_ta": f"{supplier['name']}-kitta irundhu {quantity} {product['base_unit']} {product['name']} vandhirukku. ₹{unit_cost} per unit. Godown-la receive pannattuma?",
                "reply_en": f"Receive {quantity} {product['base_unit']}{spoken} {product['name']} from {supplier['name']} into Godown at ₹{unit_cost} per unit?",
                "proposal": {"id": prop["id"], "type": "purchase", "purchase_id": draft["id"],
                    "item_id": product["id"], "item_label": product["name"], "qty": float(quantity),
                    "unit": product["base_unit"], "amount_inr": float(draft["grand_total"]), "name": supplier["name"]}}
        if intent == "refused":
            customer = _one(db, "SELECT id,name FROM customers WHERE shop_id=:shop AND lower(name)=lower(:name) LIMIT 1", shop=_shop(db), name=parsed.get("customer") or "")
            # Saved instantly with Undo, no confirm: it never changes stock (CLAUDE.md rule 5).
            request_row = _one(db, "INSERT INTO customer_requests(shop_id,customer_id,requested_product_text,resolved_product_id,quantity,unit,status) VALUES(:shop,:customer,:name,:product,:qty,:unit,'waiting') RETURNING *",
                 shop=_shop(db), customer=customer["id"] if customer else None, name=product["name"], product=product["id"],
                 qty=Decimal(str(parsed["qty"])) if parsed.get("qty") is not None else None, unit=product["base_unit"])
            _audit(db, "customer_request.created", "customer_request", request_row["id"], "Recorded turned-away customer demand", after=request_row)
            return {**replies.refused_saved(customer["name"] if customer else None, product["name"]),
                    "ok": True, "saved_request_id": request_row["id"]}
        loc = _locations(db)
        balances = _all(db, "SELECT location_id,quantity FROM inventory_balances WHERE shop_id=:shop AND product_id=:id",
                        shop=_shop(db), id=product["id"])
        b = {"showcase": Decimal(0), "godown": Decimal(0)}
        for value in balances:
            if value["location_id"] == loc["showcase"]: b["showcase"] = value["quantity"]
            if value["location_id"] == loc["godown"]: b["godown"] = value["quantity"]
        if intent == "ask_stock":
            return {**replies.stock_answer(b["showcase"], b["godown"]),
                    "intent": intent, "item": _legacy_item(db, product["id"])}
        if intent == "shortage":
            prop = _save_voice_proposal(db, "shortage", "product", product["id"], {"type": "shortage", "product_id": str(product["id"])})
            return {**replies.stock_answer(0, int(b["godown"])), "confirmation_required": True,
                    "intent": intent, "proposal": {"id": prop["id"], "type": "shortage", "item_id": product["id"],
                        "item_label": product["name"]},
                    "item": _legacy_item(db, product["id"])}
        if intent == "move":
            qty = parsed.get("qty")
            if not qty or not parsed.get("from") or not parsed.get("to"):
                return replies.did_not_hear()
            if b[parsed["from"]] < qty:
                return replies.not_enough(parsed["from"], b[parsed["from"]])
            prop = _save_voice_proposal(db, "stock_transfer", "product", product["id"],
                {"type": "move", "product_id": str(product["id"]), "quantity": qty,
                 "from": parsed["from"], "to": parsed["to"]})
            return {**replies.move_readback(qty, product["base_unit"], product["name"], parsed["to"],
                                            spoken=spoken.strip(" ()") or None),
                    "intent": intent, "confirmation_required": True,
                    "proposal": {"id": prop["id"], "type": "move", "item_id": product["id"],
                        "item_label": product["name"], "qty": qty, "unit": product["base_unit"],
                        "from": parsed["from"], "to": parsed["to"]}}
        if intent == "sale":
            if not parsed.get("qty"):
                return replies.did_not_hear()
            customer = _one(db, "SELECT id FROM customers WHERE shop_id=:shop AND status='active' AND lower(name)=lower(:name) LIMIT 1",
                shop=_shop(db), name=parsed.get("customer") or "") if parsed.get("customer") else None
            draft = _create_bill(BillIn(idempotency_key=str(uuid.uuid4()), customer_id=customer["id"] if customer else None,
                lines=[BillLineIn(product_id=product["id"], quantity=Decimal(parsed["qty"]))]), db,
                transactional=False)
            prop = _save_voice_proposal(db, "sale", "sales_bill", draft["id"],
                                  {"type": "bill", "bill_id": str(draft["id"]), "product_id": str(product["id"]), "quantity": parsed["qty"]})
            return {"intent": "sale", "confirmation_required": True,
                "reply_ta": f"{parsed['qty']} {product['base_unit']} {product['name']} bill confirm pannattuma?",
                "reply_en": f"Confirm the bill for {parsed['qty']} {product['base_unit']}{spoken} {product['name']}?",
                "proposal": {"id": prop["id"], "type": "bill", "bill_id": draft["id"], "item_id": product["id"],
                             "item_label": product["name"], "qty": parsed["qty"], "unit": product["base_unit"], "amount_inr": draft["grand_total"]}}
    if intent in ("add_item", "add_customer", "add_supplier"):
        name = (parsed.get("item") if intent == "add_item" else parsed.get("contact_name"))
        if not name:
            return replies.did_not_hear()
        if intent == "add_item":
            if not parsed.get("brand"):
                return {"intent": "unknown", "reply_ta": "Indha product-oda Brand / Company enna?",
                        "reply_en": "What is the product's Brand / Company?", "_clarification_slots": parsed}
            from .voice_mutations import propose_operations
            result = propose_operations(db, {"operations": [{"action": "product_create", "parameters": {
                "name": name, "brand": parsed["brand"], "base_unit": parsed.get("unit") or "pcs"}}]}, commit=False)
            # Same name under another brand is allowed, but the owner should know before confirming.
            same_name = _all(db, """SELECT name,brand FROM products WHERE shop_id=:shop AND status='active'
                AND lower(btrim(name))=lower(btrim(:name)) ORDER BY brand""", shop=_shop(db), name=name)
            if same_name and result.get("proposal"):
                brands = ", ".join(row["brand"] or "no brand" for row in same_name)
                result = {**result, "reply_ta": f"{same_name[0]['name']} already irukku ({brands}). " + result.get("reply_ta", ""),
                          "reply_en": f"{same_name[0]['name']} already exists ({brands}). " + result.get("reply_en", "")}
            return result
        entity_type = "product" if intent == "add_item" else "customer" if intent == "add_customer" else "supplier"
        payload = {"type": intent, "name": name, "phone": parsed.get("phone") or parsed.get("whatsapp")}
        prop = _save_voice_proposal(db, intent, entity_type, uuid.uuid4(), payload)
        return {"intent": intent, "confirmation_required": True,
                "reply_ta": f"{name}-a add pannattuma? Sariya?", "reply_en": f"Add {name}? Please confirm.",
                "proposal": {"id": prop["id"], "type": "add_item" if entity_type == "product" else "add_contact",
                             "kind": entity_type, "name": name}}
    if intent in ("yes", "no"):
        return replies.no_pending()
    return {**replies.did_not_hear(), "intent": intent,
            "_clarification_slots": parsed if intent != "unknown" or parsed.get("item") else None}


@router.post("/interpret")
def interpret(body: InterpretBody, idempotency_key: str | None = Header(default=None, min_length=1, max_length=200),
              db: Session = Depends(get_db)):
    key = idempotency_key.strip() if idempotency_key else None
    request_data = {"text": body.text.strip(), "item_id": str(body.item_id) if body.item_id else None,
                    "alternatives": [value.strip() for value in body.alternatives if value.strip()]}
    request_hash = hashlib.sha256(json.dumps(request_data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    turn_id = key or str(uuid.uuid4())
    if key:
        inserted = _one(db, """INSERT INTO idempotency_records(shop_id,idempotency_key,operation_type,request_hash,status)
            VALUES(:shop,:key,'voice.interpret',:hash,'processing')
            ON CONFLICT(shop_id,idempotency_key) DO NOTHING RETURNING id""",
            shop=_shop(db), key=key, hash=request_hash)
        if not inserted:
            prior = _one(db, """SELECT operation_type,request_hash,status FROM idempotency_records
                WHERE shop_id=:shop AND idempotency_key=:key FOR UPDATE""", shop=_shop(db), key=key)
            if prior["operation_type"] != "voice.interpret" or prior["request_hash"] != request_hash:
                raise HTTPException(409, "Idempotency key was already used for another voice request.")
            if prior["status"] != "completed":
                raise HTTPException(409, "This voice request is still processing. Retry with the same key.")
            replay = _one(db, """SELECT extracted_slots->'response' AS response FROM conversation_turns
                WHERE shop_id=:shop AND direction='outbound' AND extracted_slots->>'voice_turn_id'=:key
                ORDER BY created_at DESC LIMIT 1""", shop=_shop(db), key=key)
            if replay and replay["response"]:
                return replay["response"]
            raise HTTPException(409, "The saved voice response is unavailable. Start a new message.")
    session_id = _session_id(db)
    _turn(db, session_id, "inbound", body.text, slots={"voice_turn_id": turn_id, "request": request_data})
    try:
        result = _voice_reply(db, body, session_id)
    except Exception:
        db.info.pop("_voice_orchestration", None)
        db.rollback()
        raise
    orchestration = db.info.pop("_voice_orchestration", None)
    slots = result.pop("_clarification_slots", None)
    response = {"heard": body.text, **result}
    extracted = slots or result
    if orchestration is not None:
        extracted = {
            **(extracted if isinstance(extracted, dict) else {}),
            "orchestration_status": orchestration.status,
            "orchestration_warnings": orchestration.warnings,
        }
        if orchestration.interpretation is not None:
            extracted["canonical_interpretation"] = (
                orchestration.interpretation.model_dump(mode="json")
            )
        if orchestration.approval_response is not None:
            extracted["approval_response"] = orchestration.approval_response
    _turn(db, session_id, "outbound", result.get("reply_en", ""), result.get("intent"),
          "clarification" if slots else "confirmation" if result.get("confirmation_required") else "answered",
          {"voice_turn_id": turn_id, "response": jsonable_encoder(response), "extracted": extracted})
    if not slots and not result.get("confirmation_required"):
        db.execute(text("UPDATE conversation_sessions SET ended_at=now() WHERE shop_id=:shop AND id=:id"),
                   {"shop": _shop(db), "id": session_id})
    if key:
        db.execute(text("""UPDATE idempotency_records SET status='completed',result_ref=:result
            WHERE shop_id=:shop AND idempotency_key=:key"""),
            {"result": str(session_id), "shop": _shop(db), "key": key})
    db.commit()
    return response


def _cancel_proposal(db: Session, proposal_id: uuid.UUID, *, commit: bool = True):
    row = _one(db, "SELECT * FROM approval_proposals WHERE shop_id=:shop AND id=:id FOR UPDATE", shop=_shop(db), id=proposal_id)
    if not row:
        raise HTTPException(404, "proposal not found")
    if row["payload_json"].get("_voice_actor") not in (None, str(db.info.get("user_id") or "demo")):
        raise HTTPException(403, "Only the requesting owner can cancel this proposal.")
    if row["payload_json"].get("type") in {"voice_product_change", "voice_operations"}:
        auth.require_owner_role(db)
        if row["payload_json"].get("actor") != str(db.info.get("user_id") or "demo"):
            raise HTTPException(403, "Only the owner who requested this change can cancel it.")
    if row["status"] == "pending":
        db.execute(text("UPDATE approval_proposals SET status='cancelled' WHERE shop_id=:shop AND id=:id"),
                   {"shop": _shop(db), "id": proposal_id})
        payload = row["payload_json"]
        if payload.get("type") == "bill":
            db.execute(text("UPDATE sales_bills SET bill_status='cancelled' WHERE shop_id=:shop AND id=:id AND bill_status='draft'"),
                       {"shop": _shop(db), "id": payload["bill_id"]})
        elif payload.get("type") == "purchase":
            db.execute(text("UPDATE purchase_bills SET status='cancelled' WHERE shop_id=:shop AND id=:id AND status='draft'"),
                       {"shop": _shop(db), "id": payload["purchase_id"]})
        _audit(db, "approval.cancelled", "approval_proposal", proposal_id, "Cancelled pending proposal")
        if commit:
            db.commit()
    return {"ok": True, "reply_ta": "Seri, vittudren.", "reply_en": "OK, cancelled."}


@router.post("/cancel")
def cancel(body: CancelBody, db: Session = Depends(get_db)):
    return _cancel_proposal(db, body.proposal_id)


def _voice_multi_line_bill(db: Session, operations: list) -> dict | None:
    """'3 fan belt, 2 GI clamp vithom' -> one draft bill with a line per item and one read-back.
    Only when every request is a sale whose item, quantity and unit are clear; otherwise None and
    the caller says what it heard without doing any of it."""
    from . import voice_legacy_adapter, voice_units
    from .voice_schema import OperationAction
    if not all(op.action == OperationAction.SALE for op in operations):
        return None
    lines, customer_name = [], None
    for op in operations:
        slots = voice_legacy_adapter.slots_for_operation(op)
        if not slots or not slots.get("qty") or not slots.get("item"):
            return None
        product, candidates = _find_product(db, slots.get("item"), slots.get("size"), slots.get("brand"))
        if product is None or candidates:
            return None
        spoken_unit = voice_units.canonical_unit(slots.get("unit"))
        if spoken_unit and spoken_unit != voice_units.canonical_unit(product["base_unit"]):
            return None  # "box" for an item counted in pcs: the one-item path asks about packaging
        qty = Decimal(str(slots["qty"]))
        if qty <= 0 or qty != qty.to_integral_value():
            return None
        lines.append((product, int(qty)))
        customer_name = customer_name or slots.get("customer")
    if len({str(product["id"]) for product, _ in lines}) != len(lines):
        return None  # the same item twice: let the owner say it once with the total
    customer = _one(db, "SELECT id FROM customers WHERE shop_id=:shop AND status='active' AND lower(name)=lower(:name) LIMIT 1",
                    shop=_shop(db), name=customer_name) if customer_name else None
    draft = _create_bill(BillIn(idempotency_key=str(uuid.uuid4()), customer_id=customer["id"] if customer else None,
        lines=[BillLineIn(product_id=product["id"], quantity=Decimal(qty)) for product, qty in lines]), db, transactional=False)
    prop = _save_voice_proposal(db, "sale", "sales_bill", draft["id"],
        {"type": "bill", "bill_id": str(draft["id"]), "lines": [{"product_id": str(p["id"]), "quantity": q} for p, q in lines]})
    spoken = ", ".join(f"{qty} {product['base_unit']} {product['name']}" for product, qty in lines)
    return {"intent": "sale", "confirmation_required": True,
            "reply_ta": f"{spoken}. Total ₹{draft['grand_total']}. Bill confirm pannattuma?",
            "reply_en": f"Bill for {spoken}. Total ₹{draft['grand_total']}. Confirm?",
            "proposal": {"id": prop["id"], "type": "bill", "bill_id": draft["id"], "amount_inr": draft["grand_total"],
                         "lines": [{"item_id": product["id"], "item_label": product["name"], "qty": qty,
                                    "unit": product["base_unit"]} for product, qty in lines]}}


def _confirm_proposal(db: Session, proposal_id: uuid.UUID, idempotency_key: str, *, commit: bool = True):
    auth.require_owner_role(db)
    shop = _shop(db)
    scope = _one(db, "SELECT payload_json FROM approval_proposals WHERE shop_id=:shop AND id=:id", shop=shop, id=proposal_id)
    if scope and scope["payload_json"].get("_voice_actor") not in (None, str(db.info.get("user_id") or "demo")):
        raise HTTPException(403, "Only the requesting owner can confirm this proposal.")
    if scope and scope["payload_json"].get("type") in {"voice_operations", "voice_product_change"}:
        auth.require_owner_role(db)
        if scope["payload_json"].get("actor") != str(db.info.get("user_id") or "demo"):
            raise HTTPException(403, "Only the requesting owner can confirm this proposal.")
    record = _one(db, "SELECT * FROM idempotency_records WHERE shop_id=:shop AND idempotency_key=:key FOR UPDATE",
                  shop=shop, key=idempotency_key)
    if record:
        if record["result_ref"] != str(proposal_id):
            raise HTTPException(409, "idempotency key was used for another operation")
        if record["status"] == "completed":
            saved = _one(db, "SELECT after_state FROM audit_events WHERE shop_id=:shop AND entity_id=:id AND event_type='approval.committed' ORDER BY created_at DESC LIMIT 1", shop=shop, id=proposal_id)
            if saved and saved.get("after_state"):
                return saved["after_state"]
            return {"ok": True, "reply_en": "This operation was already completed."}
    row = _one(db, "SELECT * FROM approval_proposals WHERE shop_id=:shop AND id=:id FOR UPDATE", shop=shop, id=proposal_id)
    if not row:
        raise HTTPException(404, "proposal not found")
    if row["status"] == "committed":
        return {"ok": True, "reply_ta": "Idhu munnaadiye mudinjiduchu.", "reply_en": "This operation was already completed."}
    if row["status"] != "pending" or (row["expires_at"] and row["expires_at"] <= datetime.now(timezone.utc)):
        raise HTTPException(409, "proposal is cancelled or expired")
    if hashlib.sha256(json.dumps(row["payload_json"], sort_keys=True, default=str).encode()).hexdigest() != row["payload_hash"]:
        raise HTTPException(409, "proposal payload does not match what was approved; please ask again")
    if not record:
        db.execute(text("""INSERT INTO idempotency_records(shop_id,idempotency_key,operation_type,request_hash,result_ref,status)
            VALUES(:shop,:key,'approval',:hash,:ref,'processing')"""),
            {"shop": shop, "key": idempotency_key, "hash": row["payload_hash"], "ref": str(proposal_id)})
    payload = row["payload_json"]
    if payload.get("type") in {"bill", "purchase", "move", "shortage", "payment", "credit_policy"}:
        auth.require_owner_role(db)
    if payload.get("type") == "bill":
        bill_id = uuid.UUID(payload["bill_id"])
        billing_service.complete_bill(db, bill_id, f"voice-bill:{proposal_id}", transactional=False)
        bill_result = _sales_bill(db, bill_id)
        result = {"ok": True, "intent": "sale", "bill": bill_result,
                  "reply_ta": f"Bill mudinjiduchu. Total ₹{bill_result['total_inr']}.",
                  "reply_en": f"Bill completed. Total ₹{bill_result['total_inr']}."}
    elif payload.get("type") == "purchase":
        purchase_id = uuid.UUID(payload["purchase_id"])
        purchase = purchasing_service.post(db, purchase_id, transactional=False)
        line = next((item for item in purchase["lines"]
                     if str(item["product_id"]) == str(payload["product_id"])), None)
        if not line:
            raise HTTPException(409, "purchase proposal no longer matches its bill line")
        # Receive only the approved product and quantity, using the shared
        # receiver so stock, batches and customer callbacks remain consistent.
        receipt = _receive_stock(uuid.UUID(payload["product_id"]), Decimal(str(payload["quantity"])),
            "godown", db, commit=False, supplier_id=uuid.UUID(payload["supplier_id"]),
            purchase_bill_line_id=uuid.UUID(str(line["id"])), unit_cost=Decimal(str(line["unit_cost"])),
            idempotency_key=f"voice-purchase-receipt:{proposal_id}")
        purchase = purchasing_service.get_bill(db, purchase_id)
        result = {"ok": True, "intent": "receive_stock", "purchase": purchase,
                  "reply_ta": "Stock receive panni Godown-la add pannitten.",
                  "reply_en": f"Purchase received into Godown. Total ₹{purchase['grand_total']}."}
    elif payload.get("type") == "move":
        loc = _locations(db)
        product_id = uuid.UUID(payload["product_id"])
        src, dst = loc[payload["from"]], loc[payload["to"]]
        quantity = Decimal(str(payload["quantity"]))
        product = _one(db, "SELECT base_unit,name FROM products WHERE shop_id=:shop AND id=:id", shop=shop, id=product_id)
        if not product:
            raise HTTPException(404, "product not found")
        inventory_service.transfer_stock(db, product_id=product_id, from_location_id=src,
            to_location_id=dst, quantity=quantity, unit=product["base_unit"], owner_approved=True,
            idempotency_key=f"voice-transfer:{proposal_id}", transactional=False)
        _audit(db, "inventory.transferred", "product", product_id, "Confirmed voice stock transfer",
               after={"from": payload["from"], "to": payload["to"], "quantity": quantity})
        result = {"ok": True, "reply_ta": "Seri, maathitten.", "reply_en": f"Moved {quantity} {product['base_unit']} {product['name']}."}
    elif payload.get("type") == "shortage":
        product_id = uuid.UUID(payload["product_id"])
        showcase = _locations(db)["showcase"]
        balance = _one(db, "SELECT quantity FROM inventory_balances WHERE shop_id=:shop AND product_id=:product AND location_id=:location FOR UPDATE", shop=shop, product=product_id, location=showcase)
        if balance and balance["quantity"] > 0:
            quantity = balance["quantity"]
            db.execute(text("UPDATE inventory_balances SET quantity=0,updated_at=now() WHERE shop_id=:shop AND product_id=:product AND location_id=:location"), {"shop": shop, "product": product_id, "location": showcase})
            db.execute(text("UPDATE stock_batches SET remaining_quantity=0 WHERE shop_id=:shop AND product_id=:product AND location_id=:location"), {"shop": shop, "product": product_id, "location": showcase})
            product = _one(db, "SELECT base_unit FROM products WHERE shop_id=:shop AND id=:id", shop=shop, id=product_id)
            db.execute(text("INSERT INTO stock_movements(shop_id,product_id,from_location_id,movement_type,quantity,unit,source_type) VALUES(:shop,:product,:location,'adjustment',:qty,:unit,'voice_shortage')"), {"shop": shop, "product": product_id, "location": showcase, "qty": quantity, "unit": product["base_unit"]})
        result = {"ok": True, "reply_ta": "Seri, note pannitten.", "reply_en": "Shortage noted."}
    elif payload.get("type") == "payment":
        from .modules.payments import service as payments_service

        payment = payments_service.record_payment(db,
            counterparty_type=payload["counterparty_type"],
            customer_id=uuid.UUID(payload["customer_id"]) if payload.get("customer_id") else None,
            supplier_id=uuid.UUID(payload["supplier_id"]) if payload.get("supplier_id") else None,
            direction=payload["direction"], amount=Decimal(payload["amount"]), method=payload["method"],
            paid_at=datetime.now(timezone.utc), idempotency_key=f"voice-payment:{proposal_id}",
            transactional=False)
        result = {"ok": True, "intent": "record_payment", "payment": payment,
                  "reply_ta": "Payment note pannitten.", "reply_en": "Payment recorded."}
    elif payload.get("type") == "credit_policy":
        auth.require_owner_role(db)
        from .modules.credit import service as credit_service

        policy = credit_service.set_policy(db, customer_id=uuid.UUID(payload["customer_id"]),
            policy_type=payload["policy_type"], limit_amount=Decimal(payload["limit_amount"]),
            period_timezone=payload["period_timezone"], idempotency_key=f"voice-credit:{proposal_id}",
            owner_approved=True, transactional=False)
        result = {"ok": True, "intent": "set_credit_policy", "policy": policy,
                  "reply_ta": "Credit limit maathitten.", "reply_en": "Customer credit limit updated."}
    elif payload.get("type") in ("add_customer", "add_supplier", "add_item"):
        if payload["type"] == "add_item":
            raise HTTPException(409, "Adding a product requires its Brand / Company. Use Stock → Add product to create this item.")
        else:
            table = "customers" if payload["type"] == "add_customer" else "suppliers"
            contact = _one(db, f"INSERT INTO {table}(shop_id,name,phone) VALUES(:shop,:name,:phone) RETURNING id,name", shop=shop, name=payload["name"], phone=payload.get("phone"))
            result = {"ok": True, "contact": contact, "reply_en": f"Added {contact['name']}."}
    elif payload.get("type") == "voice_product_change":
        from .voice_mutations import execute_product_change
        result = execute_product_change(db, payload)
    elif payload.get("type") == "voice_operations":
        from .voice_mutations import execute_operations
        result = execute_operations(db, payload)
    else:
        raise HTTPException(422, "unsupported proposal type")
    db.execute(text("UPDATE approval_proposals SET status='committed',approved_by=:actor,approved_at=now(),committed_at=now() WHERE shop_id=:shop AND id=:id"),
               {"shop": shop, "id": proposal_id, "actor": db.info.get("user_id")})
    db.execute(text("INSERT INTO approval_decisions(shop_id,proposal_id,decision,actor_id,decided_at,proposal_version_hash) VALUES(:shop,:id,'approved',:actor,now(),:hash)"),
               {"shop": shop, "id": proposal_id, "actor": db.info.get("user_id"), "hash": row["payload_hash"]})
    db.execute(text("UPDATE idempotency_records SET status='completed' WHERE shop_id=:shop AND idempotency_key=:key"),
               {"shop": shop, "key": idempotency_key})
    _audit(db, "approval.committed", "approval_proposal", proposal_id, "Confirmed proposal", after=result)
    if commit:
        db.commit()
    return result


@router.post("/confirm")
def confirm(body: ConfirmBody, db: Session = Depends(get_db)):
    return _confirm_proposal(db, body.proposal_id, body.idempotency_key)


@router.get("/products")
def products(q: str = "", db: Session = Depends(get_db)):
    return _all(db, """SELECT p.*, COALESCE(a.aliases,'[]'::jsonb) AS aliases
        FROM products p LEFT JOIN LATERAL (SELECT jsonb_agg(pa.alias ORDER BY pa.alias) AS aliases
        FROM product_aliases pa WHERE pa.shop_id=p.shop_id AND pa.product_id=p.id) a ON true
        WHERE p.shop_id=:shop AND p.status='active' AND (:q='' OR p.name ILIKE :pattern OR p.brand ILIKE :pattern OR p.product_code ILIKE :pattern)
        ORDER BY p.name,p.id""", shop=_shop(db), q=q.strip(), pattern=f"%{q.strip()}%")


def _legacy_item(db: Session, product_id: uuid.UUID) -> dict:
    row = _one(db, """SELECT p.*, COALESCE(rt.minimum_quantity,(SELECT default_reorder_level FROM shops WHERE id=p.shop_id)) AS reorder_level,
        s.id AS supplier_id, s.name AS supplier,
        COALESCE(showcase.quantity,0) AS showcase,COALESCE(godown.quantity,0) AS godown
        FROM products p LEFT JOIN LATERAL (SELECT sp.supplier_id FROM supplier_products sp
          JOIN suppliers ss ON ss.shop_id=sp.shop_id AND ss.id=sp.supplier_id AND ss.status='active'
          WHERE sp.shop_id=p.shop_id AND sp.product_id=p.id ORDER BY sp.created_at DESC LIMIT 1) sp ON true
        LEFT JOIN suppliers s ON s.shop_id=p.shop_id AND s.id=sp.supplier_id
        LEFT JOIN inventory_reorder_thresholds rt ON rt.shop_id=p.shop_id AND rt.product_id=p.id
        LEFT JOIN inventory_balances showcase ON showcase.shop_id=p.shop_id AND showcase.product_id=p.id
          AND showcase.location_id=(SELECT id FROM stock_locations WHERE shop_id=p.shop_id AND name='Showcase')
        LEFT JOIN inventory_balances godown ON godown.shop_id=p.shop_id AND godown.product_id=p.id
          AND godown.location_id=(SELECT id FROM stock_locations WHERE shop_id=p.shop_id AND name='Godown')
        WHERE p.shop_id=:shop AND p.id=:id""", shop=_shop(db), id=product_id)
    if not row:
        raise HTTPException(404, "item not found")
    size = _format_size(row["size_value"], row["size_unit"])
    label = " ".join(x for x in (row["name"], size) if x)
    return {"id": row["id"], "name": row["name"], "size": size, "label": label,
            "unit": row["base_unit"], "brand": row["brand"], "price_inr": row["current_selling_price"],
            "tax_rate": row["tax_rate"], "reorder_level": row["reorder_level"], "supplier_id": row["supplier_id"], "supplier": row["supplier"],
            "aliases": [x["alias"] for x in _all(db, "SELECT alias FROM product_aliases WHERE shop_id=:shop AND product_id=:id ORDER BY alias", shop=_shop(db), id=product_id)],
            "showcase": row["showcase"], "godown": row["godown"],
            "total": row["showcase"] + row["godown"],
            "low": row["showcase"] + row["godown"] <= row["reorder_level"]}


def _product_label(product: dict) -> str:
    size = _format_size(product.get("size_value"), product.get("size_unit"))
    return " ".join(value for value in (product.get("name"), size) if value)


@router.get("/items")
def legacy_items(q: str = "", db: Session = Depends(get_db)):
    ids = _all(db, "SELECT id FROM products WHERE shop_id=:shop AND status='active' AND (:q='' OR name ILIKE :pattern OR brand ILIKE :pattern OR product_code ILIKE :pattern) ORDER BY name,id",
                shop=_shop(db), q=q.strip(), pattern=f"%{q.strip()}%")
    return [_legacy_item(db, row["id"]) for row in ids]


@router.post("/items", status_code=201)
def legacy_create_item(body: dict, db: Session = Depends(get_db)):
    try:
        size_value, size_unit = _parse_legacy_size(body.get("size"))
        incoming = ProductIn(name=body["name"], brand=body.get("brand"), product_code=body.get("product_code"),
            variant=body.get("variant"), size_value=body.get("size_value", size_value), size_unit=body.get("size_unit", size_unit), base_unit=body.get("unit", "pcs"),
            reorder_level=body.get("reorder_level", 0), current_selling_price=body.get("price_inr"), tax_rate=body.get("tax_rate"), aliases=body.get("aliases", []))
        starting = {location: Decimal(str(body.get(location, 0) or 0)) for location in ("showcase", "godown")}
        if any(not qty.is_finite() or qty < 0 for qty in starting.values()):
            raise HTTPException(422, "starting stock must be a finite nonnegative quantity")
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(422, str(exc)) from exc
    try:
        supplier_id = uuid.UUID(str(body["supplier_id"])) if body.get("supplier_id") else None
    except ValueError as exc:
        raise HTTPException(422, "supplier_id must be a UUID") from exc
    if supplier_id and not _one(db, "SELECT id FROM suppliers WHERE shop_id=:shop AND id=:id AND status='active'", shop=_shop(db), id=supplier_id):
        raise HTTPException(404, "supplier not found")
    created = _create_product(incoming, db, commit=False)
    product_id = created["id"]
    if supplier_id:
        _set_product_supplier(db, product_id, supplier_id, commit=False)
    for location in ("showcase", "godown"):
        qty = starting[location]
        if qty > 0:
            _receive_stock(product_id, qty, location, db, commit=False)
    db.commit()
    return _legacy_item(db, product_id)


@router.get("/items/{item_id}")
def legacy_item_detail(item_id: uuid.UUID, db: Session = Depends(get_db)):
    return _legacy_item(db, item_id)


@router.patch("/items/{item_id}", dependencies=[Depends(require_owner)])
def legacy_item_update(item_id: uuid.UUID, body: dict, db: Session = Depends(get_db)):
    current = _one(db, "SELECT * FROM products WHERE shop_id=:shop AND id=:id", shop=_shop(db), id=item_id)
    if not current:
        raise HTTPException(404, "item not found")
    changes = {key: body[key] for key in ("name", "brand", "variant", "product_code",
        "category_id", "size_value", "size_unit", "reorder_level", "description", "aliases", "status", "tax_rate") if key in body}
    if "unit" in body:
        changes["base_unit"] = body["unit"]
    if "price_inr" in body:
        changes["current_selling_price"] = body["price_inr"]
    if "size" in body:
        changes["size_value"], changes["size_unit"] = _parse_legacy_size(body["size"])
    if changes:
        _update_product(item_id, ProductPatch(**changes), db, commit=False)
    if "supplier_id" in body:
        try:
            supplier_id = uuid.UUID(str(body["supplier_id"])) if body["supplier_id"] else None
        except ValueError as exc:
            raise HTTPException(422, "supplier_id must be a UUID") from exc
        _set_product_supplier(db, item_id, supplier_id, commit=False)
    if changes or "supplier_id" in body:
        db.commit()
    return _legacy_item(db, item_id)


def _set_product_supplier(db: Session, product_id: uuid.UUID, supplier_id: uuid.UUID | None,
                          commit: bool = True) -> None:
    if supplier_id and not _one(db, "SELECT id FROM suppliers WHERE shop_id=:shop AND id=:id AND status='active'",
                                shop=_shop(db), id=supplier_id):
        raise HTTPException(404, "supplier not found")
    mappings = _all(db, "SELECT id,supplier_id FROM supplier_products WHERE shop_id=:shop AND product_id=:product FOR UPDATE",
                    shop=_shop(db), product=product_id)
    for mapping in mappings:
        if supplier_id and mapping["supplier_id"] == supplier_id:
            continue
        has_history = _one(db, "SELECT id FROM supplier_product_price_history WHERE shop_id=:shop AND supplier_product_id=:mapping LIMIT 1",
                           shop=_shop(db), mapping=mapping["id"])
        if has_history:
            if not supplier_id:
                raise HTTPException(409, "supplier mapping has quote history and cannot be removed")
            continue
        db.execute(text("DELETE FROM supplier_products WHERE shop_id=:shop AND id=:id"),
                   {"shop": _shop(db), "id": mapping["id"]})
    if supplier_id:
        db.execute(text("INSERT INTO supplier_products(shop_id,supplier_id,product_id) VALUES(:shop,:supplier,:product) ON CONFLICT(shop_id,supplier_id,product_id) DO NOTHING"),
                   {"shop": _shop(db), "supplier": supplier_id, "product": product_id})
    _audit(db, "product.supplier_updated", "product", product_id, "Updated linked supplier", after={"supplier_id": supplier_id})
    if commit:
        db.commit()


def _parse_legacy_size(value: Any) -> tuple[Decimal | None, str | None]:
    if value is None or not str(value).strip():
        return None, None
    import re
    match = re.fullmatch(r"\s*(\d+\s*/\s*\d+|\d+(?:\.\d+)?)\s*(.*?)\s*", str(value))
    if not match:
        return None, None
    number, unit = match.groups()
    if "/" in number:
        numerator, denominator = (Decimal(part.strip()) for part in number.split("/", 1))
        if denominator == 0:
            raise HTTPException(422, "size denominator cannot be zero")
        size = numerator / denominator
    else:
        size = Decimal(number)
    return size, unit or None


def _format_size(value: Decimal | None, unit: str | None) -> str | None:
    if value is None or not unit:
        return None
    return f"{format(value.normalize(), 'f')} {unit}"


def _create_product(body: ProductIn, db: Session, commit: bool = True):
    shop = _shop(db)
    name = body.name.strip()
    brand = (body.brand or "").strip()
    base_unit = (body.base_unit or "pcs").strip() or "pcs"
    size_unit = (body.size_unit or "").strip() or None
    variant = (body.variant or "").strip() or None
    if not name:
        raise HTTPException(422, "product name is required")
    if not brand:
        raise HTTPException(422, "Brand / Company is required")
    identity_key = _assert_product_identity_available(db, name=name, brand=brand,
        size_value=body.size_value, size_unit=size_unit, variant=variant,
        base_unit=base_unit)
    try:
        row = _one(db, """INSERT INTO products(shop_id,name,brand,identity_key,variant,product_code,
            category_id,size_value,size_unit,base_unit,description,current_selling_price,tax_rate)
            VALUES(:shop,:name,:brand,:identity_key,:variant,:code,:category,:size,:size_unit,:unit,:description,:price,:tax)
            RETURNING *""", shop=shop, name=name, brand=brand, identity_key=identity_key, tax=body.tax_rate,
            variant=variant, code=(body.product_code or "").strip() or None,
            category=body.category_id, size=body.size_value, size_unit=size_unit,
            unit=base_unit, description=body.description, price=body.current_selling_price)
        _set_reorder_level(db, row["id"], body.reorder_level)
        seen_aliases: set[str] = set()
        for alias in body.aliases:
            alias = alias.strip()
            normalized_alias = _identity_text(alias)
            if not alias or not normalized_alias or normalized_alias in seen_aliases:
                continue
            seen_aliases.add(normalized_alias)
            db.execute(text("""INSERT INTO product_aliases(shop_id,product_id,alias,normalized_alias)
                             VALUES(:shop,:product,:alias,:normalized)"""),
                       {"shop": shop, "product": row["id"], "alias": alias,
                        "normalized": normalized_alias})
        if body.current_selling_price is not None:
            db.execute(text("INSERT INTO product_price_history(shop_id,product_id,old_price,new_price,effective_at,source) VALUES(:shop,:id,NULL,:price,now(),'initial')"),
                       {"shop": shop, "id": row["id"], "price": body.current_selling_price})
        _audit(db, "product.created", "product", row["id"], f"Created product {row['name']}", after=row)
        if commit:
            db.commit()
        return row
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "A product with this identity or product code already exists.") from exc
    except Exception:
        db.rollback()
        raise


@router.post("/products", status_code=201)
def create_product(body: ProductIn, db: Session = Depends(get_db)):
    return _create_product(body, db)


def _update_product(product_id: uuid.UUID, body: ProductPatch | ProductIn, db: Session, commit: bool = True):
    shop = _shop(db)
    old = _one(db, "SELECT * FROM products WHERE shop_id=:shop AND id=:id FOR UPDATE", shop=shop, id=product_id)
    if not old:
        raise HTTPException(404, "product not found")
    changes = body.model_dump(exclude_unset=True)
    aliases = changes.pop("aliases", None)
    status = changes.pop("status", old["status"])
    if status not in ("active", "inactive", "archived"):
        raise HTTPException(422, "status must be active, inactive or archived")
    if changes.get("name", old["name"]) is None or changes.get("base_unit", old["base_unit"]) is None:
        raise HTTPException(422, "name and base_unit cannot be null")
    requested_reorder = changes.pop("reorder_level", None)
    full_data = {"name": old["name"], "brand": old["brand"],
        "variant": old["variant"], "product_code": old["product_code"], "category_id": old["category_id"],
        "size_value": old["size_value"], "size_unit": old["size_unit"], "base_unit": old["base_unit"],
        "reorder_level": _reorder_level(db, product_id), "description": old["description"],
        "current_selling_price": old["current_selling_price"], "tax_rate": old["tax_rate"], "aliases": [a["alias"] for a in _all(db,
            "SELECT alias FROM product_aliases WHERE shop_id=:shop AND product_id=:id", shop=shop, id=product_id)]}
    full_data.update(changes)
    full_data["name"] = (full_data.get("name") or "").strip()
    full_data["brand"] = (full_data.get("brand") or "").strip() or None
    full_data["base_unit"] = (full_data.get("base_unit") or "pcs").strip() or "pcs"
    full_data["size_unit"] = (full_data.get("size_unit") or "").strip() or None
    full_data["variant"] = (full_data.get("variant") or "").strip() or None
    full_data["product_code"] = (full_data.get("product_code") or "").strip() or None
    full_data["status"] = status
    if aliases is not None:
        full_data["aliases"] = aliases
    full = ProductPatch(**full_data)
    clean_brand = (full.brand or "").strip()
    identity_key = None
    if clean_brand:
        if old["brand"] and _identity_text(clean_brand) != _identity_text(old["brand"]) and _brand_has_operational_history(db, product_id):
            raise HTTPException(409, "Brand / Company cannot be changed after stock or transaction history exists. Create a separate product to preserve history.")
        identity_key = _assert_product_identity_available(db, name=full.name, brand=clean_brand,
            size_value=full.size_value, size_unit=full.size_unit, variant=full.variant,
            base_unit=full.base_unit, exclude_id=product_id)
    elif "brand" in changes:
        raise HTTPException(422, "Brand / Company cannot be blank")
    values = full.model_dump(exclude={"aliases", "reorder_level"})
    values["identity_key"] = identity_key
    values["status"] = status
    try:
        row = _one(db, """UPDATE products SET name=:name,brand=:brand,identity_key=:identity_key,
            variant=:variant,product_code=:product_code,category_id=:category_id,size_value=:size_value,
            size_unit=:size_unit,base_unit=:base_unit,description=:description,status=:status,
            current_selling_price=:current_selling_price,tax_rate=:tax_rate,updated_at=now()
            WHERE shop_id=:shop AND id=:id RETURNING *""", shop=shop, id=product_id, **values)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "A product with this identity or product code already exists.") from exc
    if not row:
        raise HTTPException(404, "product not found")
    if not old["brand"] and clean_brand:
        db.execute(text("UPDATE sales_bill_lines SET brand_snapshot=:brand WHERE shop_id=:shop AND product_id=:id AND brand_snapshot IS NULL"),
                   {"brand": clean_brand, "shop": shop, "id": product_id})
        db.execute(text("UPDATE purchase_bill_lines SET brand_snapshot=:brand WHERE shop_id=:shop AND product_id=:id AND brand_snapshot IS NULL"),
                   {"brand": clean_brand, "shop": shop, "id": product_id})
    if requested_reorder is not None:
        _set_reorder_level(db, product_id, requested_reorder)
    if old["current_selling_price"] != full.current_selling_price and full.current_selling_price is not None:
        db.execute(text("""INSERT INTO product_price_history(shop_id,product_id,old_price,new_price,effective_at,source)
            VALUES(:shop,:product,:old,:new,now(),'manual')"""),
            {"shop": shop, "product": product_id, "old": old["current_selling_price"], "new": full.current_selling_price})
    if aliases is not None or "aliases" in body.model_fields_set:
        db.execute(text("DELETE FROM product_aliases WHERE shop_id=:shop AND product_id=:id"), {"shop": shop, "id": product_id})
        seen_aliases: set[str] = set()
        for alias in full.aliases:
            alias = alias.strip()
            normalized_alias = _identity_text(alias)
            if not alias or not normalized_alias or normalized_alias in seen_aliases:
                continue
            seen_aliases.add(normalized_alias)
            db.execute(text("""INSERT INTO product_aliases(shop_id,product_id,alias,normalized_alias)
                             VALUES(:shop,:id,:alias,:normalized)"""),
                       {"shop": shop, "id": product_id, "alias": alias,
                        "normalized": normalized_alias})
    _audit(db, "product.updated", "product", product_id, f"Updated product {row['name']}", before=old, after=row)
    if commit:
        db.commit()
    return row


@router.patch("/products/{product_id}", dependencies=[Depends(require_owner)])
def update_product(product_id: uuid.UUID, body: ProductPatch | ProductIn, db: Session = Depends(get_db)):
    return _update_product(product_id, body, db)


@router.get("/catalogue/categories")
def list_categories(db: Session = Depends(get_db)):
    return _all(db, "SELECT * FROM categories WHERE shop_id=:shop AND status='active' ORDER BY name", shop=_shop(db))


@router.post("/catalogue/categories", status_code=201)
def create_category(body: CategoryIn, db: Session = Depends(get_db)):
    row = _one(db, "INSERT INTO categories(shop_id,parent_id,name) VALUES(:shop,:parent,:name) RETURNING *",
               shop=_shop(db), parent=body.parent_id, name=body.name.strip())
    db.commit()
    return row


@router.post("/catalogue/products", status_code=201)
def create_catalogue_product(body: ProductIn, db: Session = Depends(get_db)):
    return create_product(body, db)


@router.patch("/catalogue/products/{product_id}", dependencies=[Depends(require_owner)])
def update_catalogue_product(product_id: uuid.UUID, body: ProductPatch, db: Session = Depends(get_db)):
    return update_product(product_id, body, db)


@router.get("/catalogue/products")
def catalogue_products(q: str = "", category_id: uuid.UUID | None = None,
                       status: str = "active", db: Session = Depends(get_db)):
    if status not in ("active", "inactive", "archived", "all"):
        raise HTTPException(422, "invalid product status filter")
    return _all(db, """SELECT p.*,COALESCE(rt.minimum_quantity,(SELECT default_reorder_level FROM shops WHERE id=p.shop_id)) AS reorder_level
        FROM products p LEFT JOIN inventory_reorder_thresholds rt
          ON rt.shop_id=p.shop_id AND rt.product_id=p.id
        WHERE p.shop_id=:shop AND (:status='all' OR p.status=:status)
        AND (CAST(:category AS uuid) IS NULL OR p.category_id=:category)
        AND (:q='' OR p.name ILIKE :pattern OR p.brand ILIKE :pattern OR p.product_code ILIKE :pattern) ORDER BY p.name""",
        shop=_shop(db), status=status, category=category_id, q=q.strip(), pattern=f"%{q.strip()}%")


@router.get("/catalogue/products/resolve")
def resolve_product(q: str = Query(min_length=1, max_length=300), brand: str | None = Query(default=None, max_length=200), db: Session = Depends(get_db)):
    product, candidates = _find_product(db, q, requested_brand=brand)
    if product:
        return {"status": "matched", "product": _legacy_item(db, product["id"])}
    return {"status": "ambiguous" if candidates else "not_found",
            "candidates": [{"id": x["id"], "name": x["name"], "brand": x.get("brand")} for x in candidates]}


@router.get("/catalogue/products/{product_id}")
def catalogue_product_detail(product_id: uuid.UUID, db: Session = Depends(get_db)):
    return _one(db, "SELECT * FROM products WHERE shop_id=:shop AND id=:id", shop=_shop(db), id=product_id) or (_ for _ in ()).throw(HTTPException(404, "product not found"))


@router.get("/catalogue/products/{product_id}/price-history")
def catalogue_product_price_history(product_id: uuid.UUID, db: Session = Depends(get_db)):
    return _all(db, "SELECT * FROM product_price_history WHERE shop_id=:shop AND product_id=:id ORDER BY effective_at DESC",
                shop=_shop(db), id=product_id)


@router.post("/catalogue/products/{product_id}/price", dependencies=[Depends(require_owner)])
def change_product_price(product_id: uuid.UUID, body: PriceIn, db: Session = Depends(get_db)):
    shop = _shop(db)
    old = _one(db, "SELECT current_selling_price FROM products WHERE shop_id=:shop AND id=:id FOR UPDATE", shop=shop, id=product_id)
    if not old:
        raise HTTPException(404, "product not found")
    row = _one(db, "UPDATE products SET current_selling_price=:price,updated_at=now() WHERE shop_id=:shop AND id=:id RETURNING *",
               shop=shop, id=product_id, price=body.price)
    db.execute(text("INSERT INTO product_price_history(shop_id,product_id,old_price,new_price,effective_at,source) VALUES(:shop,:id,:old,:new,now(),'manual')"),
               {"shop": shop, "id": product_id, "old": old["current_selling_price"], "new": body.price})
    db.commit()
    return row


@router.get("/suppliers/{supplier_id}/products")
def supplier_products(supplier_id: uuid.UUID, db: Session = Depends(get_db)):
    return _all(db, "SELECT * FROM supplier_products WHERE shop_id=:shop AND supplier_id=:supplier ORDER BY id",
                shop=_shop(db), supplier=supplier_id)


@router.post("/suppliers/{supplier_id}/products", status_code=201, dependencies=[Depends(require_owner)])
def create_supplier_product(supplier_id: uuid.UUID, body: SupplierProductIn, db: Session = Depends(get_db)):
    shop = _shop(db)
    try:
        row = _one(db, """INSERT INTO supplier_products(shop_id,supplier_id,product_id,supplier_product_name,
            supplier_product_code,quoted_price,currency_code,moq,lead_time_days)
            VALUES(:shop,:supplier,:product,:name,:code,:price,:currency,:moq,:lead) RETURNING *""",
            shop=shop, supplier=supplier_id, product=body.product_id, name=body.supplier_product_name,
            code=body.supplier_product_code, price=body.quoted_price, currency=body.currency_code,
            moq=body.moq, lead=body.lead_time_days)
        if body.quoted_price is not None:
            product = _one(db, "SELECT base_unit FROM products WHERE shop_id=:shop AND id=:id", shop=shop, id=body.product_id)
            db.execute(text("""INSERT INTO supplier_product_price_history(shop_id,supplier_product_id,price,unit,observed_at,source_type)
                VALUES(:shop,:mapping,:price,:unit,now(),'mapping_create')"""),
                {"shop": shop, "mapping": row["id"], "price": body.quoted_price, "unit": product["base_unit"]})
        db.commit()
        return row
    except Exception:
        db.rollback()
        raise


@router.get("/suppliers/product-mappings/{mapping_id}/quotes")
def get_supplier_quotes(mapping_id: uuid.UUID, db: Session = Depends(get_db)):
    return _all(db, "SELECT * FROM supplier_product_price_history WHERE shop_id=:shop AND supplier_product_id=:id ORDER BY observed_at DESC",
                shop=_shop(db), id=mapping_id)


@router.post("/suppliers/product-mappings/{mapping_id}/quotes", status_code=201, dependencies=[Depends(require_owner)])
def add_supplier_quote(mapping_id: uuid.UUID, body: PriceIn, db: Session = Depends(get_db)):
    mapping = _one(db, "SELECT * FROM supplier_products WHERE shop_id=:shop AND id=:id FOR UPDATE", shop=_shop(db), id=mapping_id)
    if not mapping:
        raise HTTPException(404, "supplier product mapping not found")
    product = _one(db, "SELECT base_unit FROM products WHERE shop_id=:shop AND id=:id", shop=_shop(db), id=mapping["product_id"])
    row = _one(db, """INSERT INTO supplier_product_price_history(shop_id,supplier_product_id,price,unit,observed_at,source_type)
        VALUES(:shop,:mapping,:price,:unit,now(),'manual') RETURNING *""", shop=_shop(db), mapping=mapping_id,
        price=body.price, unit=product["base_unit"])
    db.execute(text("UPDATE supplier_products SET quoted_price=:price,last_verified_at=now() WHERE shop_id=:shop AND id=:id"),
               {"price": body.price, "shop": _shop(db), "id": mapping_id})
    db.commit()
    return row


@router.get("/customers")
def customers(q: str = "", db: Session = Depends(get_db)):
    rows = _all(db, "SELECT id FROM customers WHERE shop_id=:shop AND status='active' AND (:q='' OR name ILIKE :pattern OR phone ILIKE :pattern) ORDER BY name",
                shop=_shop(db), q=q.strip(), pattern=f"%{q.strip()}%")
    return [_contact_view(db, "customer", row["id"]) for row in rows]


@router.post("/customers", status_code=201)
def create_customer(body: ContactIn, db: Session = Depends(get_db)):
    row = _insert_contact(db, "customers", body, {"customer_type": body.customer_type})
    row["requests"] = []
    return row


@router.get("/suppliers")
def suppliers(q: str = "", db: Session = Depends(get_db)):
    rows = _all(db, "SELECT id FROM suppliers WHERE shop_id=:shop AND status='active' AND (:q='' OR name ILIKE :pattern OR phone ILIKE :pattern) ORDER BY name",
                shop=_shop(db), q=q.strip(), pattern=f"%{q.strip()}%")
    return [_contact_view(db, "supplier", row["id"]) for row in rows]


@router.post("/suppliers", status_code=201)
def create_supplier(body: ContactIn, db: Session = Depends(get_db)):
    row = _insert_contact(db, "suppliers", body, {"contact_person": body.contact_person, "payment_terms": body.payment_terms,
        "credit_period_days": body.credit_period_days, "credit_limit": body.credit_limit})
    row["whatsapp"] = row.get("phone")
    row["items"] = []
    return row


def _insert_contact(db: Session, table: str, body: ContactIn, extra: dict) -> dict:
    allowed = {"customers": {"customer_type"}, "suppliers": {"contact_person", "payment_terms", "credit_period_days", "credit_limit"}}[table]
    values = {"shop": _shop(db), "name": body.name.strip(), "phone": body.phone or (body.whatsapp if table == "suppliers" else None),
              "email": body.email, "address": body.address, "notes": body.notes}
    values.update({k: v for k, v in extra.items() if k in allowed})
    if table == "customers" and body.phone_consent:
        values["phone_consent_at"] = datetime.now(timezone.utc)
    columns = list(values)
    try:
        row = _one(db, f"INSERT INTO {table}({','.join('shop_id' if k=='shop' else k for k in columns)}) "
                   f"VALUES({','.join(':'+k for k in columns)}) RETURNING *", **values)
        _audit(db, f"{table[:-1]}.created", table[:-1], row["id"], f"Created {table[:-1]} {row['name']}", after=row)
        db.commit()
        return row
    except Exception:
        db.rollback()
        raise


def _contact_view(db: Session, kind: str, contact_id: uuid.UUID) -> dict:
    table = "customers" if kind == "customer" else "suppliers"
    row = _one(db, f"SELECT * FROM {table} WHERE shop_id=:shop AND id=:id", shop=_shop(db), id=contact_id)
    if not row:
        raise HTTPException(404, f"{kind} not found")
    if kind == "customer":
        row["requests"] = [_legacy_request(r) for r in _all(db, """SELECT r.*,c.name AS customer_name,c.phone AS customer_phone,
            p.name AS product_name,p.size_value,p.size_unit,p.current_selling_price FROM customer_requests r
            LEFT JOIN customers c ON c.shop_id=r.shop_id AND c.id=r.customer_id
            LEFT JOIN products p ON p.shop_id=r.shop_id AND p.id=r.resolved_product_id
            WHERE r.shop_id=:shop AND r.customer_id=:id ORDER BY r.requested_at DESC""", shop=_shop(db), id=contact_id)]
    else:
        row["whatsapp"] = row.get("phone")
        links = _all(db, """SELECT product_id,quoted_price FROM supplier_products
            WHERE shop_id=:shop AND supplier_id=:id""", shop=_shop(db), id=contact_id)
        quoted_prices = {str(link["product_id"]): link["quoted_price"] for link in links}
        linked_ids = set(quoted_prices)
        row["items"] = [
            {**item, "quoted_price": quoted_prices[str(item["id"])]}
            for item in _inventory(db)
            if str(item["id"]) in linked_ids
        ]
    return row


@router.get("/customers/{contact_id}")
def get_customer(contact_id: uuid.UUID, db: Session = Depends(get_db)):
    return _contact_view(db, "customer", contact_id)


@router.get("/suppliers/{contact_id}")
def get_supplier(contact_id: uuid.UUID, db: Session = Depends(get_db)):
    return _contact_view(db, "supplier", contact_id)


def _update_contact(db: Session, kind: str, contact_id: uuid.UUID, body: ContactPatch):
    table = "customers" if kind == "customer" else "suppliers"
    values = body.model_dump(exclude_unset=True)
    if values.get("name") is None:
        raise HTTPException(422, "name cannot be null")
    if "whatsapp" in values and kind == "supplier":
        values["phone"] = values.pop("whatsapp")
    consent = values.pop("phone_consent", None)
    allowed = {"name", "phone", "email", "address", "notes", "customer_type", "contact_person", "payment_terms", "credit_period_days", "credit_limit"}
    values = {k: v for k, v in values.items() if k in allowed}
    if kind == "customer" and consent is not None:
        values["phone_consent_at"] = datetime.now(timezone.utc) if consent else None
    if not values:
        return _contact_view(db, kind, contact_id)
    values.update({"shop": _shop(db), "id": contact_id})
    sets = ",".join(f"{k}=:{k}" for k in values if k not in ("shop", "id"))
    row = _one(db, f"UPDATE {table} SET {sets},updated_at=now() WHERE shop_id=:shop AND id=:id RETURNING id", **values)
    if not row:
        raise HTTPException(404, f"{kind} not found")
    _audit(db, f"{kind}.updated", kind, contact_id, f"Updated {kind}", after=values)
    db.commit()
    return _contact_view(db, kind, contact_id)


@router.patch("/customers/{contact_id}")
def update_customer(contact_id: uuid.UUID, body: ContactPatch, db: Session = Depends(get_db)):
    return _update_contact(db, "customer", contact_id, body)


@router.patch("/suppliers/{contact_id}")
def update_supplier(contact_id: uuid.UUID, body: ContactPatch, db: Session = Depends(get_db)):
    return _update_contact(db, "supplier", contact_id, body)


@router.delete("/customers/{contact_id}", dependencies=[Depends(require_owner)])
def disable_customer(contact_id: uuid.UUID, db: Session = Depends(get_db)):
    row = _one(db, "UPDATE customers SET status='inactive',updated_at=now() WHERE shop_id=:shop AND id=:id RETURNING id", shop=_shop(db), id=contact_id)
    if not row:
        raise HTTPException(404, "customer not found")
    _audit(db, "customer.disabled", "customer", contact_id, "Disabled customer")
    db.commit()
    return {"disabled": True, "kind": "customer", "id": row["id"]}


@router.delete("/suppliers/{contact_id}", dependencies=[Depends(require_owner)])
def disable_supplier(contact_id: uuid.UUID, db: Session = Depends(get_db)):
    row = _one(db, "UPDATE suppliers SET status='inactive',updated_at=now() WHERE shop_id=:shop AND id=:id RETURNING id", shop=_shop(db), id=contact_id)
    if not row:
        raise HTTPException(404, "supplier not found")
    _audit(db, "supplier.disabled", "supplier", contact_id, "Disabled supplier")
    db.commit()
    return {"disabled": True, "kind": "supplier", "id": row["id"]}


@router.get("/requests")
def requests(status: str | None = None, q: str = "", db: Session = Depends(get_db)):
    status_filter = {"called": "fulfilled", "arrived": "available"}.get(status, status)
    rows = _all(db, """SELECT r.*, c.name AS customer_name,c.phone AS customer_phone,
        p.name AS product_name,p.size_value,p.size_unit,p.current_selling_price
        FROM customer_requests r LEFT JOIN customers c ON c.shop_id=r.shop_id AND c.id=r.customer_id
        LEFT JOIN products p ON p.shop_id=r.shop_id AND p.id=r.resolved_product_id
        WHERE r.shop_id=:shop AND (CAST(:status AS text) IS NULL OR r.status=:status)
          AND (:q='' OR c.name ILIKE :pattern OR p.name ILIKE :pattern OR r.requested_product_text ILIKE :pattern)
        ORDER BY r.requested_at DESC,r.id""", shop=_shop(db), status=status_filter,
        q=q.strip(), pattern=f"%{q.strip()}%")
    return [_legacy_request(row) for row in rows]


def _legacy_request(row: dict) -> dict:
    size = _format_size(row.get("size_value"), row.get("size_unit"))
    item = row.get("product_name") or row["requested_product_text"]
    quantity = row.get("quantity")
    price = row.get("current_selling_price")
    value = quantity * price if quantity is not None and price is not None else None
    status = {"fulfilled": "called", "available": "arrived", "open": "waiting", "cancelled": "undone"}.get(row["status"], row["status"])
    return {**row, "customer": row.get("customer_name"), "customer_phone": row.get("customer_phone"), "item": item, "size": size,
            "item_id": row.get("resolved_product_id"), "count": quantity,
            "value_inr": value,
            "created_at": row["requested_at"], "arrived_at": row.get("fulfilled_at"),
            "called_at": row.get("fulfilled_at") if status == "called" else None, "status": status}


@router.patch("/requests/{request_id}/status")
def update_request_status(request_id: uuid.UUID, body: RequestStatusBody, db: Session = Depends(get_db)):
    status = body.status
    if status == "called":
        status = "fulfilled"
    if status == "arrived":
        status = "available"
    if status not in ("open", "waiting", "available", "fulfilled", "cancelled"):
        raise HTTPException(422, "invalid customer request status")
    previous = _one(db, "SELECT status FROM customer_requests WHERE shop_id=:shop AND id=:id FOR UPDATE",
                    shop=_shop(db), id=request_id)
    if not previous:
        raise HTTPException(404, "request not found")
    transitions = {"open": {"waiting", "available", "fulfilled", "cancelled"},
                   "waiting": {"available", "fulfilled", "cancelled"},
                   "available": {"fulfilled", "cancelled"},
                   "fulfilled": {"fulfilled"}, "cancelled": {"cancelled"}}
    if status not in transitions[previous["status"]]:
        raise HTTPException(409, f"cannot change request from {previous['status']} to {status}")
    row = _one(db, """UPDATE customer_requests SET status=:status,
        fulfilled_at=CASE WHEN :status IN ('fulfilled','cancelled') THEN now() ELSE fulfilled_at END
        WHERE shop_id=:shop AND id=:id RETURNING *""", shop=_shop(db), id=request_id, status=status)
    if not row:
        raise HTTPException(404, "request not found")
    _audit(db, "customer_request.status_updated", "customer_request", request_id,
           f"Changed request status to {status}", before=previous, after=row)
    db.commit()
    return request_detail(request_id, db)


@router.post("/requests", status_code=201)
def create_request(body: RequestIn, db: Session = Depends(get_db)):
    if body.customer_id and not _one(db, "SELECT id FROM customers WHERE shop_id=:shop AND id=:id AND status='active'",
                                     shop=_shop(db), id=body.customer_id):
        raise HTTPException(404, "active customer not found")
    product = _one(db, "SELECT id,name FROM products WHERE shop_id=:shop AND id=:id AND status='active'",
                    shop=_shop(db), id=body.resolved_product_id) if body.resolved_product_id else None
    if body.resolved_product_id and not product:
        raise HTTPException(404, "active product not found")
    requested_text = body.requested_product_text.strip() if body.requested_product_text else product["name"] if product else None
    if not requested_text:
        raise HTTPException(422, "requested_product_text or resolved_product_id is required")
    row = _one(db, """INSERT INTO customer_requests(shop_id,customer_id,requested_product_text,resolved_product_id,quantity,unit,notes,status)
        VALUES(:shop,:customer,:product_text,:product,:quantity,:unit,:notes,'waiting') RETURNING *""",
        shop=_shop(db), customer=body.customer_id, product_text=requested_text,
        product=body.resolved_product_id, quantity=body.quantity, unit=body.unit, notes=body.notes)
    _audit(db, "customer_request.created", "customer_request", row["id"], "Recorded customer request", after=row)
    db.commit()
    return request_detail(row["id"], db)


@router.get("/requests/{request_id}")
def request_detail(request_id: uuid.UUID, db: Session = Depends(get_db)):
    rows = _all(db, """SELECT r.*,c.name AS customer_name,c.phone AS customer_phone,p.name AS product_name,
        p.size_value,p.size_unit,p.current_selling_price FROM customer_requests r LEFT JOIN customers c ON c.shop_id=r.shop_id AND c.id=r.customer_id
        LEFT JOIN products p ON p.shop_id=r.shop_id AND p.id=r.resolved_product_id WHERE r.shop_id=:shop AND r.id=:id""",
        shop=_shop(db), id=request_id)
    if not rows:
        raise HTTPException(404, "request not found")
    events = _all(db, """SELECT before_state,after_state,created_at FROM audit_events
        WHERE shop_id=:shop AND entity_type='customer_request' AND entity_id=:id
        AND event_type IN ('customer_request.created','customer_request.status_updated','customer_request.cancelled','customer_request.available')
        ORDER BY created_at,id""", shop=_shop(db), id=request_id)
    history = [{"from_status": (event["before_state"] or {}).get("status"),
                "to_status": (event["after_state"] or {}).get("status", "cancelled"),
                "created_at": event["created_at"]} for event in events]
    return {**_legacy_request(rows[0]), "history": history}


@router.post("/requests/{request_id}/called")
def mark_request_called(request_id: uuid.UUID, db: Session = Depends(get_db)):
    return update_request_status(request_id, RequestStatusBody(status="fulfilled"), db)


@router.post("/requests/{request_id}/undo")
def undo_request(request_id: uuid.UUID, db: Session = Depends(get_db)):
    row = _one(db, """UPDATE customer_requests SET status='cancelled' WHERE shop_id=:shop AND id=:id
        AND status IN ('open','waiting') AND requested_at > now()-interval '10 seconds' RETURNING *""",
        shop=_shop(db), id=request_id)
    if not row:
        raise HTTPException(409, "undo is only possible shortly after saving a waiting request")
    _audit(db, "customer_request.cancelled", "customer_request", request_id,
           "Undid recently recorded customer request", before={"status": "waiting"}, after=row)
    db.commit()
    return request_detail(request_id, db)


@router.get("/inventory/attention")
def inventory_attention(db: Session = Depends(get_db)):
    return _inventory(db, attention=True)


@router.get("/inventory")
def inventory_list(q: str = "", db: Session = Depends(get_db)):
    rows = _inventory(db)
    return [row for row in rows if not q.strip() or q.casefold() in row["name"].casefold() or
            q.casefold() in (row.get("brand") or "").casefold() or
            (row.get("product_code") and q.casefold() in row["product_code"].casefold())]


def _inventory(db: Session, attention: bool = False):
    loc = _locations(db)
    rows = _all(db, """SELECT p.id AS product_id,p.name,p.product_code,p.base_unit,p.brand,p.size_value,p.size_unit,
        p.current_selling_price,p.tax_rate,COALESCE(rt.minimum_quantity,(SELECT default_reorder_level FROM shops WHERE id=p.shop_id)) AS reorder_level,
        (SELECT sp.supplier_id FROM supplier_products sp JOIN suppliers s ON s.shop_id=sp.shop_id AND s.id=sp.supplier_id
         WHERE sp.shop_id=p.shop_id AND sp.product_id=p.id AND s.status='active' ORDER BY sp.created_at DESC LIMIT 1) AS supplier_id,
        (SELECT s.name FROM supplier_products sp JOIN suppliers s ON s.shop_id=sp.shop_id AND s.id=sp.supplier_id
         WHERE sp.shop_id=p.shop_id AND sp.product_id=p.id AND s.status='active' ORDER BY sp.created_at DESC LIMIT 1) AS supplier,
        COALESCE((SELECT jsonb_agg(pa.alias ORDER BY pa.alias) FROM product_aliases pa
          WHERE pa.shop_id=p.shop_id AND pa.product_id=p.id),'[]'::jsonb) AS aliases,
        COALESCE(showcase.quantity,0) AS showcase_quantity,COALESCE(godown.quantity,0) AS godown_quantity,
        COALESCE(showcase.quantity,0)+COALESCE(godown.quantity,0) AS total_quantity
         FROM products p LEFT JOIN inventory_reorder_thresholds rt ON rt.shop_id=p.shop_id AND rt.product_id=p.id
         LEFT JOIN inventory_balances showcase ON showcase.shop_id=p.shop_id AND showcase.product_id=p.id AND showcase.location_id=:showcase
        LEFT JOIN inventory_balances godown ON godown.shop_id=p.shop_id AND godown.product_id=p.id AND godown.location_id=:godown
        WHERE p.shop_id=:shop AND p.status='active' ORDER BY p.name""",
        shop=_shop(db), showcase=loc["showcase"], godown=loc["godown"])
    adapted = []
    for row in rows:
        showcase_low = row["showcase_quantity"] <= row["reorder_level"] and row["godown_quantity"] > 0
        supplier_low = row["total_quantity"] <= row["reorder_level"]
        if attention and not (showcase_low or supplier_low):
            continue
        size = _format_size(row["size_value"], row["size_unit"])
        adapted.append({**row, "id": row["product_id"], "label": " ".join(x for x in (row["name"], size) if x), "unit": row["base_unit"],
            "showcase": row["showcase_quantity"], "godown": row["godown_quantity"], "total": row["total_quantity"],
            "size": size,
            "price_inr": row["current_selling_price"],
            "low": supplier_low, "showcase_restock": showcase_low,
            "supplier_reorder": supplier_low, "showcase_restock_qty": min(row["godown_quantity"], max(Decimal(0), row["reorder_level"]-row["showcase_quantity"])),
            "supplier_reorder_qty": max(Decimal(0), row["reorder_level"] * 2 - row["total_quantity"]),
            "supplier": row["supplier"], "reorder_level": row["reorder_level"],
        "recommended_action": "both" if showcase_low and supplier_low else "bring_from_godown" if showcase_low else "reorder_from_supplier" if supplier_low else "none"})
    return adapted


from .modules.inventory.routes import ReceiptCorrectionIn
from .modules.payments.routes import ReversalIn


@router.post("/bills/{bill_id}/void", dependencies=[Depends(require_owner)])
def void_sales_bill(bill_id: uuid.UUID, body: ReversalIn,
                    idempotency_key: str = Header(min_length=1, max_length=100),
                    db: Session = Depends(get_db)):
    from .modules.billing.reversals import void_unpaid
    return void_unpaid(db, bill_id, **body.model_dump(), idempotency_key=idempotency_key)


@router.post("/inventory/receipts/{receipt_id}/correct", dependencies=[Depends(require_owner)])
def correct_stock_receipt(receipt_id: uuid.UUID, body: ReceiptCorrectionIn,
                          idempotency_key: str = Header(min_length=1, max_length=100),
                          db: Session = Depends(get_db)):
    return inventory_service.correct_receipt(db, receipt_id, **body.model_dump(), idempotency_key=idempotency_key)


@router.get("/inventory/movements")
def inventory_movements(product_id: uuid.UUID | None = None, item_id: uuid.UUID | None = None,
                         limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    selected = product_id or item_id
    rows = _all(db, """SELECT m.*,p.name AS product_name,p.brand AS product_brand,src.name AS source_location,dst.name AS target_location
        FROM stock_movements m JOIN products p ON p.shop_id=m.shop_id AND p.id=m.product_id
        LEFT JOIN stock_locations src ON src.shop_id=m.shop_id AND src.id=m.from_location_id
        LEFT JOIN stock_locations dst ON dst.shop_id=m.shop_id AND dst.id=m.to_location_id
        WHERE m.shop_id=:shop AND (CAST(:product AS uuid) IS NULL OR m.product_id=:product)
        ORDER BY m.created_at DESC,m.id DESC LIMIT :limit""", shop=_shop(db), product=selected, limit=limit)
    return [{"id": r["id"], "item_id": r["product_id"], "item": r["product_name"], "brand": r["product_brand"],
             "from": r["source_location"].lower() if r["source_location"] else None,
             "to": r["target_location"].lower() if r["target_location"] else None,
             "qty": r["quantity"], "reason": r["movement_type"], "created_at": r["created_at"]} for r in rows]


@router.post("/inventory/transfers")
def transfer_stock(body: TransferBody, db: Session = Depends(get_db)):
    product_id, quantity, source, destination = body.product_id, body.quantity, body.source, body.destination
    if source == destination or source not in ("showcase", "godown") or destination not in ("showcase", "godown"):
        raise HTTPException(422, "source and destination must be different stock locations")
    shop = _shop(db)
    loc = _locations(db)
    src, dst = loc[source], loc[destination]
    balance = _one(db, "SELECT quantity FROM inventory_balances WHERE shop_id=:shop AND product_id=:product AND location_id=:location FOR UPDATE",
                   shop=shop, product=product_id, location=src)
    if not balance or balance["quantity"] < quantity:
        raise HTTPException(409, "insufficient stock at source location")
    product = _one(db, "SELECT base_unit,name FROM products WHERE shop_id=:shop AND id=:id", shop=shop, id=product_id)
    if not product:
        raise HTTPException(404, "product not found")
    prop = _save_proposal(db, "stock_transfer", "product", product_id,
        {"type": "move", "product_id": str(product_id), "quantity": str(quantity), "from": source, "to": destination})
    db.commit()
    return {"intent": "move", "confirmation_required": True,
        "reply_ta": f"{quantity} {product['base_unit']} {product['name']} {destination}-ku maathattuma? Sariya?",
        "reply_en": f"Move {quantity} {product['base_unit']} to {destination}? Please confirm.",
        "proposal": {"id": prop["id"], "type": "move", "item_id": product_id,
            "qty": quantity, "unit": product["base_unit"], "from": source, "to": destination}}


@router.post("/inventory/receive", dependencies=[Depends(require_owner)])
def receive_stock(product_id: uuid.UUID, quantity: Decimal = Query(gt=0), location: str = "godown",
                  idempotency_key: str | None = None, owner_approved: bool = Query(default=False),
                  db: Session = Depends(get_db)):
    if not owner_approved:
        raise HTTPException(409, "owner approval is required before receiving stock")
    return _receive_stock(product_id, quantity, location, db, idempotency_key=idempotency_key)


def _receive_stock(product_id: uuid.UUID, quantity: Decimal, location: str, db: Session,
                   commit: bool = True, idempotency_key: str | None = None, lot_number: str | None = None,
                   unit_cost: Decimal | None = None, expiry_date: date | None = None,
                   supplier_id: uuid.UUID | None = None,
                   purchase_bill_line_id: uuid.UUID | None = None):
    if location not in ("showcase", "godown"):
        raise HTTPException(422, "location must be showcase or godown")
    loc = _locations(db)[location]
    shop = _shop(db)
    product = _one(db, "SELECT id,name,base_unit FROM products WHERE shop_id=:shop AND id=:id", shop=shop, id=product_id)
    if not product:
        raise HTTPException(404, "product not found")
    locs = _locations(db)
    previous = _one(db, "SELECT COALESCE(sum(quantity),0) AS quantity FROM inventory_balances WHERE shop_id=:shop AND product_id=:id",
                    shop=shop, id=product_id)["quantity"]
    receipt = inventory_service.receive_stock(db, product_id=product_id, location_id=loc,
        quantity=quantity, unit=product["base_unit"], idempotency_key=idempotency_key or str(uuid.uuid4()),
        lot_number=lot_number, unit_cost=unit_cost, expiry_date=expiry_date, supplier_id=supplier_id,
        purchase_bill_line_id=purchase_bill_line_id,
        transactional=False)
    callback_ids = []
    if not receipt.get("replayed") and previous == 0:
        requests_to_notify = _all(db, """SELECT r.id,r.customer_id,r.requested_product_text,r.quantity,r.unit,r.status,
            r.requested_at,r.fulfilled_at,r.notes,c.name AS customer_name,c.phone AS customer_phone
            FROM customer_requests r LEFT JOIN customers c ON c.shop_id=r.shop_id AND c.id=r.customer_id
            WHERE r.shop_id=:shop AND r.resolved_product_id=:product AND r.status='waiting' FOR UPDATE OF r""",
            shop=shop, product=product_id)
        for req in requests_to_notify:
            db.execute(text("UPDATE customer_requests SET status='available',fulfilled_at=now() WHERE shop_id=:shop AND id=:id"),
                       {"shop": shop, "id": req["id"]})
            _audit(db, "customer_request.available", "customer_request", req["id"], "Requested item received",
                   before={"status": "waiting"}, after={"status": "available"})
            callback_ids.append(req["id"])
    if not receipt.get("replayed"):
        _audit(db, "inventory.received", "product", product_id, f"Received stock into {location}", after={"quantity": quantity})
    if commit:
        db.commit()
    callbacks = [{**request_detail(request_id, db),
        "reply_ta": "Porul vandhuduchu. Customer-ku call pannunga.",
        "reply_en": "The item has arrived. Please call the customer."} for request_id in callback_ids]
    return {"ok": True, "product_id": str(product_id), "quantity_received": quantity, "location": location,
            "callbacks": callbacks, "balances": {"showcase": _balance_after_commit(db, product_id, locs["showcase"]),
                "godown": _balance_after_commit(db, product_id, locs["godown"])}}


def _balance_after_commit(db: Session, product_id: uuid.UUID, location_id: uuid.UUID):
    row = _one(db, "SELECT quantity FROM inventory_balances WHERE shop_id=:shop AND product_id=:product AND location_id=:location",
               shop=_shop(db), product=product_id, location=location_id)
    return row["quantity"] if row else Decimal(0)


class ReceiveBody(BaseModel):
    product_id: uuid.UUID = Field(validation_alias=AliasChoices("product_id", "item_id"))
    quantity: Decimal = Field(gt=0, validation_alias=AliasChoices("quantity", "qty"))
    location: str = "godown"
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=100)
    lot_number: str | None = Field(default=None, max_length=100)
    unit_cost: Decimal | None = Field(default=None, ge=0)
    expiry_date: date | None = None
    supplier_id: uuid.UUID | None = None
    purchase_bill_line_id: uuid.UUID | None = None
    owner_approved: bool


@router.post("/receive", dependencies=[Depends(require_owner)])
def legacy_receive(body: ReceiveBody, db: Session = Depends(get_db)):
    if not body.owner_approved:
        raise HTTPException(409, "owner approval is required before receiving stock")
    result = _receive_stock(body.product_id, body.quantity, body.location, db,
                            idempotency_key=body.idempotency_key, lot_number=body.lot_number,
                            unit_cost=body.unit_cost, expiry_date=body.expiry_date, supplier_id=body.supplier_id,
                            purchase_bill_line_id=body.purchase_bill_line_id)
    balances = result["balances"]
    return {"item_id": body.product_id, "balances": {**balances, "total": balances["showcase"]+balances["godown"]},
            "callbacks": result["callbacks"]}


@router.post("/bills")
def create_bill(body: BillIn, db: Session = Depends(get_db)):
    return _create_bill(body, db)


def _create_bill(body: BillIn, db: Session, *, transactional: bool = True):
    saved = billing_service.create_bill_draft(
        db, customer_id=body.customer_id,
        lines=[{"product_id": line.product_id, "quantity": line.quantity} for line in body.lines],
        idempotency_key=body.idempotency_key, transactional=transactional, bill_type=body.bill_type,
    )
    return _sales_bill(db, saved["id"])


@router.get("/bills")
def list_sales_bills(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    ids = _all(db, "SELECT id FROM sales_bills WHERE shop_id=:shop AND bill_status='posted' ORDER BY bill_date DESC,id DESC LIMIT :limit",
                shop=_shop(db), limit=limit)
    return [_sales_bill(db, row["id"]) for row in ids]


@router.get("/bills/{bill_id}")
def sales_bill_detail(bill_id: uuid.UUID, db: Session = Depends(get_db)):
    return _sales_bill(db, bill_id)


def _sales_bill(db: Session, bill_id: uuid.UUID) -> dict:
    bill = _one(db, """SELECT b.*,c.name AS customer_name FROM sales_bills b
        LEFT JOIN customers c ON c.shop_id=b.shop_id AND c.id=b.customer_id
        WHERE b.shop_id=:shop AND b.id=:id""", shop=_shop(db), id=bill_id)
    if not bill:
        raise HTTPException(404, "bill not found")
    rows = _all(db, "SELECT * FROM sales_bill_lines WHERE shop_id=:shop AND sales_bill_id=:bill ORDER BY id",
                shop=_shop(db), bill=bill_id)
    bill["lines"] = [{"id": r["id"], "item_id": r["product_id"], "product_id": r["product_id"],
                       "item_name": r["product_name_snapshot"], "item_size": None,
                       "label": r["product_name_snapshot"], "brand_snapshot": r["brand_snapshot"],
                       "unit": r["unit"], "qty": r["quantity"],
                       "quantity": r["quantity"], "unit_price_inr": r["selling_price_snapshot"],
                       "amount_inr": r["line_total"], "line_total": r["line_total"],
                       "tax": r["tax"], "tax_rate_snapshot": r["tax_rate_snapshot"]} for r in rows]
    bill.update({"status": "completed" if bill["bill_status"] == "posted" else bill["bill_status"],
                 "customer": bill["customer_name"], "total_inr": bill["grand_total"],
                 "completed_at": bill["bill_date"] if bill["bill_status"] == "posted" else None})
    return bill


@router.post("/bills/{bill_id}/complete", dependencies=[Depends(require_owner)])
def complete_sales_bill(bill_id: uuid.UUID, owner_approved: bool = Query(default=False), db: Session = Depends(get_db)):
    if not owner_approved:
        raise HTTPException(409, "owner approval is required before completing a bill")
    billing_service.complete_bill(db, bill_id, f"api-bill-complete:{bill_id}")
    return _sales_bill(db, bill_id)


@router.post("/bills/{bill_id}/cancel")
def cancel_sales_bill(bill_id: uuid.UUID, db: Session = Depends(get_db)):
    billing_service.cancel_draft(db, bill_id)
    return _sales_bill(db, bill_id)


@router.get("/purchases")
def list_purchase_bills(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    # Lines are included so the list matches the PurchaseBill shape the screens use.
    return _all(db, """SELECT b.*,COALESCE((SELECT jsonb_agg(to_jsonb(l) ORDER BY l.id) FROM purchase_bill_lines l
            WHERE l.shop_id=b.shop_id AND l.purchase_bill_id=b.id),'[]'::jsonb) AS lines
        FROM purchase_bills b WHERE b.shop_id=:shop ORDER BY b.bill_date DESC,b.id DESC LIMIT :limit""",
                shop=_shop(db), limit=limit)


@router.get("/purchases/{bill_id}")
def get_purchase_bill(bill_id: uuid.UUID, db: Session = Depends(get_db)):
    bill = _one(db, "SELECT * FROM purchase_bills WHERE shop_id=:shop AND id=:id", shop=_shop(db), id=bill_id)
    if not bill:
        raise HTTPException(404, "purchase bill not found")
    bill["lines"] = _all(db, "SELECT * FROM purchase_bill_lines WHERE shop_id=:shop AND purchase_bill_id=:id ORDER BY id",
                          shop=_shop(db), id=bill_id)
    return bill


@router.post("/purchases", status_code=201)
def create_purchase_bill(body: PurchaseIn, db: Session = Depends(get_db)):
    shop = _shop(db)
    if body.due_date and body.due_date < body.bill_date:
        raise HTTPException(422, "due date cannot be before bill date")
    if not _one(db, "SELECT id FROM suppliers WHERE shop_id=:shop AND id=:id AND status='active'", shop=shop, id=body.supplier_id):
        raise HTTPException(404, "active supplier not found")
    prepared = []
    subtotal = discount_total = tax_total = Decimal("0.00")
    for line in body.lines:
        product = _one(db, "SELECT id,name,brand,size_value,size_unit FROM products WHERE shop_id=:shop AND id=:id AND status='active'", shop=shop, id=line.product_id)
        if not product:
            raise HTTPException(404, "product not found")
        gross = (line.quantity * line.unit_cost).quantize(Decimal("0.01"))
        tax = purchasing_service.percent_tax(line.model_dump(), gross - line.discount, line.tax)
        total = gross - line.discount + tax
        if line.discount > gross or total < 0:
            raise HTTPException(422, "line discount cannot exceed subtotal")
        subtotal += gross
        discount_total += line.discount
        tax_total += tax
        prepared.append((product, line, tax, total, line.tax_percent))
    try:
        bill = _one(db, """INSERT INTO purchase_bills(shop_id,supplier_id,bill_number,bill_date,due_date,
            subtotal,discount_total,tax_total,grand_total,payment_terms_snapshot)
            VALUES(:shop,:supplier,:number,:bill_date,:due_date,:subtotal,:discount,:tax,:total,:terms) RETURNING *""",
            shop=shop, supplier=body.supplier_id, number=body.bill_number, bill_date=body.bill_date,
            due_date=body.due_date, subtotal=subtotal, discount=discount_total, tax=tax_total,
            total=subtotal-discount_total+tax_total, terms=body.payment_terms_snapshot)
        result_lines = []
        for product, line, tax, total, tax_rate in prepared:
            result_lines.append(_one(db, """INSERT INTO purchase_bill_lines(shop_id,purchase_bill_id,product_id,
                product_name_snapshot,brand_snapshot,description_snapshot,quantity,unit,unit_cost,discount,tax,tax_rate_snapshot,line_total)
                VALUES(:shop,:bill,:product,:product_name,:brand,:description,:quantity,:unit,:cost,:discount,:tax,:tax_rate,:total) RETURNING *""",
                shop=shop, bill=bill["id"], product=product["id"], product_name=product["name"],
                brand=product["brand"], description=line.description or _product_label(product),
                quantity=line.quantity, unit=line.unit, cost=line.unit_cost, discount=line.discount,
                tax=tax, tax_rate=tax_rate, total=total))
        _audit(db, "purchase_bill.drafted", "purchase_bill", bill["id"], "Created purchase bill draft", after=bill)
        db.commit()
        bill["lines"] = result_lines
        return bill
    except Exception:
        db.rollback()
        raise


@router.post("/purchases/{bill_id}/post", dependencies=[Depends(require_owner)])
def post_purchase_bill(bill_id: uuid.UUID, owner_approved: bool = Query(default=False),
                       payment_method: str | None = Query(default=None, min_length=1, max_length=40), db: Session = Depends(get_db)):
    if not owner_approved:
        raise HTTPException(409, "owner approval is required before posting a purchase")
    return purchasing_service.post(db, bill_id, payment_method=payment_method)


@router.post("/purchases/{bill_id}/cancel", dependencies=[Depends(require_owner)])
def cancel_purchase_bill(bill_id: uuid.UUID, owner_approved: bool = Query(default=False), db: Session = Depends(get_db)):
    if not owner_approved:
        raise HTTPException(409, "owner approval is required before cancelling a purchase")
    return purchasing_service.cancel_draft(db, bill_id)


@router.post("/sample-data", dependencies=[Depends(require_owner)])
@router.post("/settings/sample-store", dependencies=[Depends(require_owner)])
def load_sample_store(db: Session = Depends(get_db)):
    shop = _shop(db)
    prior = _one(db, "SELECT metadata FROM audit_events WHERE shop_id=:shop AND event_type='sample_store.loaded' ORDER BY created_at LIMIT 1", shop=shop)
    if prior:
        metadata = prior["metadata"]
        return {"status": "already_loaded", "loaded": True, "counts": metadata.get("counts", {}) , **metadata}
    counts = _one(db, """SELECT
        (SELECT count(*) FROM products WHERE shop_id=:shop) AS products,
        (SELECT count(*) FROM customers WHERE shop_id=:shop) AS customers,
        (SELECT count(*) FROM suppliers WHERE shop_id=:shop) AS suppliers,
        (SELECT count(*) FROM purchase_bills WHERE shop_id=:shop) AS purchases,
        (SELECT count(*) FROM sales_bills WHERE shop_id=:shop) AS sales,
        (SELECT count(*) FROM customer_requests WHERE shop_id=:shop) AS requests,
        (SELECT count(*) FROM import_jobs WHERE shop_id=:shop) AS imports""", shop=shop)
    if any(counts.values()):  # every person's shop starts empty, so only real data blocks the demo
        raise HTTPException(409, "Sample Store only loads into an empty shop; existing shop data was left unchanged")
    product_names = [
        "PVC Pipe", "Fan Belt A42", "Fan Belt A38", "GI Clamp", "CPVC Elbow 3/4 inch", "PVC Elbow 1 inch",
        "Truck Air Filter", "Engine Oil 15W-40", "Brake Lining", "Wheel Bearing", "Clutch Plate", "Oil Seal 40mm",
        "Hex Bolt M10", "Hex Nut M10", "Flat Washer M10", "Rubber Hose 1/2 inch", "Radiator Cap",
        "Fuel Filter", "Grease Tube", "Electrical Tape", "LED Headlamp 24V", "Fuse 10A", "Wiper Blade 20 inch",
        "U Bolt 3 inch", "Spring Bush", "Air Hose Connector", "Water Pump Gasket", "Timing Belt",
        "Hydraulic Oil 1L",
    ]
    supplier_names = ["Sri Murugan Spares", "Coimbatore Auto Supply", "Lakshmi Hardware"]
    customer_names = ["Murugan", "Senthil", "Ravi", "Karthik", "Arul"]
    try:
        suppliers_by_name = {}
        for i, name in enumerate(supplier_names, 1):
            suppliers_by_name[name] = _one(db, "INSERT INTO suppliers(shop_id,name,contact_person,phone,payment_terms) VALUES(:shop,:name,:contact,:phone,'Net 15 days') RETURNING id",
                shop=shop, name=name, contact=f"Supplier Contact {i}", phone=f"+91970000000{i}")["id"]
        customers_by_name = {}
        for i, name in enumerate(customer_names, 1):
            customers_by_name[name] = _one(db, "INSERT INTO customers(shop_id,name,phone,customer_type) VALUES(:shop,:name,:phone,'retail') RETURNING id",
                shop=shop, name=name, phone=f"+91978000000{i}")["id"]
        locations = _locations(db)
        history_products = []
        attention = {"PVC Pipe", "Fan Belt A42", "GI Clamp", "Truck Air Filter"}
        for i, name in enumerate(product_names):
            price = Decimal(80 + (i * 37) % 920)
            reorder = Decimal(3 if name in attention else 0)
            sample_brand = "Munshi Select" if i % 2 == 0 else "OEM"
            sample_identity = _product_identity_key(name, sample_brand, None, None, None, "pcs")
            product = _one(db, """INSERT INTO products(shop_id,name,brand,identity_key,base_unit,current_selling_price)
                VALUES(:shop,:name,:brand,:identity_key,'pcs',:price) RETURNING id""", shop=shop, name=name,
                brand=sample_brand, identity_key=sample_identity, price=price)
            _set_reorder_level(db, product["id"], reorder)
            alias = name.replace(" ", " ").casefold()
            db.execute(text("INSERT INTO product_aliases(shop_id,product_id,alias,normalized_alias,language) VALUES(:shop,:product,:alias,:normalized,'en')"),
                       {"shop": shop, "product": product["id"], "alias": alias, "normalized": " ".join(alias.split())})
            supplier_id = suppliers_by_name[supplier_names[i % len(supplier_names)]]
            history_products.append({"id": product["id"], "name": name, "price": price, "supplier": supplier_id})
            db.execute(text("""INSERT INTO supplier_products(shop_id,supplier_id,product_id,supplier_product_name,
                quoted_price,currency_code) VALUES(:shop,:supplier,:product,:name,:price,'INR')"""),
                {"shop": shop, "supplier": supplier_id, "product": product["id"], "name": name,
                 "price": (price * Decimal("0.55")).quantize(Decimal("0.01"))})
            showcase = Decimal(1 if i % 3 == 0 else 4)
            godown = Decimal(2 if i % 4 == 0 else 8)
            if name in attention:
                showcase, godown = Decimal(0 if name != "PVC Pipe" else 2), Decimal(3 if name == "PVC Pipe" else 0)
            for location_name, qty in (("showcase", showcase), ("godown", godown)):
                db.execute(text("INSERT INTO inventory_balances(shop_id,product_id,location_id,quantity) VALUES(:shop,:product,:location,:qty)"),
                           {"shop": shop, "product": product["id"], "location": locations[location_name], "qty": qty})
                if qty > 0:
                    db.execute(text("""INSERT INTO stock_batches(shop_id,product_id,supplier_id,received_quantity,remaining_quantity,unit,unit_cost_snapshot,location_id)
                        VALUES(:shop,:product,:supplier,:qty,:qty,'pcs',:cost,:location)"""),
                        {"shop": shop, "product": product["id"], "supplier": suppliers_by_name[supplier_names[i % len(supplier_names)]],
                         "qty": qty, "cost": price * Decimal("0.55"), "location": locations[location_name]})
                    db.execute(text("""INSERT INTO stock_movements(shop_id,product_id,to_location_id,movement_type,quantity,unit,source_type,reason)
                        VALUES(:shop,:product,:location,'opening',:qty,'pcs','sample_store','demo opening stock')"""),
                        {"shop": shop, "product": product["id"], "location": locations[location_name], "qty": qty})
        for customer_name, product_index, qty in (("Murugan", 1, 1), ("Senthil", 6, 2), ("Ravi", 4, 1)):
            _one(db, """INSERT INTO customer_requests(shop_id,customer_id,requested_product_text,resolved_product_id,quantity,unit,status)
                SELECT :shop,:customer,p.name,p.id,:qty,p.base_unit,'waiting' FROM products p
                WHERE p.shop_id=:shop AND p.name=:name RETURNING id""", shop=shop,
                customer=customers_by_name[customer_name], qty=Decimal(qty), name=product_names[product_index])
        history = add_sample_history(db, shop, history_products, customers_by_name, suppliers_by_name, locations)
        actual = _one(db, """SELECT
            (SELECT count(*) FROM products WHERE shop_id=:shop) AS items,
            (SELECT count(*) FROM product_aliases WHERE shop_id=:shop) AS aliases,
            (SELECT count(*) FROM customers WHERE shop_id=:shop) AS customers,
            (SELECT count(*) FROM suppliers WHERE shop_id=:shop) AS suppliers,
            (SELECT count(*) FROM customer_requests WHERE shop_id=:shop) AS requests""", shop=shop)
        actual.update(history)
        metadata = {"counts": actual, "products": actual["items"], "customers": actual["customers"],
                    "suppliers": actual["suppliers"], "requests": actual["requests"],
                    "showcase_and_godown_stock": True}
        db.execute(text("""INSERT INTO audit_events(shop_id,event_type,entity_type,entity_id,description,metadata)
            VALUES(:shop,'sample_store.loaded','sample_store',:shop,'Loaded demo sample records',CAST(:metadata AS jsonb))"""),
            {"shop": shop, "metadata": json.dumps(metadata)})
        db.commit()
        return {"status": "loaded", "loaded": True, **metadata}
    except Exception:
        db.rollback()
        raise


SHOP_PROFILE_FIELDS = ("phone", "address", "gstin", "owner_whatsapp", "default_reorder_level", "confirm_quantity_above")


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    row = _one(db, f"SELECT name AS shop_name,{','.join(SHOP_PROFILE_FIELDS)} FROM shops WHERE id=:shop", shop=_shop(db))
    return {**row, "language": "Tamil", "units": {}}


@router.get("/briefing")
def get_briefing(db: Session = Depends(get_db)):
    shop = _shop(db)
    sales = _all(db, """SELECT (b.bill_date AT TIME ZONE sh.timezone)::date AS day,
        COALESCE(sum(b.grand_total),0) AS amount FROM sales_bills b JOIN shops sh ON sh.id=b.shop_id
        WHERE b.shop_id=:shop AND b.bill_status='posted'
        AND (b.bill_date AT TIME ZONE sh.timezone)::date >= (now() AT TIME ZONE sh.timezone)::date-6
        GROUP BY (b.bill_date AT TIME ZONE sh.timezone)::date ORDER BY day""", shop=shop)
    by_date = {row["day"].isoformat(): float(row["amount"]) for row in sales}
    from datetime import timedelta
    today = _one(db, "SELECT (now() AT TIME ZONE timezone)::date AS today FROM shops WHERE id=:shop", shop=shop)["today"]
    total_today = by_date.get(today.isoformat(), 0)
    yesterday = by_date.get((today-timedelta(days=1)).isoformat(), 0)
    recent = _all(db, """SELECT b.id,b.grand_total AS total_inr,c.name AS customer,b.bill_date AS completed_at
        FROM sales_bills b LEFT JOIN customers c ON c.shop_id=b.shop_id AND c.id=b.customer_id
        WHERE b.shop_id=:shop AND b.bill_status='posted' ORDER BY b.bill_date DESC LIMIT 5""", shop=shop)
    activity = _all(db, """(SELECT 'bill' AS type,'Bill completed' AS description,b.bill_date AS created_at,
        b.grand_total AS total_inr,NULL::numeric AS qty,b.id AS bill_id,NULL::uuid AS item_id
        FROM sales_bills b WHERE b.shop_id=:shop AND b.bill_status='posted')
        UNION ALL
        (SELECT m.movement_type AS type,p.name || ' stock ' || m.movement_type AS description,m.created_at,
        NULL::numeric AS total_inr,m.quantity AS qty,NULL::uuid AS bill_id,m.product_id AS item_id
        FROM stock_movements m JOIN products p ON p.shop_id=m.shop_id AND p.id=m.product_id WHERE m.shop_id=:shop)
        ORDER BY created_at DESC LIMIT 8""", shop=shop)
    requests_rows = requests(db=db)
    attention = _inventory(db, attention=True)
    waiting = [r for r in requests_rows if r["status"] == "waiting"]
    callbacks = [r for r in requests_rows if r["status"] == "arrived"]
    known_value = lambda rows: float(sum((r["value_inr"] for r in rows if r["value_inr"] is not None), Decimal(0)))
    return {"reply_ta": f"{len(attention)} item stock check pannunga.",
        "reply_en": f"{len(attention)} items need stock attention.", "low_stock": attention,
        "turned_away": waiting,
        "turned_away_value_inr": known_value(waiting),
        "turned_away_unknown_count": sum(r["value_inr"] is None for r in waiting),
        "callbacks": callbacks,
        "reorder": _reorder_groups(db), "sales_today_inr": total_today,
        "sales_yesterday_inr": yesterday,
        "sales_change_percent": (round((total_today-yesterday)*100/yesterday, 1) if yesterday else None),
        "sales_last_7_days": [{"date": (today-timedelta(days=i)).isoformat(),
                                "sales_inr": by_date.get((today-timedelta(days=i)).isoformat(),0)} for i in reversed(range(7))],
        "recent_bills": recent, "recent_activity": activity}


def _reorder_groups(db: Session):
    rows = _all(db, """SELECT s.id AS supplier_id,s.name AS supplier,s.phone AS whatsapp,p.id AS item_id,p.name AS label,
        p.base_unit AS unit,GREATEST(2*COALESCE(rt.minimum_quantity,(SELECT default_reorder_level FROM shops WHERE id=p.shop_id))-COALESCE(sum(ib.quantity),0),0) AS qty
        FROM products p JOIN supplier_products sp ON sp.shop_id=p.shop_id AND sp.product_id=p.id
        JOIN suppliers s ON s.shop_id=sp.shop_id AND s.id=sp.supplier_id
        LEFT JOIN inventory_reorder_thresholds rt ON rt.shop_id=p.shop_id AND rt.product_id=p.id
        LEFT JOIN inventory_balances ib ON ib.shop_id=p.shop_id AND ib.product_id=p.id
        WHERE p.shop_id=:shop AND p.status='active' AND s.status='active'
        GROUP BY s.id,s.name,s.phone,p.id,p.name,p.base_unit,rt.minimum_quantity
        HAVING COALESCE(sum(ib.quantity),0)<=COALESCE(rt.minimum_quantity,(SELECT default_reorder_level FROM shops WHERE id=p.shop_id)) ORDER BY s.name,p.name""", shop=_shop(db))
    grouped = {}
    for row in rows:
        group = grouped.setdefault(str(row["supplier_id"]), {"supplier_id": row["supplier_id"], "supplier": row["supplier"],
            "whatsapp": row["whatsapp"] or "", "lines": []})
        group["lines"].append({"item_id": row["item_id"], "label": row["label"], "unit": row["unit"], "qty": row["qty"]})
    return list(grouped.values())


@router.get("/orders/{supplier_id}/draft")
def supplier_order_draft(supplier_id: uuid.UUID, db: Session = Depends(get_db)):
    supplier = _one(db, "SELECT * FROM suppliers WHERE shop_id=:shop AND id=:id", shop=_shop(db), id=supplier_id)
    if not supplier:
        raise HTTPException(404, "supplier not found")
    lines = next((x["lines"] for x in _reorder_groups(db) if x["supplier_id"] == supplier_id), [])
    text_body = "\n".join(f"{line['label']} - {line['qty']} {line['unit']}" for line in lines)
    import urllib.parse
    number = "".join(char for char in (supplier["phone"] or "") if char.isdigit())
    wa_link = f"https://wa.me/{number}?text={urllib.parse.quote(text_body)}" if number and text_body else None
    return {"supplier": supplier["name"], "text": text_body, "lines": lines, "wa_link": wa_link}


@router.get("/insights")
def get_insights(days: int = Query(default=7, ge=1, le=365), db: Session = Depends(get_db)):
    shop = _shop(db)
    counts = _one(db, """SELECT
        count(*) FILTER(WHERE r.status IN ('open','waiting','available','fulfilled')) AS total,
        count(*) FILTER(WHERE r.status='fulfilled') AS fulfilled,
        COALESCE(sum(r.quantity*p.current_selling_price) FILTER(WHERE r.status IN ('open','waiting')
            AND r.quantity IS NOT NULL AND p.current_selling_price IS NOT NULL),0) AS turned_value,
        count(*) FILTER(WHERE r.status IN ('open','waiting') AND
            (r.quantity IS NULL OR p.current_selling_price IS NULL)) AS turned_unknown,
        COALESCE(sum(r.quantity*p.current_selling_price) FILTER(WHERE r.status='fulfilled'
            AND r.quantity IS NOT NULL AND p.current_selling_price IS NOT NULL),0) AS callback_value
        FROM customer_requests r LEFT JOIN products p ON p.shop_id=r.shop_id AND p.id=r.resolved_product_id
        WHERE r.shop_id=:shop AND r.requested_at>=now()-(:days * interval '1 day')""", shop=shop, days=days)
    most = _all(db, """SELECT requested_product_text AS item,count(*) AS count FROM customer_requests
        WHERE shop_id=:shop AND status IN ('open','waiting','available','fulfilled')
          AND requested_at>=now()-(:days * interval '1 day') GROUP BY requested_product_text ORDER BY count DESC LIMIT 5""",
        shop=shop, days=days)
    shortages = _one(db, "SELECT count(*) AS count FROM stock_movements WHERE shop_id=:shop AND movement_type='adjustment' AND source_type='voice_shortage' AND created_at>=now()-(:days * interval '1 day')", shop=shop, days=days)["count"]
    deliveries = _one(db, "SELECT count(*) AS count FROM stock_movements WHERE shop_id=:shop AND movement_type='receipt' AND created_at>=now()-(:days * interval '1 day')", shop=shop, days=days)["count"]
    return {"days": days, "turned_away_count": counts["total"], "turned_away_value_inr": counts["turned_value"],
        "turned_away_unknown_count": counts["turned_unknown"], "called_back_count": counts["fulfilled"],
        "called_back_value_inr": counts["callback_value"], "most_asked": most, "shortages": shortages, "deliveries": deliveries}


@router.patch("/settings", dependencies=[Depends(require_owner)])
def update_settings(body: SettingsBody, db: Session = Depends(get_db)):
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        return get_settings(db)
    unsupported = {key for key in ("language", "units") if key in changes
                   and changes[key] not in (None, "Tamil" if key == "language" else {})}
    if unsupported:
        raise HTTPException(409, "Language and unit preferences are not stored by the current database schema")
    columns = {"name" if key == "shop_name" else key: value for key, value in changes.items() if key == "shop_name" or key in SHOP_PROFILE_FIELDS}
    if None in (columns.get("name", ""), columns.get("default_reorder_level", 0), columns.get("confirm_quantity_above", 1)):
        raise HTTPException(422, "Shop name and shop rules cannot be empty")
    if columns:
        db.execute(text(f"UPDATE shops SET {','.join(f'{key}=:{key}' for key in columns)},updated_at=now() WHERE id=:shop"),
                   {**columns, "shop": _shop(db)})
        _audit(db, "shop.settings_updated", "shop", _shop(db), "Updated shop settings: " + ", ".join(sorted(changes)),
               after=jsonable_encoder(columns))
    db.commit()
    return get_settings(db)


@router.post("/data/imports/{module}/preview", dependencies=[Depends(require_owner)])
async def preview_import(module: str, request: Request, file_name: str = Query(default="upload.csv", max_length=255),
                        db: Session = Depends(get_db)):
    if module not in ("products", "customers", "suppliers"):
        raise HTTPException(422, "imports support products, customers and suppliers")
    payload = await request.body()
    if not payload or len(payload) > 10_000_000:
        raise HTTPException(422, "file must be between 1 byte and 10 MB")
    try:
        if file_name.lower().endswith((".xlsx", ".xlsm")):
            from openpyxl import load_workbook
            workbook = load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
            values = workbook.active.iter_rows(values_only=True)
            headers = [str(value).strip() if value is not None else "" for value in next(values, ())]
            records = [dict(zip(headers, row)) for row in values]
            workbook.close()
        else:
            records = list(csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))))
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(422, "file must be valid UTF-8 CSV or XLSX") from exc
    if len(records) > 5000:
        raise HTTPException(422, "imports are limited to 5000 rows")
    headers = set(records[0]) if records else set()
    required = {"name", "base_unit", "brand"} if module == "products" else {"name"}
    if not required.issubset(headers):
        raise HTTPException(422, f"missing required columns: {', '.join(sorted(required-headers))}")
    table = {"products": "products", "customers": "customers", "suppliers": "suppliers"}[module]
    rows = []
    seen_names: set[str] = set()
    seen_product_identities: set[str] = set()
    for index, raw in enumerate(records, 2):
        normalized = {str(k).strip(): (str(v).strip() if v is not None and str(v).strip() else None) for k, v in raw.items() if k}
        errors = []
        name = normalized.get("name")
        if not name:
            errors.append("name is required")
        elif module == "products":
            brand = (normalized.get("brand") or "").strip()
            if not brand:
                errors.append("brand is required")
            else:
                try:
                    size_value = Decimal(normalized["size_value"]) if normalized.get("size_value") else None
                    identity_key = _product_identity_key(name, brand, size_value,
                        normalized.get("size_unit"), normalized.get("variant"), normalized.get("base_unit") or "pcs")
                    if identity_key in seen_product_identities:
                        errors.append("duplicate product identity in this upload")
                    else:
                        seen_product_identities.add(identity_key)
                        try:
                            _assert_product_identity_available(db, name=name, brand=brand,
                                size_value=size_value, size_unit=normalized.get("size_unit"),
                                variant=normalized.get("variant"), base_unit=normalized.get("base_unit") or "pcs")
                        except HTTPException as exc:
                            errors.append(str(exc.detail))
                except Exception:
                    errors.append("size_value must be numeric")
        else:
            normalized_name = name.casefold()
            if normalized_name in seen_names or _one(db, f"SELECT id FROM {table} WHERE shop_id=:shop AND lower(name)=lower(:name) LIMIT 1", shop=_shop(db), name=name):
                errors.append("name already exists")
            seen_names.add(normalized_name)
        if module == "products" and normalized.get("current_selling_price"):
            try:
                if Decimal(normalized["current_selling_price"]) < 0:
                    errors.append("price cannot be negative")
            except Exception:
                errors.append("price must be numeric")
        if module == "products" and normalized.get("opening_stock"):
            try:
                if not 0 <= Decimal(normalized["opening_stock"]) <= 1_000_000:
                    errors.append("opening_stock must be between 0 and 1,000,000")
            except Exception:
                errors.append("opening_stock must be a number")
        if module == "products" and normalized.get("tax_rate"):
            try:
                if not 0 <= Decimal(normalized["tax_rate"]) <= 100:
                    errors.append("tax_rate must be a percent from 0 to 100")
            except Exception:
                errors.append("tax_rate must be numeric")
        rows.append((index, raw, normalized, errors))
    status = "ready" if rows and not any(errors for _, _, _, errors in rows) else "invalid"
    counts = {"total": len(rows), "valid": sum(not e for _, _, _, e in rows), "invalid": sum(bool(e) for _, _, _, e in rows)}
    job = _one(db, """INSERT INTO import_jobs(shop_id,module,file_name,format,contract_version,status,row_counts)
        VALUES(:shop,:module,:file,:format,'munshi-ddl-v2',:status,CAST(:counts AS jsonb)) RETURNING *""",
        shop=_shop(db), module=module, file=file_name,
        format="xlsx" if file_name.lower().endswith((".xlsx", ".xlsm")) else "csv", status=status, counts=json.dumps(counts))
    for number, raw, normalized, errors in rows:
        db.execute(text("""INSERT INTO import_rows(shop_id,import_job_id,row_number,raw_data,normalized_data,validation_status,errors)
            VALUES(:shop,:job,:number,CAST(:raw AS jsonb),CAST(:normalized AS jsonb),:status,CAST(:errors AS jsonb))"""),
            {"shop": _shop(db), "job": job["id"], "number": number, "raw": json.dumps(raw, default=str),
             "normalized": json.dumps(normalized), "status": "invalid" if errors else "valid",
             "errors": json.dumps({"messages": errors}) if errors else "null"})
    db.commit()
    return {"id": job["id"], "module": module, "contract_version": job["contract_version"],
            "status": status, "counts": counts,
            "rows": [{"row_number": n, "data": values, "status": "invalid" if errors else "valid",
                      "errors": errors} for n, _, values, errors in rows]}


@router.post("/data/imports/{job_id}/commit", dependencies=[Depends(require_owner)])
def commit_import(job_id: uuid.UUID, db: Session = Depends(get_db)):
    shop = _shop(db)
    job = _one(db, "SELECT * FROM import_jobs WHERE shop_id=:shop AND id=:id FOR UPDATE", shop=shop, id=job_id)
    if not job:
        raise HTTPException(404, "import job not found")
    if job["status"] == "committed":
        return {"id": job_id, "status": "committed", "counts": job["row_counts"]}
    if job["status"] != "ready":
        raise HTTPException(409, "import preview must be valid before commit")
    rows = _all(db, "SELECT * FROM import_rows WHERE shop_id=:shop AND import_job_id=:job ORDER BY row_number FOR UPDATE", shop=shop, job=job_id)
    try:
        for row in rows:
            values = row["normalized_data"]
            module = job["module"]
            if module == "products":
                aliases = [a.strip() for a in (values.get("aliases") or "").split("|") if a.strip()]
                imported = ProductIn(name=values["name"], brand=values["brand"],
                    base_unit=values.get("base_unit") or "pcs", product_code=values.get("product_code"),
                    size_value=Decimal(values["size_value"]) if values.get("size_value") else None,
                    size_unit=values.get("size_unit"), variant=values.get("variant"),
                    description=values.get("description"),
                    current_selling_price=Decimal(values["current_selling_price"]) if values.get("current_selling_price") else None,
                    tax_rate=Decimal(values["tax_rate"]) if values.get("tax_rate") else None,
                    reorder_level=Decimal(values.get("reorder_level") or 0), aliases=aliases)
                entity = _create_product(imported, db, commit=False)
                opening = Decimal(values["opening_stock"]) if values.get("opening_stock") else Decimal(0)
                if opening > 0:  # into the showcase, because bills take stock from there
                    _receive_stock(entity["id"], opening, "showcase", db, commit=False,
                                   idempotency_key=f"import:{job_id}:{row['row_number']}")
            else:
                if _one(db, f"SELECT id FROM {module} WHERE shop_id=:shop AND lower(name)=lower(:name) LIMIT 1", shop=shop, name=values["name"]):
                    raise HTTPException(409, f"row {row['row_number']}: name now exists; create a new preview")
                entity = _one(db, f"INSERT INTO {module}(shop_id,name,phone,email,address) VALUES(:shop,:name,:phone,:email,:address) RETURNING id",
                    shop=shop, name=values["name"], phone=values.get("phone"), email=values.get("email"), address=values.get("address"))
            db.execute(text("""UPDATE import_rows SET validation_status='committed',committed_entity_type=:type,
                committed_entity_id=:id WHERE shop_id=:shop AND id=:row"""),
                {"type": module[:-1], "id": entity["id"], "shop": shop, "row": row["id"]})
        counts = {**(job["row_counts"] or {}), "committed": len(rows)}
        db.execute(text("UPDATE import_jobs SET status='committed',committed_at=now(),row_counts=CAST(:counts AS jsonb) WHERE shop_id=:shop AND id=:id"),
                   {"counts": json.dumps(counts), "shop": shop, "id": job_id})
        _audit(db, "import.committed", "import_job", job_id, f"Committed {len(rows)} imported {job['module']}", after=counts)
        db.commit()
        return {"id": job_id, "status": "committed", "counts": counts}
    except Exception:
        db.rollback()
        raise


def _contact_export(db: Session, module: str):
    fields = {"products": ("name", "base_unit", "brand", "product_code", "size_value", "size_unit", "variant", "description", "current_selling_price", "tax_rate", "reorder_level", "aliases"),
              "customers": ("name", "phone", "email", "address", "customer_type", "notes"),
              "suppliers": ("name", "contact_person", "phone", "email", "address", "payment_terms", "notes")}[module]
    selected = tuple(field for field in fields if field != "aliases")
    if module == "products":
        selected = ("id", *selected)
    if module == "products":
        columns = ",".join(f"p.{field}" for field in selected if field != "reorder_level")
        rows = _all(db, f"SELECT {columns},COALESCE(rt.minimum_quantity,0) AS reorder_level FROM products p "
                    "LEFT JOIN inventory_reorder_thresholds rt ON rt.shop_id=p.shop_id AND rt.product_id=p.id "
                    "WHERE p.shop_id=:shop ORDER BY p.name", shop=_shop(db))
    else:
        rows = _all(db, f"SELECT {','.join(selected)} FROM {module} WHERE shop_id=:shop ORDER BY name", shop=_shop(db))
    if module == "products":
        for row in rows:
            aliases = _all(db, "SELECT alias FROM product_aliases WHERE shop_id=:shop AND product_id=:id ORDER BY alias",
                           shop=_shop(db), id=row["id"])
            row["aliases"] = "|".join(alias["alias"] for alias in aliases)
    return fields, rows


# Read-only exports of shop records; each query is filtered by shop.
REPORT_EXPORTS = {
    "inventory": ("""SELECT p.name,p.brand,p.product_code,p.base_unit,COALESCE(sc.quantity,0) AS showcase,
        COALESCE(gd.quantity,0) AS godown,COALESCE(sc.quantity,0)+COALESCE(gd.quantity,0) AS total,
        COALESCE(rt.minimum_quantity,(SELECT default_reorder_level FROM shops WHERE id=p.shop_id)) AS reorder_level,p.current_selling_price,p.tax_rate
        FROM products p
        LEFT JOIN inventory_balances sc ON sc.shop_id=p.shop_id AND sc.product_id=p.id
          AND sc.location_id=(SELECT id FROM stock_locations WHERE shop_id=p.shop_id AND name='Showcase')
        LEFT JOIN inventory_balances gd ON gd.shop_id=p.shop_id AND gd.product_id=p.id
          AND gd.location_id=(SELECT id FROM stock_locations WHERE shop_id=p.shop_id AND name='Godown')
        LEFT JOIN inventory_reorder_thresholds rt ON rt.shop_id=p.shop_id AND rt.product_id=p.id
        WHERE p.shop_id=:shop AND p.status='active' ORDER BY p.name"""),
    "lots": ("""SELECT p.name AS product,p.brand AS brand,b.id AS internal_lot_id,l.name AS location,s.name AS supplier,
        b.received_at,b.received_quantity,b.remaining_quantity,b.unit,b.unit_cost_snapshot AS unit_cost,b.expiry_date
        FROM stock_batches b JOIN products p ON p.shop_id=b.shop_id AND p.id=b.product_id
        JOIN stock_locations l ON l.shop_id=b.shop_id AND l.id=b.location_id
        LEFT JOIN suppliers s ON s.shop_id=b.shop_id AND s.id=b.supplier_id
        WHERE b.shop_id=:shop ORDER BY p.name,b.received_at"""),
    "sales": ("""SELECT b.bill_number,b.bill_date,COALESCE(c.name,'Walk-in') AS customer,b.bill_type,b.bill_status,
        b.payment_status,b.subtotal,b.tax_total,b.grand_total
        FROM sales_bills b LEFT JOIN customers c ON c.shop_id=b.shop_id AND c.id=b.customer_id
        WHERE b.shop_id=:shop ORDER BY b.bill_date DESC"""),
    "purchases": ("""SELECT b.bill_number,b.bill_date,s.name AS supplier,b.status,b.subtotal,b.tax_total,b.grand_total,b.due_date
        FROM purchase_bills b JOIN suppliers s ON s.shop_id=b.shop_id AND s.id=b.supplier_id
        WHERE b.shop_id=:shop ORDER BY b.bill_date DESC"""),
    "payments": ("""SELECT p.paid_at,p.counterparty_type,COALESCE(c.name,s.name) AS party,p.direction,p.amount,p.method,
        p.reference,p.status FROM payments p
        LEFT JOIN customers c ON c.shop_id=p.shop_id AND c.id=p.customer_id
        LEFT JOIN suppliers s ON s.shop_id=p.shop_id AND s.id=p.supplier_id
        WHERE p.shop_id=:shop ORDER BY p.paid_at DESC"""),
    "requests": ("""SELECT r.requested_at,COALESCE(c.name,'Unknown') AS customer,r.requested_product_text AS item,
        r.quantity,r.unit,r.status,r.fulfilled_at FROM customer_requests r
        LEFT JOIN customers c ON c.shop_id=r.shop_id AND c.id=r.customer_id
        WHERE r.shop_id=:shop ORDER BY r.requested_at DESC"""),
}


@router.get("/data/exports/{module}", dependencies=[Depends(require_owner)])
def export_data(module: str, format: str = Query(default="csv", pattern="^(csv|xlsx)$"), db: Session = Depends(get_db)):
    def table(name):
        if name in REPORT_EXPORTS:
            return (tuple(db.execute(text(REPORT_EXPORTS[name] + " LIMIT 0"), {"shop": _shop(db)}).keys()),
                    _all(db, REPORT_EXPORTS[name], shop=_shop(db)))
        if name in ("products", "customers", "suppliers"):
            return _contact_export(db, name)
        raise HTTPException(422, "unknown export")
    # "all": every export above as one Excel file, one sheet each (Settings > Your data).
    if module == "all" and format != "xlsx":
        raise HTTPException(422, "The full backup is an Excel file; use format=xlsx")
    sheets = {name: table(name) for name in (["products", "customers", "suppliers", *REPORT_EXPORTS] if module == "all" else [module])}
    fields, rows = sheets[module] if module != "all" else (tuple(sheets), [row for _, part in sheets.values() for row in part])
    if format == "csv":
        out = io.StringIO(newline="")
        writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\r\n")
        writer.writeheader()
        writer.writerows({field: row.get(field) for field in fields} for row in rows)
        content = out.getvalue().encode("utf-8-sig")
    if format == "xlsx":
        from openpyxl import Workbook
        workbook = Workbook(write_only=True)
        for name, (sheet_fields, sheet_rows) in sheets.items():
            sheet = workbook.create_sheet(name)
            sheet.append(list(sheet_fields))
            for row in sheet_rows:
                # Excel cannot store time zones or UUIDs; write local times and text ids.
                sheet.append([value.astimezone(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None) if isinstance(value, datetime) else
                              str(value) if isinstance(value, uuid.UUID) else value
                              for value in (row[field] for field in sheet_fields)])
        buffer = io.BytesIO()
        workbook.save(buffer)
        content = buffer.getvalue()
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        extension = "xlsx"
    else:
        media, extension = "text/csv; charset=utf-8", "csv"
    export = _one(db, "INSERT INTO export_jobs(shop_id,module,format,status,visible_columns,completed_at) VALUES(:shop,:module,:format,'completed',CAST(:columns AS jsonb),now()) RETURNING id",
                  shop=_shop(db), module=module, format=format, columns=json.dumps(fields))
    _audit(db, "export.completed", "export_job", export["id"], f"Exported {module} as {format}", after={"rows": len(rows)})
    db.commit()
    return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{module}.{extension}"'})
