from decimal import Decimal

from app import parser_rules
from app.voice_units import canonical_unit, resolve_quantity


def test_spoken_unit_survives_the_rule_parser():
    one_box = parser_rules.parse("Fuse 10A ஒரு box godown-ல இருந்து showcase-க்கு move பண்ணு.")
    assert (one_box["qty"], one_box["unit"]) == (1, "box")
    five_box = parser_rules.parse("Godown-ல இருந்து fuse 5 box showcase-க்கு move பண்ணு.")
    assert (five_box["qty"], five_box["unit"]) == (5, "box")
    five_pcs = parser_rules.parse("move 5 pcs fuse from godown to showcase")
    assert (five_pcs["qty"], five_pcs["unit"]) == (5, "pcs")
    assert parser_rules.parse("move 5 fuse from godown to showcase")["unit"] is None


def test_box_inside_a_product_name_is_not_the_unit():
    parsed = parser_rules.parse("move 2 fuse box from godown to showcase")
    assert parsed["qty"] == 2 and parsed["unit"] is None


def test_synonyms():
    assert canonical_unit("Boxes") == "box" and canonical_unit("pieces") == "pcs"
    assert canonical_unit(None) is None and canonical_unit("  ") is None


def test_base_unit_or_no_unit_needs_no_conversion():
    for unit in (None, "pcs", "piece", "Pieces"):
        result = resolve_quantity(5, unit, "pcs")
        assert result.status == "ok" and result.base_quantity == Decimal(5) and not result.converted


def test_box_without_configured_conversion_is_not_guessed():
    result = resolve_quantity(1, "box", "pcs")
    assert result.status == "needs_conversion"
    assert result.base_quantity is None  # never "1 box = 1 pcs"
    assert resolve_quantity(1, "box", "pcs", {"packet": 10}).status == "needs_conversion"


def test_configured_conversion_is_applied_and_remembers_what_was_said():
    result = resolve_quantity(2, "boxes", "pcs", {"box": 10})
    assert result.status == "ok" and result.converted
    assert result.base_quantity == Decimal(20)
    assert result.spoken_text == "2 box"


def test_zero_or_negative_factor_is_ignored():
    assert resolve_quantity(1, "box", "pcs", {"box": 0}).status == "needs_conversion"
