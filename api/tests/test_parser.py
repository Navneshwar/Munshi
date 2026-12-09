import csv
from pathlib import Path

import pytest

from app.normalise import find_locations, normalise
from app.parser_rules import parse

CUSTOMERS = ["Murugan", "Senthil", "Karthik", "Pandi", "Arul"]
SUPPLIERS = ["Ravi", "Selvam", "Kumar"]
# sentences.csv: the team's sentences. variants.csv: other spellings of them, as Chrome may write them,
# plus sentences that must NOT trigger anything ("kaal inch" is 1/4, not "kaali" = empty).
ROWS = [row for name in ("sentences.csv", "variants.csv")
        for row in csv.DictReader(open(Path(__file__).parent / name, encoding="utf-8"))]


@pytest.mark.parametrize("row", ROWS, ids=[r["text"] for r in ROWS])
def test_sentence(row):
    p = parse(row["text"], pending=row["pending"] == "1", customers=CUSTOMERS, suppliers=SUPPLIERS)
    assert p["intent"] == row["intent"]
    if row["size"]:
        assert p["size"] == row["size"]
    if row["qty"]:
        assert p["qty"] == int(row["qty"])


def test_refused_fields():
    p = parse("Murugan truck air filter kettaaru, illa.", customers=CUSTOMERS)
    assert (p["customer"], p["item"], p["qty"]) == ("Murugan", "truck air filter", None)


def test_move_fields():
    p = parse("Godown-la irundhu anju box anchor bolt showcase-ku eduthutu vaa")
    assert (p["from"], p["to"], p["qty"], p["item"]) == ("godown", "showcase", 5, "anchor bolt")


def test_one_side_location_infers_other():
    assert parse("Moonu box anchor bolt showcase-ku kondu vaa")["from"] == "godown"


def test_supplier_detected():
    assert parse("Ravi-ku anuppu", suppliers=SUPPLIERS)["supplier"] == "Ravi"


def test_receipt_fields_are_extracted_without_guessing():
    parsed = parse("Received 12 pcs fan belt from Ravi at 34.50", suppliers=SUPPLIERS)
    assert (parsed["intent"], parsed["item"], parsed["supplier"], parsed["qty"], parsed["unit_cost"]) == (
        "receive_stock", "fan belt", "Ravi", 12, 34.5)
    missing_cost = parse("Received 12 pcs fan belt from Ravi", suppliers=SUPPLIERS)
    assert missing_cost["unit_cost"] is None


def test_customer_and_supplier_payment_fields_are_explicit():
    customer_payment = parse("Kumar paid 500 cash", customers=[*CUSTOMERS, "Kumar"], suppliers=SUPPLIERS)
    assert (customer_payment["intent"], customer_payment["customer"], customer_payment["amount_inr"], customer_payment["method"]) == (
        "record_payment", "Kumar", 500, "cash")
    supplier_payment = parse("paid 750 to Ravi by UPI", customers=CUSTOMERS, suppliers=SUPPLIERS)
    assert (supplier_payment["intent"], supplier_payment["supplier"], supplier_payment["amount_inr"], supplier_payment["method"]) == (
        "record_payment", "Ravi", 750, "upi")
    assert parse("Kumar outstanding balance evlo", suppliers=SUPPLIERS)["intent"] == "ask_balance"


def test_credit_policy_slots_are_explicit():
    parsed = parse("set Kumar monthly credit limit to 5000", customers=[*CUSTOMERS, "Kumar"])
    assert (parsed["intent"], parsed["customer"], parsed["policy_type"], parsed["amount_inr"]) == (
        "set_credit_policy", "Kumar", "monthly", 5000)


def test_illa_alone_is_not_no_without_pending():
    assert parse("illa", pending=False)["intent"] == "unknown"


def test_bare_locations_in_speaking_order():
    assert find_locations("anchor bolt godown showcase") == ("godown", "showcase")


def test_llm_output_is_cleaned():
    from app.parser_llm import clean
    out = clean({"intent": "refused", "item": "air filter", "qty": "5", "customer": "Rajinikanth", "from": "roof"},
                False, CUSTOMERS, SUPPLIERS)
    assert (out["qty"], out["customer"], out["from"]) == (None, None, None)
    assert clean({"intent": "delete everything"}, False, CUSTOMERS, SUPPLIERS) is None
    assert clean({"intent": "no"}, False, CUSTOMERS, SUPPLIERS)["intent"] == "unknown"
    assert clean({"intent": "receive_stock", "qty": 8, "unit_cost": "24.75", "supplier": "Ravi"},
                 False, CUSTOMERS, SUPPLIERS)["unit_cost"] == 24.75
    assert clean({"intent": "receive_stock", "unit_cost": "not a price"},
                 False, CUSTOMERS, SUPPLIERS)["unit_cost"] is None


def test_tamil_script_fields():
    p = parse("கோடவுன்லருந்து அஞ்சு பாக்ஸ் ஆங்கர் போல்ட் ஷோகேஸ்க்கு எடுத்துட்டு வா")
    assert (p["from"], p["to"], p["qty"], p["item"]) == ("godown", "showcase", 5, "anchor bolt")
    p = parse("முருகன் ட்ரக் ஏர் ஃபில்டர் கேட்டாரு இல்லை", customers=CUSTOMERS)
    assert (p["customer"], p["item"]) == ("Murugan", "truck air filter")
    assert parse("ரவிக்கு அனுப்பு", suppliers=SUPPLIERS)["supplier"] == "Ravi"


def test_tamil_elbow_name_is_normalised():
    assert normalise("சிபிவிசி எல்போ") == "cpvc elbow"


def test_sound_skeleton_merges_spellings():
    from app.parser_rules import sound
    assert sound("theernduchu") == sound("theernthuchu") == sound("thernduchu") == sound("theerndhuchu")
    # "kaal" (1/4) sounds like "kaali" (empty), so "kaali" is only matched as an exact word.
    assert parse("kaal inch tee evlo irukku")["intent"] == "ask_stock"


def test_item_words_stay_out_of_triggers():
    p = parse("Senthil fan belt kettaanga illa", customers=CUSTOMERS)
    assert p["item"] == "fan belt"
