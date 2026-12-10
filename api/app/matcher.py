"""Find the catalogue item the owner meant, using rapidfuzz on names and aliases."""
from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .models import Item
from .normalise import sound

AUTO_SCORE, AUTO_GAP, MIN_SCORE = 85, 10, 60
MAX_CHOICES = 8  # "Edhu?" buttons; more than this is not readable on a phone
SHORTLIST_SIZE, SHORTLIST_SCORE = 10, 40  # wider net for the optional LLM pick


def _size_key(size: str | None) -> str:
    return (size or "").lower().replace(" ", "")


def _sounds(text: str) -> str:
    # Only longer words by sound: short ones collapse together ("belt", "bolt", "blade" all sound "plt").
    return " ".join(sound(w) if len(sound(w)) >= 4 else w for w in text.split())


def _score(query: str, candidate: str) -> float:
    """Spelling, or sound when spelling differs: Tamil speech gives "saalvent siment" for "solvent cement"."""
    return max(fuzz.token_set_ratio(query, candidate), fuzz.token_set_ratio(_sounds(query), _sounds(candidate)))


def _candidates(db: Session, size: str | None) -> list[Item]:
    items = db.scalars(select(Item).where(Item.status == "active").options(selectinload(Item.aliases))).all()
    if size:
        # Never swap a spoken size for another one: only items of that exact size compete.
        items = [i for i in items if _size_key(i.size) == _size_key(size)]
    return items


def _scored(items: list[Item], query: str) -> list[tuple[float, Item]]:
    # A single short word should not auto-resolve against a longer learned alias phrase
    # (for example, "seal" must not resolve to the alias "seal putty"). Product names
    # still provide the short-word candidates needed for clarification, such as "belt".
    short_single_word = len(query.split()) == 1 and len(query.strip()) <= 4
    return sorted(
        ((max(_score(query, c) for c in [i.name.lower(), *([] if short_single_word else [a.alias for a in i.aliases])]), i)
         for i in items),
        key=lambda pair: pair[0],
        reverse=True,
    )


def shortlist(db: Session, text: str, size: str | None = None) -> list[Item]:
    """The closest items, for the optional LLM to choose from (it may only pick one of these)."""
    return [i for s, i in _scored(_candidates(db, size), text.lower()) if s >= SHORTLIST_SCORE][:SHORTLIST_SIZE]


def match(db: Session, text: str, size: str | None = None) -> tuple[str, Item | None, list[Item]]:
    """Return ("auto", item, []) | ("choose", None, top3) | ("none", None, [])."""
    items = _candidates(db, size)
    query = text.lower()
    exact = [i for i in items if query in (i.name.lower(), *(a.alias for a in i.aliases))]
    if len(exact) == 1:
        return "auto", exact[0], []  # e.g. an alias learned after an "Edhu?" pick
    scored = [(s, i) for s, i in _scored(items, query) if s >= MIN_SCORE]
    if not scored:
        return "none", None, []
    best = scored[0][0]
    second = scored[1][0] if len(scored) > 1 else 0
    if best >= AUTO_SCORE and best - second >= AUTO_GAP:
        return "auto", scored[0][1], []
    # Top 3, plus any item as good as the 3rd: "cpvc" must offer tees and the pipe too, not only elbows.
    cut = scored[min(3, len(scored)) - 1][0]
    return "choose", None, [i for s, i in scored if s >= cut][:MAX_CHOICES]
