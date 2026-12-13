"""No-key parser: keywords -> intent JSON. Never invents values; missing fields are None."""
import re
from decimal import Decimal, InvalidOperation

from rapidfuzz import fuzz

from .normalise import LOCATION_WORDS, find_locations, find_size, normalise, sound
from .voice_units import COUNT_UNIT_WORDS, canonical_unit

# (intent, regex). Patterns are prefixes ("kettaar" also matches "kettaaru").
RULES = [
    ("move", r"\b(edu\w*\s+(vaa|va|vanga)|kondu\s*(vaa|va|vanga)|move|shift)\b"),
    ("shortage", r"\b(theerndhu pochu|khatam|finished|out of stock|stock illa|kaali)\b"),
    ("ask_stock", r"\b(evlo|evvalo|evalo|evvalavu|evalavu|ethana|ethanai|irukka|how many|how much|stock enna)\b"),
    ("briefing", r"\b(enna order|order pannanum|briefing|innaikku enna)"),
    ("add_customer", r"\b(add|new|pudhu)\s+(?:a\s+)?customer\b"),
    ("add_supplier", r"\b(add|new|pudhu)\s+(?:a\s+)?supplier\b"),
    ("add_item", r"\b(pudhu item|new item|add pannu|add panu)"),
    ("sale", r"\b(sold|sell|sale|bill podu|bill pannu?|vithen|vithom)\b"),
    ("receive_stock", r"\b(received|receive|delivered|vanthuchu|vandhuchu|stock vandhuchu)\b"),
]
RECORD_PAYMENT = r"\b(pay|paid|payment received|received payment|collected payment|made payment)\b"
CREDIT_POLICY = r"\b(set|change|update)\b.*\b(credit|limit|udhaar)\b"
REFUSED_ASK = r"\b(kettaar|kettaanga|kekkuraanga|asked)"
REFUSED_NO = r"\b(illa|illai)\b"
YES = r"\b(sari|seri|aama|aamaa|ama|aamam|ok|okay|confirm)\b"
NO = r"\b(illa|illai|venaam|venam|vendam|vendaam|venda|thappu|cancel)\b"
FORGET = r"\b(maranthudu|forget)"
# Report-style questions about the past or the whole shop go to Ask Munshi, never to the counter
# rules: "last week evlo fan belt vithom?" is a question, not a new sale.
ASK_BUSINESS = (r"\b(last|past|previous|this)\s+(week|month|year)\b|\breport\b|\bprofit\b|\bloss\b"
                r"|\bbest[\s-]*sell\w*|\btop\s+(\d+\s+)?(items?|products?|customers?|suppliers?)\b"
                r"|\btotal\s+sales\b|\bhow\s+much\s+(did\s+(we|i)\s+)?(sell|sold)\b|\bevlo\s+vith\w*"
                r"|\bwho\s+owes\b|\bwhich\s+(items?|products?|customers?|suppliers?)\b"
                # "how many items ..." is always a report question, never a sale of N items.
                r"|\b(eththanai|ethana|ethanai|evvalavu|how\s+many)\s+(items?|products?|porul\w*)\b")
ASK_FINANCE = r"\b(capital|p&l|p\s*&\s*l|profit\s+and\s+loss|cash\s+balance|money\s+in\s+money\s+out|business\s+capital|all\s+time|overall|so\s+far)\b"
ASK_BALANCES = (r"\b(receivables?|payables?|customer\s+balances?|supplier\s+balances?|customer\s+credit\s+list|supplier\s+credit\s+history)\b"
                r"|\bwho\s+(?:owes|owe)\s+me\b|\bwhat\s+do\s+i\s+owe\b")
SEND = r"\b(anupp?\w*|send)"
# Intents that change stock, money or contacts, and the words that make a sentence a question instead.
CHANGE_INTENTS = {"sale", "receive_stock", "move", "shortage", "add_item", "add_customer", "add_supplier",
                  "record_payment", "set_credit_policy"}
QUESTION_WORDS = (r"\b(evlo|evalo|evvalavu|ethana|ethanai|eththanai|enna|endha|entha|yaar|yaaru|eppo|eppadi"
                  r"|how|what|which|who|when|why)\b")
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
box boxes pcs pc piece pieces pees peesu nos no can cans packet packets
irundhu lendhu lerndhu lerundhu eduthutu vaa show shows me my check view display see kondu la le ku kku from to the a an of and
evlo irukku irukka how many stock enna illa illai asked
theernduchu theerndhu pochu khatam finished out kaali aayiduchu much
sari seri aama aamaa ama aamam ok okay confirm venaam venam vendam venda thappu cancel
pudhu item new add pannu panu move shift please pannunga pannungka panunga for but in customer per sold sell sale bill podu pann pannu pannitten pannen vithen vithom received receive delivered at cost rate rupees rs paid payment collected cash upi gpay phonepe paytm bank transfer card cheque
evvalavu evalavu ethana ethanai evvalo evalo
""".split()) | set(LOCATION_WORDS)
STOP_PREFIXES = ("kett", "kekk")


def _is_name(word: str, name: str) -> bool:
    """"Ravi", "Ravikku", "Kumaarukku", "Selvaththukku" are all the name. Compared by sound, so spelling
    and long vowels do not matter; -ku/-kku/-ukku (to) and -kitta (from) endings are allowed."""
    w, n = sound(word), sound(name)
    endings = ("", "k", "kt")
    if any(w == n + e for e in endings):
        return True
    # Tamil names ending in -am change to -aththu before an ending: Selvam -> Selvaththukku.
    return name.lower().endswith("am") and any(w == sound(name[:-2]) + "t" + e for e in endings[1:])


def _known_name(text: str, names: list[str]) -> str | None:
    """A word in the text that is a known customer/supplier name (see _is_name)."""
    words = re.findall(r"[A-Za-z]+", text)
    return next((name for name in names if any(_is_name(w, name) for w in words)), None)


def _item_text(text: str, drop: set[str]) -> str | None:
    words = [
        w for w in re.findall(r"[a-z]+\d+[a-z]*|[a-z]+", text.lower())  # keeps model codes: "a38"
        if w not in STOPWORDS and w not in drop and not w.startswith(STOP_PREFIXES) and not _is_trigger(w)
    ]
    return " ".join(words) or None


def _intent(low: str, supplier: str | None, pending: bool) -> str:
    """First match wins, in this order."""
    words = re.findall(r"[a-z]+", low)
    if re.search(REFUSED_NO, low) and (re.search(REFUSED_ASK, low) or _heard(words, "refused")):
        return "refused"
    if re.search(RECORD_PAYMENT, low):
        return "record_payment"
    if re.search(CREDIT_POLICY, low):
        return "set_credit_policy"
    if re.search(ASK_FINANCE, low):
        return "ask_finance"
    if re.search(r"\bwho\s+owes\s+me\s+(?:the\s+)?most\b", low):
        return "ask_business"
    if re.search(ASK_BALANCES, low):
        return "ask_balances_summary"
    if re.search(ASK_BUSINESS, low):
        return "ask_business"
    if re.search(r"\b(balance|outstanding|credit|udhaar|owe|due)\b", low):
        return "ask_balance"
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
        return "add_customer"
    if re.search(RULES[5][1], low):
        return "add_supplier"
    if re.search(RULES[6][1], low):
        return "add_item"
    if re.search(RULES[8][1], low):
        return "receive_stock"
    if re.search(RULES[7][1], low):
        return "sale"
    if re.search(YES, low):
        return "yes"
    if pending and (re.search(NO, low) or _heard(words, "no")):
        return "no"
    if re.search(FORGET, low) or _heard(words, "forget"):
        return "forget"
    # Last resort, so "show my stock" still works with no LLM key: the word "stock" and
    # nothing else the rules recognise is a stock question (item missing -> Munshi asks which).
    if re.search(r"\bstock\b", low):
        return "ask_stock"
    return "unknown"


def _known_brand(text: str, brands: list[str]) -> str | None:
    """Return the exact canonical catalogue brand spoken in the utterance."""
    folded = normalise(text).casefold()
    matches = []
    for brand in brands:
        if not isinstance(brand, str) or not brand.strip():
            continue
        canonical = brand.strip()
        phrase = normalise(canonical).casefold()
        if phrase and re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", folded):
            matches.append(canonical)
    # Prefer the most specific (longest) catalogue phrase. A tie is ambiguous.
    if not matches:
        return None
    longest = max(len(normalise(value)) for value in matches)
    best = [value for value in matches if len(normalise(value)) == longest]
    return best[0] if len({normalise(value).casefold() for value in best}) == 1 else None


def parse(text: str, pending: bool = False, customers: list[str] = (), suppliers: list[str] = (), brands: list[str] = ()) -> dict:
    norm = normalise(text)
    low = norm.lower()
    customer = _known_name(norm, list(customers))
    supplier = _known_name(norm, list(suppliers))
    intent = _intent(low, supplier, pending)

    size, rest = find_size(norm)
    brand = _known_brand(rest, list(brands))
    if brand:
        rest = re.sub(rf"(?<![A-Za-z0-9]){re.escape(brand)}(?![A-Za-z0-9])", " ", rest, flags=re.IGNORECASE)
    frm, to = find_locations(norm)
    if intent == "move" or (frm and to and intent != "refused"):
        if frm and to:
            intent = "move"
        elif frm or to:
            # Only two locations exist, so one side tells us the other.
            other = {"godown": "showcase", "showcase": "godown"}
            frm, to = frm or other[to], to or other[frm]
    # A question is never an order to change stock or money: "eththanai box vandhuchu?",
    # "PVC pipe evlo vithom?" go to Ask Munshi. An "illa" still saves; a pending proposal's answer is kept.
    # One sentence only: "X evlo irukku? Y move pannu." is two requests and stays with the planner.
    one_sentence = len([part for part in re.split(r"[.?!]\s+", low.strip()) if part]) == 1
    if intent in CHANGE_INTENTS and not pending and one_sentence and re.search(QUESTION_WORDS, low):
        intent = "ask_business"

    number_match = re.search(r"(?<![A-Za-z0-9])(-?\d+(?:\.\d+)?)(?![A-Za-z0-9])", rest)
    qty_invalid = False
    qty_match = None
    if number_match:
        try:
            number = Decimal(number_match.group(1))
            if number > 0 and number == number.to_integral_value():
                qty_match = number_match
            elif intent in ("move", "sale", "receive_stock", "refused"):
                qty_invalid = True
        except InvalidOperation:
            qty_invalid = intent in ("move", "sale", "receive_stock", "refused")
    # The unit spoken right after the number ("5 box", "oru box" -> "1 box"). A "box" that
    # is not next to the number ("fuse box") is part of an item name and is ignored here.
    unit = None
    if qty_match:
        unit_match = re.match(rf"\s*({'|'.join(COUNT_UNIT_WORDS)})\b", rest[qty_match.end():], re.IGNORECASE)
        unit = canonical_unit(unit_match.group(1)) if unit_match else None
    cost_match = re.search(r"\b(?:at|cost|rate|vilai|rupees?|rs\.?)\s*(?:₹\s*)?(\d+(?:\.\d{1,4})?)\b", norm, re.IGNORECASE)
    amount_match = re.search(r"(?:₹\s*|(?:rs\.?|rupees?)\s*|(?:pay|paid|payment(?:\s+received)?|collected|amount(?:\s+is)?|(?:credit\s+)?limit(?:\s+to|\s+of|\s+is)?)\s*)(\d+(?:\.\d{1,2})?)\b|\b(\d+(?:\.\d{1,2})?)\s*(?:₹|rs\.?|rupees?)", norm, re.IGNORECASE)
    method_match = re.search(r"\b(bank\s+transfer|cash|upi|gpay|phonepe|paytm|card|cheque)\b", low)
    policy_match = re.search(r"\b(weekly|monthly|none)\b", low)
    drop = {w.lower() for w in re.findall(r"[A-Za-z]+", rest)
            if any(_is_name(w, n) for n in (customer, supplier) if n)}
    item = _item_text(rest, drop) if intent not in ("ask_business", "briefing", "send_order", "yes", "forget", "add_customer", "add_supplier", "record_payment", "set_credit_policy", "ask_balance") else None
    contact_name = phone = whatsapp = None
    if intent in ("add_customer", "add_supplier"):
        kind = "customer" if intent == "add_customer" else "supplier"
        phrase = re.search(rf"\b(?:add|new|pudhu)\s+(?:a\s+)?{kind}\s*(.*)$", norm, re.IGNORECASE)
        details = phrase.group(1) if phrase else ""
        number = re.search(r"\+?\d[\d -]{6,18}\d", details)
        if number:
            clean_number = re.sub(r"\D", "", number.group(0))
            if kind == "customer":
                phone = clean_number
            else:
                whatsapp = clean_number
            details = details[:number.start()] + " " + details[number.end():]
        details = re.sub(r"\b(phone|number|whatsapp|wa)\b", " ", details, flags=re.IGNORECASE)
        contact_name = " ".join(details.split()).strip(" ,.-").title() or None

    return {
        "intent": intent,
        "item": item,
        "brand": brand,
        "size": size,
        "qty": int(qty_match.group(1)) if qty_match else None,
        "qty_invalid": qty_invalid,
        "unit": unit,
        "unit_cost": float(cost_match.group(1)) if cost_match else None,
        "amount_inr": float(next(value for value in amount_match.groups() if value)) if amount_match else None,
        "method": method_match.group(1).lower() if method_match else None,
        "policy_type": policy_match.group(1).lower() if policy_match else None,
        "from": frm if intent == "move" else None,
        "to": to if intent == "move" else None,
        "customer": customer,
        "supplier": supplier,
        "contact_name": contact_name,
        "phone": phone,
        "whatsapp": whatsapp,
    }
