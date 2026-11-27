"""Optional LLM parser (needs OPENAI_API_KEY). Returns the same JSON as parser_rules, or None on any failure."""
import json
import os

import httpx

INTENTS = {"refused", "move", "shortage", "ask_stock", "briefing", "send_order", "add_item", "yes", "no", "forget", "unknown"}

PROMPT = """You read one sentence a Tamil hardware-shop owner said (Tamil, English or Tanglish).
Return only JSON with keys: intent, item, size, qty, from, to, customer, supplier.
intent is one of: refused (customer asked, we did not have it, "illa"), move (move stock between godown and showcase),
shortage (finished in showcase), ask_stock, briefing (what to order today), send_order (send order to a supplier),
add_item, yes, no, forget, unknown. "no" only if pending is true.
item: item words in English without size or quantity. size like "3/4 inch" or "10 mm" (mukkal=3/4, arai=1/2, kaal=1/4).
qty: integer (onnu 1, rendu 2, moonu 3, naalu 4, anju 5, aaru 6, ezhu 7, ettu 8, ombodhu 9, pathu 10, aimbadhu 50).
from/to: "godown" or "showcase" (store = godown, munnadi = showcase).
customer/supplier: only a name from the given lists. Any value not clearly said must be null. Never guess."""


def parse(text: str, pending: bool, customers: list[str], suppliers: list[str]) -> dict | None:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        return None
    try:
        r = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": PROMPT},
                    {"role": "user", "content": json.dumps(
                        {"sentence": text, "pending": pending, "customers": customers, "suppliers": suppliers})},
                ],
            },
            timeout=8,
        )
        r.raise_for_status()
        data = json.loads(r.json()["choices"][0]["message"]["content"])
    except Exception:
        return None
    return clean(data, pending, customers, suppliers)


def clean(data: dict, pending: bool, customers: list[str], suppliers: list[str]) -> dict | None:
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
    return {
        "intent": intent,
        "item": text("item"),
        "size": text("size"),
        "qty": qty if isinstance(qty, int) and not isinstance(qty, bool) and qty > 0 else None,
        "from": pick(text("from"), ["godown", "showcase"]),
        "to": pick(text("to"), ["godown", "showcase"]),
        "customer": pick(text("customer"), customers),
        "supplier": pick(text("supplier"), suppliers),
    }
