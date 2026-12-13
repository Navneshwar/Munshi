import base64
import json
import logging
import os
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import actions, briefing, management, parser_llm, replies, sample_data
from . import auth
from .db import engine, get_db
from .models import Item
from .modules.catalogue.routes import router as catalogue_router
from .modules.purchasing.routes import router as purchasing_router
from .modules.imports_exports.routes import router as data_router
from .modules.suppliers.routes import router as supplier_catalogue_router
from .modules.payments.routes import router as payments_router
from .modules.credit.routes import router as credit_router
from .modules.reminders.routes import router as reminders_router
from .modules.audit.routes import router as audit_router
from .modules.product_intelligence.routes import router as product_intelligence_router
from .modules.analytics.routes import router as analytics_router
from .modules.finance.routes import router as finance_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")  # shows the "munshi" sentence log

app = FastAPI(title="Munshi API", **({"docs_url": None, "redoc_url": None, "openapi_url": None} if auth.enabled() else {}))
api = APIRouter(prefix="/api")


@app.exception_handler(actions.NotFound)
def _not_found(_, exc):
    return JSONResponse({"detail": str(exc)}, status_code=404)


@app.exception_handler(actions.Conflict)
def _conflict(_, exc):
    return JSONResponse({"detail": str(exc)}, status_code=409)


@app.exception_handler(ValueError)
def _bad_value(_, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


class InterpretIn(BaseModel):
    text: str = Field(max_length=500)
    item_id: int | None = None  # set when the owner taps a candidate after "Edhu?"
    alternatives: list[Annotated[str, Field(max_length=500)]] = Field(default=[], max_length=5)  # Chrome's other guesses


class ConfirmIn(BaseModel):
    proposal_id: int
    idempotency_key: str = Field(min_length=1, max_length=100)


class CancelIn(BaseModel):
    proposal_id: int


class ReceiveIn(BaseModel):
    item_id: int
    qty: int = Field(gt=0)
    location: Literal["showcase", "godown"] = "godown"


class ItemCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    size: str | None = Field(default=None, max_length=100)
    unit: str = Field(default="pcs", min_length=1, max_length=40)
    brand: str | None = Field(default=None, max_length=100)
    price_inr: int | None = Field(default=None, ge=0)
    reorder_level: int = Field(default=0, ge=0)
    supplier_id: int | None = None
    aliases: list[str] = Field(default_factory=list, max_length=30)
    showcase: int = Field(default=0, ge=0)
    godown: int = Field(default=0, ge=0)


class ItemUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    size: str | None = Field(default=None, max_length=100)
    unit: str | None = Field(default=None, min_length=1, max_length=40)
    brand: str | None = Field(default=None, max_length=100)
    price_inr: int | None = Field(default=None, ge=0)
    reorder_level: int | None = Field(default=None, ge=0)
    supplier_id: int | None = None
    aliases: list[str] | None = Field(default=None, max_length=30)


class TransferIn(BaseModel):
    item_id: int
    qty: int = Field(gt=0)
    from_location: Literal["showcase", "godown"] = Field(alias="from")
    to_location: Literal["showcase", "godown"] = Field(alias="to")


class RequestCreateIn(BaseModel):
    customer_id: int | None = None
    item_id: int | None = None
    item_text: str | None = Field(default=None, max_length=200)
    count: int = Field(default=1, gt=0)


class RequestStatusIn(BaseModel):
    status: Literal["arrived", "called"]


class CustomerCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=320)
    address: str | None = Field(default=None, max_length=500)
    customer_type: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=2000)


class CustomerUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=320)
    address: str | None = Field(default=None, max_length=500)
    customer_type: str | None = Field(default=None, max_length=40)
    status: Literal["active", "inactive"] | None = None
    notes: str | None = Field(default=None, max_length=2000)


class SupplierCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    whatsapp: str = Field(default="", max_length=40)
    contact_person: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=320)
    address: str | None = Field(default=None, max_length=500)
    payment_terms: str | None = Field(default=None, max_length=500)
    credit_period_days: int | None = Field(default=None, ge=0)
    credit_limit: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=2000)


class SupplierUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    whatsapp: str | None = Field(default=None, max_length=40)
    contact_person: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=320)
    address: str | None = Field(default=None, max_length=500)
    payment_terms: str | None = Field(default=None, max_length=500)
    credit_period_days: int | None = Field(default=None, ge=0)
    credit_limit: float | None = Field(default=None, ge=0)
    status: Literal["active", "inactive"] | None = None
    notes: str | None = Field(default=None, max_length=2000)


class SettingsUpdateIn(BaseModel):
    shop_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=500)
    language: str | None = Field(default=None, max_length=40)
    units: dict[str, str] | None = None


class BillLineIn(BaseModel):
    item_id: int
    qty: int = Field(gt=0)


class BillCreateIn(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=100)
    customer_id: int | None = None
    lines: list[BillLineIn] = Field(min_length=1, max_length=100)


def _keys() -> dict:
    stt_provider = os.environ.get("VOICE_STT_PROVIDER", "sarvam").strip().lower()
    stt_keys = {"groq": "GROQ_API_KEY", "sarvam": "SARVAM_API_KEY",
                "openai": "OPENAI_API_KEY", "elevenlabs": "ELEVENLABS_API_KEY"}
    return {"openai": bool(os.environ.get("OPENAI_API_KEY")), "groq": bool(os.environ.get("GROQ_API_KEY")),
            "gemini": bool(os.environ.get("GEMINI_API_KEY")),
            "elevenlabs": bool(os.environ.get("ELEVENLABS_API_KEY")),
            "sarvam": bool(os.environ.get("SARVAM_API_KEY")),
            "krisp": bool(os.environ.get("KRISP_API_KEY")),
            "voice_stt_provider": stt_provider,
            "voice_stt_ready": bool(os.environ.get(stt_keys.get(stt_provider, ""))),
            "voice_tts_ready": bool(os.environ.get("SARVAM_API_KEY")),
            "local_ai": parser_llm.local_model_ready(), "google_tts": bool(os.environ.get("GOOGLE_TTS_API_KEY"))}


@api.get("/health")
def health():
    return {"ok": True, "keys": _keys()}


@api.post("/interpret")
def interpret(body: InterpretIn, db: Session = Depends(get_db)):
    return actions.interpret(db, body.text, body.item_id, body.alternatives)


@api.post("/confirm")
def confirm(body: ConfirmIn, db: Session = Depends(get_db)):
    return actions.confirm(db, body.proposal_id, body.idempotency_key)


@api.post("/cancel")
def cancel(body: CancelIn, db: Session = Depends(get_db)):
    return actions.cancel(db, body.proposal_id)


@api.post("/requests/{request_id}/undo")
def undo(request_id: int, db: Session = Depends(get_db)):
    return actions.undo_request(db, request_id)


@api.post("/requests/{request_id}/called")
def called(request_id: int, db: Session = Depends(get_db)):
    return actions.mark_called(db, request_id)


@api.get("/requests")
def requests(status: str | None = None, q: str = "", db: Session = Depends(get_db)):
    if not q and status is None:
        return actions.list_requests(db)
    return management.request_list(db, status, q)


@api.post("/requests")
def create_request(body: RequestCreateIn, db: Session = Depends(get_db)):
    return management.create_request(db, body.model_dump())


@api.get("/requests/{request_id}")
def request_detail(request_id: int, db: Session = Depends(get_db)):
    return management.request_detail(db, request_id)


@api.patch("/requests/{request_id}/status")
def request_status(request_id: int, body: RequestStatusIn, db: Session = Depends(get_db)):
    return management.update_request_status(db, request_id, body.status)


@api.get("/items")
def items(q: str = "", db: Session = Depends(get_db)):
    return actions.search_items(db, q)


@api.post("/items")
def create_item(body: ItemCreateIn, db: Session = Depends(get_db)):
    return management.create_item(db, body.model_dump())


@api.get("/items/{item_id}")
def item_detail(item_id: int, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if item is None:
        raise actions.NotFound("item not found")
    return management.item_view(db, item)


@api.patch("/items/{item_id}")
def update_item(item_id: int, body: ItemUpdateIn, db: Session = Depends(get_db)):
    return management.update_item(db, item_id, body.model_dump(exclude_unset=True))


@api.get("/inventory")
def inventory(q: str = "", db: Session = Depends(get_db)):
    return management.inventory_rows(db, q)


@api.get("/inventory/attention")
def inventory_attention(db: Session = Depends(get_db)):
    return management.inventory_rows(db, attention=True)


@api.get("/inventory/movements")
def inventory_movements(item_id: int | None = None, limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    return management.movement_history(db, item_id, limit)


@api.post("/inventory/transfers")
def transfer(body: TransferIn, db: Session = Depends(get_db)):
    if body.from_location == body.to_location:
        raise ValueError("from and to locations must differ")
    item = db.get(Item, body.item_id)
    if item is None:
        raise actions.NotFound("item not found")
    result = actions._propose_move(db, item, body.qty, body.from_location, body.to_location)
    if "proposal" in result:
        result["confirmation_required"] = True
    return result


@api.get("/customers")
def customers(q: str = "", db: Session = Depends(get_db)):
    if not q:
        return briefing.customer_directory(db)
    return management.list_contacts(db, "customer", q)


@api.post("/customers")
def create_customer(body: CustomerCreateIn, db: Session = Depends(get_db)):
    return management.create_contact(db, "customer", body.model_dump())


@api.get("/customers/{customer_id}")
def customer_detail(customer_id: int, db: Session = Depends(get_db)):
    return management.get_contact(db, "customer", customer_id)


@api.patch("/customers/{customer_id}")
def update_customer(customer_id: int, body: CustomerUpdateIn, db: Session = Depends(get_db)):
    return management.update_contact(db, "customer", customer_id, body.model_dump(exclude_unset=True))


@api.delete("/customers/{customer_id}")
def delete_customer(customer_id: int, db: Session = Depends(get_db)):
    return management.delete_contact(db, "customer", customer_id)


@api.get("/suppliers")
def suppliers(q: str = "", db: Session = Depends(get_db)):
    if not q:
        return briefing.supplier_directory(db)
    return management.list_contacts(db, "supplier", q)


@api.post("/suppliers")
def create_supplier(body: SupplierCreateIn, db: Session = Depends(get_db)):
    return management.create_contact(db, "supplier", body.model_dump())


@api.get("/suppliers/{supplier_id}")
def supplier_detail(supplier_id: int, db: Session = Depends(get_db)):
    return management.get_contact(db, "supplier", supplier_id)


@api.patch("/suppliers/{supplier_id}")
def update_supplier(supplier_id: int, body: SupplierUpdateIn, db: Session = Depends(get_db)):
    return management.update_contact(db, "supplier", supplier_id, body.model_dump(exclude_unset=True))


@api.delete("/suppliers/{supplier_id}")
def delete_supplier(supplier_id: int, db: Session = Depends(get_db)):
    return management.delete_contact(db, "supplier", supplier_id)


@api.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    return management.get_settings(db)


@api.patch("/settings")
def update_settings(body: SettingsUpdateIn, db: Session = Depends(get_db)):
    return management.update_settings(db, body.model_dump(exclude_unset=True))


@api.get("/bills")
def bills(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    return management.list_bills(db, limit)


@api.post("/bills")
def create_bill(body: BillCreateIn, db: Session = Depends(get_db)):
    return management.create_bill(db, body.model_dump())


@api.get("/bills/{bill_id}")
def bill_detail(bill_id: int, db: Session = Depends(get_db)):
    return management.get_bill(db, bill_id)


@api.post("/bills/{bill_id}/complete")
def complete_bill(bill_id: int, db: Session = Depends(get_db)):
    return management.complete_bill(db, bill_id)


@api.get("/insights")
def get_insights(days: int = Query(default=7, ge=1, le=365), db: Session = Depends(get_db)):
    return briefing.insights(db, days)


@api.get("/briefing")
def get_briefing(db: Session = Depends(get_db)):
    return briefing.get_briefing(db)


@api.get("/orders/{supplier_id}/draft")
def order_draft(supplier_id: int, db: Session = Depends(get_db)):
    draft = briefing.order_draft(db, supplier_id)
    if draft is None:
        raise HTTPException(404, "supplier not found")
    return draft


@api.post("/receive")
def receive(body: ReceiveIn, db: Session = Depends(get_db)):
    return actions.receive(db, body.item_id, body.qty, body.location)


@api.post("/sample-data")
def load_sample(db: Session = Depends(get_db)):
    return sample_data.load(db)


def stt_vocabulary(db) -> list[str]:
    """This shop's words for the speech service to listen for (Sarvam keyterms: at most 50, 64 chars each):
    the products sold most in the last 30 days, then customers and suppliers. Empty on any problem."""
    try:
        if engine.dialect.name != "postgresql" or not hasattr(db, "execute"):
            return []
        from .postgres_api import _all, _shop
        shop = _shop(db)
        products = _all(db, """SELECT p.name FROM products p
            LEFT JOIN sales_bill_lines l ON l.shop_id=p.shop_id AND l.product_id=p.id
            LEFT JOIN sales_bills b ON b.shop_id=l.shop_id AND b.id=l.sales_bill_id
                 AND b.bill_status='posted' AND b.bill_date > now() - interval '30 days'
            WHERE p.shop_id=:shop AND p.status='active'
            GROUP BY p.id,p.name ORDER BY count(b.id) DESC, p.name LIMIT 40""", shop=shop)
        people = _all(db, """(SELECT name FROM customers WHERE shop_id=:shop AND status='active' ORDER BY name LIMIT 5)
            UNION ALL (SELECT name FROM suppliers WHERE shop_id=:shop AND status='active' ORDER BY name LIMIT 5)""", shop=shop)
        db.rollback()
        terms = [str(row["name"]).strip()[:64] for row in [*products, *people] if str(row["name"]).strip()]
        return list(dict.fromkeys(terms))[:50]
    except Exception:  # vocabulary only improves recognition; never block a recording over it
        logging.warning("speech vocabulary unavailable")
        try:
            db.rollback()
        except Exception:
            pass
        return []


@api.post("/stt")
async def stt(request: Request, db: Session = Depends(get_db)):
    """Transcribe a short raw audio clip through the configured server ASR provider,
    biased toward this shop's product, customer and supplier names."""
    audio = await request.body()
    if not audio or len(audio) > 10_000_000:
        raise HTTPException(422, "audio must be between 1 byte and 10 MB")
    content_type = request.headers.get("content-type", "audio/webm").split(";", 1)[0]
    extension = {"audio/mp4": "mp4", "audio/mpeg": "mp3", "audio/wav": "wav", "audio/ogg": "ogg"}.get(content_type, "webm")
    file = (f"voice.{extension}", audio, content_type)
    provider = os.environ.get("VOICE_STT_PROVIDER", "sarvam").strip().lower()
    terms = stt_vocabulary(db)
    if provider == "sarvam":
        key = os.environ.get("SARVAM_API_KEY")
        if not key:
            return JSONResponse({"detail": "Sarvam transcription is selected, but SARVAM_API_KEY is not configured."}, status_code=501)
        url = "https://api.sarvam.ai/speech-to-text"
        headers = {"api-subscription-key": key}
        data = {"model": "saaras:v4", "mode": "codemix"}
        if terms:
            data["keyterms"] = json.dumps(terms, ensure_ascii=False)
        field = "transcript"
    elif provider == "elevenlabs":
        key = os.environ.get("ELEVENLABS_API_KEY")
        if not key:
            return JSONResponse({"detail": "ElevenLabs transcription is not configured. Use browser speech or type instead."}, status_code=501)
        url = "https://api.elevenlabs.io/v1/speech-to-text"
        headers = {"xi-api-key": key}
        data = {"model_id": os.environ.get("ELEVENLABS_STT_MODEL", "scribe_v3"), "tag_audio_events": "false", "timestamps_granularity": "none"}
        field = "text"
    elif provider == "groq":
        key = os.environ.get("GROQ_API_KEY")
        if not key:
            return JSONResponse({"detail": "Groq transcription is not configured. Use browser speech or type instead."}, status_code=501)
        url = "https://api.groq.com/openai/v1/audio/transcriptions"
        headers = {"Authorization": f"Bearer {key}"}
        data = {"model": os.environ.get("GROQ_STT_MODEL", "whisper-large-v3-turbo"),
                "response_format": "json", "temperature": "0"}
        if terms:  # Whisper's prompt: words it should expect
            data["prompt"] = ", ".join(terms)[:800]
        # Forcing "ta" garbles mostly-English Tanglish; let Whisper detect unless the client names a language.
        if request.headers.get("x-voice-language"):
            data["language"] = request.headers["x-voice-language"].split("-", 1)[0].lower()
        field = "text"
    elif provider == "openai":
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            return JSONResponse({"detail": "OpenAI transcription is selected, but OPENAI_API_KEY is not configured."}, status_code=501)
        url = "https://api.openai.com/v1/audio/transcriptions"
        headers = {"Authorization": f"Bearer {key}"}
        data = {"model": "whisper-1"}
        field = "text"
    else:
        raise HTTPException(503, "Unknown VOICE_STT_PROVIDER. Choose groq, elevenlabs, sarvam, or openai.")
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(url, headers=headers, data=data, files={"file": file})
            r.raise_for_status()
            result = r.json().get(field, "")
            return {"text": result.strip() if isinstance(result, str) else ""}
    except httpx.HTTPError:
        logging.warning("speech-to-text provider request failed (%s)", provider)
        raise HTTPException(502, "Speech transcription failed. Try again or use Type instead.")


class TtsIn(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    language: str = Field(default="ta-IN", pattern=r"^[a-z]{2}-IN$")
    pace: float | None = Field(default=None, ge=0.5, le=2.0)  # reply speed chosen in Settings


@api.post("/tts")
async def tts(body: TtsIn):
    """Speak a reply with Sarvam (natural Tamil on any device). No key or a provider error: 501/502,
    and the app falls back to the browser's own voice."""
    key = os.environ.get("SARVAM_API_KEY")
    if not key:
        return JSONResponse({"detail": "Sarvam speech is not configured; using the browser voice."}, status_code=501)
    payload = {"text": body.text, "language_code": body.language, "output_audio_codec": "mp3",
               "model": os.environ.get("SARVAM_TTS_MODEL", "bulbul:v3")}
    if body.pace:
        payload["pace"] = body.pace
    if os.environ.get("SARVAM_TTS_SPEAKER"):
        payload["speaker"] = os.environ["SARVAM_TTS_SPEAKER"]
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post("https://api.sarvam.ai/text-to-speech", headers={"api-subscription-key": key}, json=payload)
            r.raise_for_status()
            audio = base64.b64decode(r.json()["audios"][0])
    except (httpx.HTTPError, KeyError, IndexError, ValueError):
        logging.warning("text-to-speech provider request failed (sarvam)")
        raise HTTPException(502, "Spoken reply failed; using the browser voice.")
    return Response(content=audio, media_type="audio/mpeg")


if engine.dialect.name == "postgresql":
    # Production PostgreSQL schema uses shop-scoped UUID records. The SQLite
    # prototype handlers below remain wired only for the isolated test suite.
    from .postgres_api import router as postgres_router

    from .auth_api import router as auth_router

    app.include_router(auth_router, prefix="/api")
    app.include_router(postgres_router, prefix="/api")
    app.include_router(payments_router, prefix="/api")
    app.include_router(credit_router, prefix="/api")
    app.include_router(reminders_router, prefix="/api")
    app.include_router(audit_router, prefix="/api")
    app.include_router(product_intelligence_router, prefix="/api")
    app.include_router(analytics_router, prefix="/api")
    app.include_router(finance_router, prefix="/api")
    app.add_api_route("/api/stt", stt, methods=["POST"])
    app.add_api_route("/api/tts", tts, methods=["POST"], dependencies=[Depends(get_db)])
else:
    app.include_router(api)
    app.include_router(catalogue_router, prefix="/api")
    app.include_router(purchasing_router, prefix="/api")
    app.include_router(data_router, prefix="/api")
    app.include_router(supplier_catalogue_router, prefix="/api")
    app.include_router(payments_router, prefix="/api")
    app.include_router(credit_router, prefix="/api")
