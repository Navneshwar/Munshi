"""Sentences as Chrome's Tamil (ta-IN) speech writes them: almost every word in Tamil script,
English shop words included. Checks the whole chain: intent, size, qty, name and catalogue item."""
import pytest

from app import matcher
from app.parser_rules import parse

CUSTOMERS = ["Murugan", "Senthil", "Karthik", "Pandi", "Arul"]
SUPPLIERS = ["Ravi", "Selvam", "Kumar"]

# text, pending, intent, size, qty, name (customer or supplier), catalogue item the owner meant
CASES = [
    ("முருகன் ட்ரக் ஏர் ஃபில்டர் கேட்டாரு இல்லை", False, "refused", None, None, "Murugan", "Truck air filter"),
    ("செந்தில் கிளட்ச் பிளேட் கேட்டாரு இல்ல", False, "refused", None, None, "Senthil", "Clutch plate"),
    ("பாண்டி பிரேக் ஷூ கேட்டாங்க இல்ல", False, "refused", None, None, "Pandi", "Brake shoe"),
    ("கார்த்திக் கிரீஸ் கேட்டாரு இல்லை", False, "refused", None, None, "Karthik", "Grease 1 kg"),
    ("அருள் டீசல் ஃபில்டர் கேட்டாங்க இல்ல", False, "refused", None, None, "Arul", "Truck diesel filter"),
    ("கோடவுன்ல இருந்து அஞ்சு பாக்ஸ் ஆங்கர் போல்ட் பத்து எம்எம் ஷோகேஸ்க்கு எடுத்துட்டு வா",
     False, "move", "10 mm", 5, None, "Anchor bolt 10 mm"),
    ("கோடவுன்ல இருந்து ரெண்டு பால் வால்வ் ஷோகேஸ்க்கு எடுத்துட்டு வாங்க", False, "move", None, 2, None, "Ball valve 1/2 inch"),
    ("ஷோகேஸ்க்கு மூணு பாக்ஸ் வுட் ஸ்க்ரூ ஒரு இன்ச் கொண்டு வா", False, "move", "1 inch", 3, None, "Wood screw 1 inch"),
    ("டெஃப்லான் டேப் தீர்ந்துருச்சு", False, "shortage", None, None, None, "Teflon tape"),
    ("சால்வென்ட் சிமெண்ட் தீர்ந்துடுச்சு", False, "shortage", None, None, None, "Solvent cement"),
    ("அரை இன்ச் டீ தீர்ந்து போச்சு", False, "shortage", "1/2 inch", None, None, "CPVC tee 1/2 inch"),
    ("முக்கால் இன்ச் எல்போ தீர்ந்துருச்சு", False, "shortage", "3/4 inch", None, None, "CPVC elbow 3/4 inch"),
    ("கிரீஸ் எவ்வளவு இருக்கு", False, "ask_stock", None, None, None, "Grease 1 kg"),
    ("ஜிஐ கிளாம்ப் ஒரு இன்ச் எவ்வளவு இருக்கு", False, "ask_stock", "1 inch", None, None, "GI clamp 1 inch"),
    ("ஹேக்ஸா பிளேடு எவ்ளோ இருக்கு", False, "ask_stock", None, None, None, "Hacksaw blade"),
    ("ஆயில் ஃபில்டர் இருக்கா", False, "ask_stock", None, None, None, "Truck oil filter"),
    ("இன்னைக்கு என்ன ஆர்டர் பண்ணனும்", False, "briefing", None, None, None, None),
    ("இன்னிக்கு என்ன ஆர்டர்", False, "briefing", None, None, None, None),
    ("ரவிக்கு அனுப்பு", False, "send_order", None, None, "Ravi", None),
    ("செல்வத்துக்கு அனுப்பு", False, "send_order", None, None, "Selvam", None),
    ("குமாருக்கு ஆர்டர் அனுப்புங்க", False, "send_order", None, None, "Kumar", None),
    ("சரி", True, "yes", None, None, None, None),
    ("வேண்டாம்", True, "no", None, None, None, None),
    ("தப்பு மூணு பாக்ஸ்", True, "no", None, 3, None, None),
    ("இத மறந்துடு", False, "forget", None, None, None, None),
]


@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
def test_tamil_script_sentence(db, case):
    text, pending, intent, size, qty, name, label = case
    p = parse(text, pending, CUSTOMERS, SUPPLIERS)
    assert (p["intent"], p["size"], p["qty"]) == (intent, size, qty)
    assert (p["customer"] or p["supplier"]) == name
    if label:
        status, item, candidates = matcher.match(db, p["item"] or "", p["size"])
        assert label == (item.label if item else None) or label in [c.label for c in candidates], (p["item"], status)


def test_short_words_are_not_matched_by_sound(db):
    # "belt", "bolt" and "blade" share a sound skeleton; short words must still match by spelling.
    assert {c.label for c in matcher.match(db, "belt")[2]} == {"Fan belt A38", "Fan belt A42"}
    assert matcher.match(db, "seal")[0] == "none"  # not in the catalogue, not a wrong guess
