"""Decide whether an utterance answers the question Munshi just asked.

Pure module. The caller passes the independently parsed new utterance, the slots
saved with Munshi's last clarification, and one fact only the database can give:
whether the new item phrase resolves to a catalogue product.

Rule: a new utterance is interpreted on its own first. Old context is merged in
only when the new utterance is a genuine answer, i.e. it supplies a slot the
previous clarification was still missing. Otherwise it is a new topic.
"""
from __future__ import annotations

# Slots each legacy intent still needs before Munshi can act or propose.
REQUIRED_SLOTS: dict[str, tuple[str, ...]] = {
    "ask_stock": ("item",),
    "shortage": ("item",),
    "refused": ("item",),
    "move": ("item", "qty", "from", "to"),
    "sale": ("item", "qty"),
    "receive_stock": ("item", "qty", "unit_cost"),
    "record_payment": ("amount_inr", "method", "party"),
    "ask_balance": ("party",),
    "set_credit_policy": ("customer", "policy_type", "amount_inr"),
    "send_order": ("supplier",),
    "add_item": ("item",),
    "add_customer": ("contact_name",),
    "add_supplier": ("contact_name",),
}

# Keys that describe transport/bookkeeping, never language slots.
_META_KEYS = {
    "voice_turn_id", "response", "canonical_interpretation", "orchestration_status",
    "orchestration_warnings", "approval_response", "staged_operation_ids", "reason",
}


def clean_prior(slots: object) -> dict | None:
    """Prior clarification slots without transport metadata, or None if unusable."""
    if not isinstance(slots, dict):
        return None
    inner = slots.get("extracted") if isinstance(slots.get("extracted"), dict) else slots
    cleaned = {key: value for key, value in inner.items() if key not in _META_KEYS}
    return cleaned if cleaned.get("intent") in REQUIRED_SLOTS else None


def _filled(parsed: dict, slot: str) -> bool:
    if slot == "party":
        return bool(parsed.get("customer") or parsed.get("supplier"))
    if slot == "item":
        return bool(parsed.get("item") or parsed.get("item_id"))
    return parsed.get(slot) is not None


def missing_slots(prior: dict) -> list[str]:
    return [slot for slot in REQUIRED_SLOTS.get(prior.get("intent"), ()) if not _filled(prior, slot)]


def supplies_missing_slot(new: dict, missing: list[str], *, item_resolves: bool) -> bool:
    for slot in missing:
        if slot == "item":
            # Free text is not an item. It counts only if the catalogue recognises it.
            if item_resolves and (new.get("item") or new.get("item_id")):
                return True
        elif _filled(new, slot):
            return True
    return False


def apply_follow_up(new: dict, prior: dict | None, *, item_resolves: bool, explicit_item: bool = False) -> dict:
    """Return `new` unchanged for a new topic, or `new` merged onto `prior` for a real answer."""
    if prior is None:
        return new
    missing = missing_slots(prior)
    if not missing:
        return new
    if new.get("intent") not in ("unknown", prior["intent"]):
        return new  # a different, understood request is a new topic
    if not (explicit_item or supplies_missing_slot(new, missing, item_resolves=item_resolves)):
        return new

    merged = dict(prior)
    for key, value in new.items():
        if key != "intent" and value is not None:
            merged[key] = value
    if new.get("qty") is not None:
        merged["unit"] = new.get("unit")  # a new quantity brings its own unit (or none)
    merged["intent"] = prior["intent"]
    return merged
