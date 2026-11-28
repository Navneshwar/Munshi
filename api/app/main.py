import logging
import os
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import actions, briefing, parser_llm, replies, sample_data
from .db import Base, engine, get_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")  # shows the "munshi" sentence log

Base.metadata.create_all(engine)

app = FastAPI(title="Munshi API")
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
    location: str = "godown"


def _keys() -> dict:
    return {"openai": bool(os.environ.get("OPENAI_API_KEY")), "groq": bool(os.environ.get("GROQ_API_KEY")),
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
def requests(status: str | None = None, db: Session = Depends(get_db)):
    return actions.list_requests(db, status)


@api.get("/items")
def items(q: str = "", db: Session = Depends(get_db)):
    return actions.search_items(db, q)


@api.get("/customers")
def customers(db: Session = Depends(get_db)):
    return briefing.customer_directory(db)


@api.get("/suppliers")
def suppliers(db: Session = Depends(get_db)):
    return briefing.supplier_directory(db)


@api.get("/insights")
def get_insights(db: Session = Depends(get_db)):
    return briefing.insights(db)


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


@api.post("/stt")
async def stt(request: Request):
    """Body = raw audio blob (e.g. audio/webm from MediaRecorder). Whisper only; browser STT is the default."""
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        return JSONResponse({"detail": "key not set", **replies.key_missing()}, status_code=501)
    audio = await request.body()
    if not audio or len(audio) > 10_000_000:
        raise HTTPException(422, "audio must be between 1 byte and 10 MB")
    content_type = request.headers.get("content-type", "audio/webm")
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {key}"},
                data={"model": "whisper-1"},
                files={"file": ("audio.webm", audio, content_type)},
            )
            r.raise_for_status()
            return {"text": r.json().get("text", "")}
    except httpx.HTTPError:
        # Frontend falls back to browser speech recognition.
        raise HTTPException(502, "speech-to-text provider failed")


app.include_router(api)
