"""No-key parser: keywords -> intent JSON. Never invents values; missing fields are None."""
import re

from rapidfuzz import fuzz

from .normalise import LOCATION_WORDS, find_locations, find_size, normalise

# (intent, regex). Patterns are prefixes ("kettaar" also matches "kettaaru").
RULES = [
    ("move", r"\b(edu\w*\s+(vaa|va|vanga)|kondu\s*(vaa|va|vanga)|move|shift)\b"),
    ("shortage", r"\b(theerndhu pochu|khatam|finished|out of stock|stock illa|kaali)\b"),
    ("ask_stock", r"\b(evlo|evvalo|evalo|evvalavu|evalavu|ethana|ethanai|irukka|how many|how much|stock enna)\b"),
    ("briefing", r"\b(enna order|order pannanum|briefing|innaikku enna)"),
    ("add_item", r"\b(pudhu item|new item|add pannu|add panu)"),
]
REFUSED_ASK = r"\b(kettaar|kettaanga|kekkuraanga|asked)"
REFUSED_NO = r"\b(illa|illai)\b"
YES = r"\b(sari|seri|aama|aamaa|ama|aamam|ok|okay|confirm)\b"
NO = r"\b(illa|illai|venaam|venam|vendam|vendaam|venda|thappu|cancel)\b"
FORGET = r"\b(maranthudu|forget)"
SEND = r"\b(anupp?\w*|send)"
TODAY = r"\b(enna|pannanum|panna|venum|today|indru|list)\b"

# Spoken Tanglish has no fixed spelling: "theernduchu", "theernthuchu", "thernduchu" are one word.
# A spoken word counts as one of these when it *sounds* the same (see sounds_like).
SOUND_TRIGGERS = {
    "refused": ["kettaaru", "kettaanga", "kekkuraanga"],
    "shortage": ["theernduchu", "theerndhu", "mudinjiduchu"],
    "ask_stock": ["irukku"],
    "no": ["vendaam"],
    "forget": ["maranthudu"],
    "today": ["innaikku"],
}

# Tamil script has one letter for each of these pairs, so romanised spellings swap them freely.
_SAME_SOUND = [("zh", "l"), ("th", "t"), ("dh", "t"), ("sh", "c"), ("ch", "c"), ("j", "c"), ("s", "c"),
               ("d", "t"), ("g", "k"), ("b", "p"), ("w", "v")]


def sound(word: str) -> str:
    """Sound skeleton of a Tanglish word: merged letter pairs, no vowels after the first letter, no doubles.
    "theernduchu", "theernthuchu" and "thernduchu" all give "trntc"."""
    w = word.lower()
    for a, b in _SAME_SOUND:
        w = w.replace(a, b)
    if not w:
        return ""
    skeleton = w[0] + "".join(c for c in w[1:] if c not in "aeiouy")
    return re.sub(r"(.)\1+", r"\1", skeleton)


def sounds_like(word: str, trigger: str) -> bool:
    a, b = sound(word), sound(trigger)
    # Short skeletons must match exactly; longer ones may differ by one sound ("trnc" vs "trntc").
    return a == b or (len(b) >= 4 and fuzz.ratio(a, b) >= 80)


def _heard(words: list[str], group: str) -> bool:
    return any(sounds_like(w, t) for w in words for t in SOUND_TRIGGERS[group])


def _is_trigger(word: str) -> bool:
    return any(sounds_like(word, t) for ts in SOUND_TRIGGERS.values() for t in ts)


# Words that are never part of an item name.
STOPWORDS = set("""
box boxes pcs pc piece pieces nos no can cans packet packets
irundhu eduthutu vaa kondu la le ku kku from to the a an of and
evlo irukku irukka how many stock enna illa illai asked
theernduchu theerndhu pochu khatam finished out kaali aayiduchu much
sari seri aama aamaa ama aamam ok okay confirm venaam venam vendam venda thappu cancel
pudhu item new add pannu panu move shift please for but in customer per
evvalavu evalavu ethana ethanai evvalo evalo
""".split()) | set(LOCATION_WORDS)
STOP_PREFIXES = ("kett", "kekk")


def _known_name(text: str, names: list[str]) -> str | None:
    """A word in the text that is a known customer/supplier name, also with a case ending ("Ravikku")."""
    words = {w.lower() for w in re.findall(r"[A-Za-z]+", text)}
    for name in names:
        n = name.lower()
        if any(w == n or (w.startswith(n) and w[len(n):] in ("ku", "kku", "ukku", "kitta", "kitte")) for w in words):
            return name
    return None


def _item_text(text: str, drop: set[str]) -> str | None:
    words = [
        w for w in re.findall(r"[a-z]+", text.lower())
        if w not in STOPWORDS and w not in drop and not w.startswith(STOP_PREFIXES) and not _is_trigger(w)
    ]
    return " ".join(words) or None


def _intent(low: str, supplier: str | None, pending: bool) -> str:
    """First match wins, in this order."""
    words = re.findall(r"[a-z]+", low)
    if re.search(REFUSED_NO, low) and (re.search(REFUSED_ASK, low) or _heard(words, "refused")):
        return "refused"
    if re.search(RULES[0][1], low):
        return "move"
    if re.search(RULES[1][1], low) or _heard(words, "shortage"):
        return "shortage"
    if re.search(RULES[2][1], low) or _heard(words, "ask_stock"):
        return "ask_stock"
    # With a move waiting for "sari", "sari anuppu" means go ahead, unless a supplier is named.
    if re.search(SEND, low) and (supplier or (re.search(r"\banupp?", low) and not pending)):
        return "send_order"  # before briefing: "Ravi-ku order anuppu" is not a briefing
    if re.search(RULES[3][1], low) or ("order" in words and (re.search(TODAY, low) or _heard(words, "today"))):
        return "briefing"
    if re.search(RULES[4][1], low):
        return "add_item"
    if re.search(YES, low):
        return "yes"
    if pending and (re.search(NO, low) or _heard(words, "no")):
        return "no"
    if re.search(FORGET, low) or _heard(words, "forget"):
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
