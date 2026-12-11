"""Spoken quantity + unit -> quantity in the product's base unit.

Pure module: no database. The caller supplies the product's base unit and any
packaging conversions that are actually configured. A unit is NEVER converted
without a configured factor, and a missing factor is reported, not guessed.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Mapping

# spoken word -> canonical unit
_SYNONYMS = {
    "pcs": "pcs", "pc": "pcs", "piece": "pcs", "pieces": "pcs", "nos": "pcs", "no": "pcs",
    "number": "pcs", "numbers": "pcs", "peesu": "pcs", "pees": "pcs",
    "box": "box", "boxes": "box", "carton": "box", "cartons": "box",
    "packet": "packet", "packets": "packet", "pkt": "packet", "pkts": "packet", "pack": "packet",
    "can": "can", "cans": "can", "tin": "can", "tins": "can",
    "dozen": "dozen", "dozens": "dozen",
    "roll": "roll", "rolls": "roll", "set": "set", "sets": "set", "pair": "pair", "pairs": "pair",
    "bag": "bag", "bags": "bag", "bundle": "bundle", "bundles": "bundle",
    "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg",
    "l": "l", "ltr": "l", "litre": "l", "litres": "l", "liter": "l", "liters": "l",
    "m": "m", "meter": "m", "meters": "m", "metre": "m", "metres": "m",
}

# Count-like words the rule parser may read next to a number.
COUNT_UNIT_WORDS = tuple(sorted(
    {word for word, unit in _SYNONYMS.items() if unit not in {"kg", "l", "m"}},
    key=len, reverse=True,
))


def canonical_unit(value: object) -> str | None:
    """"Boxes" -> "box"; an unknown word is kept (lower-cased) so it is reported, never dropped."""
    if not isinstance(value, str):
        return None
    word = " ".join(value.casefold().split()).strip(" .,-")
    if not word:
        return None
    return _SYNONYMS.get(word, word)


def same_unit(a: object, b: object) -> bool:
    left, right = canonical_unit(a), canonical_unit(b)
    return left is not None and left == right


@dataclass(frozen=True)
class ResolvedQuantity:
    status: str  # "ok" or "needs_conversion"
    spoken_quantity: Decimal
    spoken_unit: str | None
    base_unit: str
    base_quantity: Decimal | None = None
    converted: bool = False  # True when a configured factor was applied

    @property
    def spoken_text(self) -> str | None:
        """"1 box" -- only when a conversion happened, so the readback can show both."""
        if not self.converted or self.spoken_unit is None:
            return None
        return f"{self.spoken_quantity:g} {self.spoken_unit}"


def resolve_quantity(
    quantity: int | float | Decimal,
    spoken_unit: str | None,
    base_unit: str,
    conversions: Mapping[str, Decimal | int | float] | None = None,
) -> ResolvedQuantity:
    """
    conversions maps a canonical spoken unit to "base units per one spoken unit",
    e.g. {"box": 10} for a product counted in pcs. It must come from configured data.
    """
    spoken = Decimal(str(quantity))
    unit = canonical_unit(spoken_unit)

    # Nothing spoken, or the base unit itself: no conversion is involved.
    if unit is None or same_unit(unit, base_unit):
        return ResolvedQuantity("ok", spoken, unit, base_unit, base_quantity=spoken)

    factor = (conversions or {}).get(unit)
    if factor is not None and Decimal(str(factor)) > 0:
        return ResolvedQuantity(
            "ok", spoken, unit, base_unit,
            base_quantity=spoken * Decimal(str(factor)), converted=True,
        )
    return ResolvedQuantity("needs_conversion", spoken, unit, base_unit)
