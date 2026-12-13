"""Optional LLM parser (needs GROQ_API_KEY or OPENAI_API_KEY). Returns the same JSON as parser_rules,
or None on any failure."""
import json
import logging
import math
import os
import re
import time

import httpx

from .normalise import normalise
from .voice_units import canonical_unit

INTENTS = {"refused", "move", "shortage", "ask_stock", "ask_balance", "ask_balances_summary", "ask_finance", "set_credit_policy", "briefing", "send_order", "sale", "receive_stock", "record_payment", "add_item", "add_customer", "add_supplier", "yes", "no", "forget", "unknown"}
log = logging.getLogger(__name__)

PROMPT = """You read one sentence a Tamil hardware-shop owner said (Tamil, English or Tanglish).
Return only JSON with keys: intent, item, brand, size, qty, unit, unit_cost, amount_inr, method, policy_type, from, to, customer, supplier.
intent is one of: refused (customer asked, we did not have it, "illa"), move (move stock between godown and showcase),
shortage (finished in showcase), ask_stock, ask_balance (ask what a known customer owes or what is owed to a known supplier), set_credit_policy (change the weekly or monthly limit for a known customer), briefing (what to order today), send_order (send order to a supplier),
sale (record a sale), receive_stock (supplier delivered stock to the shop), record_payment (customer paid the shop or the shop paid a supplier), ask_finance (capital or P&L), ask_balances_summary (shop-wide receivables/payables), add_item, add_customer, add_supplier, yes, no, forget, unknown. "no" only if pending is true.
item: item words in English without brand, size or quantity. brand: canonical brand/company name only from the supplied active brands list; otherwise null. size like "3/4 inch" or "10 mm" (mukkal=3/4, arai=1/2, kaal=1/4).
qty: integer (onnu 1, rendu 2, moonu 3, naalu 4, anju 5, aaru 6, ezhu 7, ettu 8, ombodhu 9, pathu 10, aimbadhu 50).
unit: the counting unit the owner said with the quantity (pcs, box, packet, can, dozen ...), lower case, exactly as spoken; null if none was said. Never convert one unit into another.
A "box" that is part of a product name (fuse box) is not the unit. unit_cost: per-unit purchase cost only if clearly stated, otherwise null.
amount_inr: total payment amount only when explicitly stated. method: explicitly stated payment method such as cash, upi, bank transfer, card, or cheque; otherwise null.
policy_type: only weekly or monthly when the owner explicitly says that period.
from/to: "godown" or "showcase" (store = godown, munnadi = showcase).
customer/supplier: only a name from the given lists. contact_name is only the name explicitly spoken after add customer/supplier.
phone is the explicitly spoken customer phone; whatsapp is the explicitly spoken supplier WhatsApp number.
Any value not clearly said must be null. Never guess."""


# Providers use the existing chat-completions contract. Groq stays first; Gemini is its fallback.
# (key variable, address, model variable, default model).
PROVIDERS = [
    # The counter parser is a short, strict-JSON job: a small fast model. Ask Munshi keeps GROQ_MODEL (large).
    ("GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "GROQ_PARSER_MODEL", "openai/gpt-oss-20b"),
    ("GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "GEMINI_MODEL", "gemini-2.5-flash"),
    ("OPENAI_API_KEY", "https://api.openai.com/v1/chat/completions", "OPENAI_MODEL", "gpt-4o-mini"),
]


# Optional local model, no key: `docker compose --profile local-ai up` starts Ollama and downloads it.
LOCAL_MODEL_DEFAULT = "qwen2.5:1.5b"
LOCAL_CHECK_EVERY = 60  # seconds between "is the local model downloaded?" checks
_local: dict = {}  # cached result of that check


def local_model_ready() -> bool:
    """True when OLLAMA_URL is set and the model is downloaded. Cached, so it costs one quick call a minute."""
    url = os.environ.get("OLLAMA_URL")
    if not url:
        return False
    if _local and time.monotonic() - _local["at"] < LOCAL_CHECK_EVERY:
        return _local["ready"]
    model = os.environ.get("OLLAMA_MODEL", LOCAL_MODEL_DEFAULT)
    try:
        r = httpx.get(f"{url}/api/tags", timeout=1)
        r.raise_for_status()
        ready = any(m.get("name") in (model, f"{model}:latest") for m in r.json().get("models", []))
    except Exception:
        ready = False  # profile not started, or still starting
    _local.update(at=time.monotonic(), ready=ready)
    return ready


def provider() -> tuple[str, str, str] | None:
    """(key, address, model) of the first provider whose key is set, else the local model if ready, else None."""
    for key_var, url, model_var, default_model in PROVIDERS:
        if key := os.environ.get(key_var):
            return key, url, os.environ.get(model_var, default_model)
    if local_model_ready():
        return "local", f"{os.environ['OLLAMA_URL']}/v1/chat/completions", os.environ.get("OLLAMA_MODEL", LOCAL_MODEL_DEFAULT)
    return None


def _chat(system: str, payload: dict) -> dict | None:
    """Try configured providers in order; parser/rules remain the no-key fallback."""
    choices = [(os.environ[key_var], url, os.environ.get(model_var, default_model))
               for key_var, url, model_var, default_model in PROVIDERS if os.environ.get(key_var)]
    if local_model_ready():
        choices.append(("local", f"{os.environ['OLLAMA_URL']}/v1/chat/completions",
                        os.environ.get("OLLAMA_MODEL", LOCAL_MODEL_DEFAULT)))
    for key, url, model in choices:
        try:
            r = httpx.post(
                url,
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "system", "content": system},
                                 {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                },
                timeout=8 if key != "local" else 30,
            )
            r.raise_for_status()
            return json.loads(r.json()["choices"][0]["message"]["content"])
        except Exception as error:
            log.warning("LLM parser request failed at %s (%s)", url.split("/")[2], type(error).__name__)
            continue
    return None


def parse(text: str, pending: bool, customers: list[str], suppliers: list[str], brands: list[str] = ()) -> dict | None:
    data = _chat(PROMPT, {"sentence": text, "pending": pending, "customers": customers, "suppliers": suppliers, "brands": list(brands)})
    return clean(data, pending, customers, suppliers, brands) if data is not None else None


PICK_PROMPT = """A Tamil hardware-shop owner said one sentence (Tamil, English or Tanglish). Speech recognition
may have misheard some words (for example "hand belt 838" for "fan belt A38").
Which catalogue item did they mean? Choose only from the given list.
Return only JSON: {"item_id": <id from the list, or null>}.
Return null if no item clearly fits, or if more than one fits equally because the size or model was not said.
Never choose a different size or model than the one that was said."""


def pick_item(text: str, items: list) -> object | None:
    """The item from `items` the LLM says the owner meant, or None. Ids not on the list are rejected."""
    # The Tamil-script sentence in English letters helps the model.
    data = _chat(PICK_PROMPT, {"sentence": text, "in_english_letters": normalise(text),
                               "items": [{"id": i.id, "name": i.label} for i in items]})
    item_id = data.get("item_id") if isinstance(data, dict) else None
    return next((i for i in items if i.id == item_id and not isinstance(item_id, bool)), None)


def clean(data: dict, pending: bool, customers: list[str], suppliers: list[str], brands: list[str] = ()) -> dict | None:
    """Model output is untrusted: keep only allowed values, everything else becomes None."""
    if not isinstance(data, dict) or data.get("intent") not in INTENTS:
        return None
    intent = data["intent"]
    if intent == "no" and not pending:
        intent = "unknown"

    def text(key):
        v = data.get(key)
        return v.strip() if isinstance(v, str) and v.strip() else None

    def pick(value, allowed):
        return next((a for a in allowed if value and a.lower() == value.lower()), None)

    qty = data.get("qty")
    unit_cost = data.get("unit_cost")
    amount = data.get("amount_inr")
    try:
        unit_cost = float(unit_cost) if not isinstance(unit_cost, bool) and unit_cost is not None else None
    except (TypeError, ValueError):
        unit_cost = None
    if unit_cost is not None and (unit_cost < 0 or not math.isfinite(unit_cost)):
        unit_cost = None
    try:
        amount = float(amount) if not isinstance(amount, bool) and amount is not None else None
    except (TypeError, ValueError):
        amount = None
    if amount is not None and (amount <= 0 or not math.isfinite(amount)):
        amount = None
    qty_invalid = (isinstance(qty, (int, float)) and not isinstance(qty, bool)
                   and (qty <= 0 or not float(qty).is_integer()))
    return {
        "intent": intent,
        "item": text("item"),
        "brand": next((name for name in brands if text("brand") and name.casefold() == text("brand").casefold()), None),
        "size": text("size"),
        "qty": qty if isinstance(qty, int) and not isinstance(qty, bool) and qty > 0 else None,
        "qty_invalid": qty_invalid,
        "unit": canonical_unit(text("unit")) if text("unit") and len(text("unit")) <= 20 else None,
        "unit_cost": unit_cost,
        "amount_inr": amount,
        "method": text("method"),
        "policy_type": pick(text("policy_type"), ["weekly", "monthly", "none"]),
        "from": pick(text("from"), ["godown", "showcase"]),
        "to": pick(text("to"), ["godown", "showcase"]),
        "customer": pick(text("customer"), customers),
        "supplier": pick(text("supplier"), suppliers),
        "contact_name": text("contact_name"),
        "phone": re.sub(r"\D", "", text("phone") or "") or None,
        "whatsapp": re.sub(r"\D", "", text("whatsapp") or "") or None,
    }
