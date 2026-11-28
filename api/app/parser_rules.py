"""No-key parser: keywords -> intent JSON. Never invents values; missing fields are None."""
import re

from .normalise import LOCATION_WORDS, find_locations, find_size, normalise

# (intent, regex). First match wins. Patterns are prefixes ("kettaar" also matches "kettaaru").
RULES = [
    ("move", r"\b(eduthutu vaa|kondu vaa|move)"),
    ("shortage", r"\b(theernduchu|theerndhu pochu|khatam|finished|out of stock)"),
    ("ask_stock", r"\b(evlo irukku|irukka|how many|stock enna)"),
    ("briefing", r"\b(enna order|order pannanum|briefing|innaikku enna)"),
    ("add_item", r"\b(pudhu item|new item|add pannu)"),
]
REFUSED_ASK = r"\b(kettaar|kettaanga|kekkuraanga|asked)"
REFUSED_NO = r"\b(illa|illai)\b"
YES = r"\b(sari|seri|aama|ok|okay|confirm)\b"
NO = r"\b(illa|illai|venaam|venam|vendam|vendaam|thappu|cancel)\b"
FORGET = r"\b(maranthudu|forget)"
SEND = r"\b(anuppu|send)"

# Words that are never part of an item name.
STOPWORDS = set("""
box boxes pcs pc piece pieces nos no can cans packet packets
irundhu eduthutu vaa kondu la le ku kku from to the a an of and
evlo irukku irukka how many stock enna illa illai asked
theernduchu theerndhu pochu khatam finished out
sari seri aama ok okay confirm venaam venam vendam thappu cancel
pudhu item new add pannu move please for but in customer per
""".split()) | set(LOCATION_WORDS)
STOP_PREFIXES = ("kett", "kekk")


def _known_name(text: str, names: list[str]) -> str | None:
    """A word in the text that matches a known customer/supplier name (case-insensitive)."""
    words = {w.lower() for w in re.findall(r"[A-Za-z]+", text)}
    for name in names:
        if name.lower() in words:
            return name
    return None


def _item_text(text: str, drop: set[str]) -> str | None:
    words = [
        w for w in re.findall(r"[a-z]+", text.lower())
        if w not in STOPWORDS and w not in drop and not w.startswith(STOP_PREFIXES)
    ]
    return " ".join(words) or None


def _intent(low: str, supplier: str | None, pending: bool) -> str:
    if re.search(REFUSED_NO, low) and re.search(REFUSED_ASK, low):
        return "refused"
    for intent, pattern in RULES[:4]:
        if re.search(pattern, low):
            return intent
    if re.search(SEND, low) and (supplier or "anuppu" in low):
        return "send_order"
    if re.search(RULES[4][1], low):
        return "add_item"
    if re.search(YES, low):
        return "yes"
    if pending and re.search(NO, low):
        return "no"
    if re.search(FORGET, low):
        return "forget"
    return "unknown"


def parse(text: str, pending: bool = False, customers: list[str] = (), suppliers: list[str] = ()) -> dict:
    norm = normalise(text)
    low = norm.lower()
    customer = _known_name(norm, list(customers))
    supplier = _known_name(norm, list(suppliers))
    intent = _intent(low, supplier, pending)

    size, rest = find_size(norm)
    frm, to = find_locations(norm)
    if intent == "move" or (frm and to and intent != "refused"):
        if frm and to:
            intent = "move"
        elif frm or to:
            # Only two locations exist, so one side tells us the other.
            other = {"godown": "showcase", "showcase": "godown"}
            frm, to = frm or other[to], to or other[frm]

    qty_match = re.search(r"\b(\d+)\b", rest)
    drop = {n.lower() for n in (customer, supplier) if n}
    item = _item_text(rest, drop) if intent not in ("briefing", "send_order", "yes", "forget") else None

    return {
        "intent": intent,
        "item": item,
        "size": size,
        "qty": int(qty_match.group(1)) if qty_match else None,
        "from": frm if intent == "move" else None,
        "to": to if intent == "move" else None,
        "customer": customer,
        "supplier": supplier,
    }
