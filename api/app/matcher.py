"""Find the catalogue item the owner meant, using rapidfuzz on names and aliases."""
from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .models import Item

AUTO_SCORE, AUTO_GAP, MIN_SCORE = 85, 10, 60


def _size_key(size: str | None) -> str:
    return (size or "").lower().replace(" ", "")


def match(db: Session, text: str, size: str | None = None) -> tuple[str, Item | None, list[Item]]:
    """Return ("auto", item, []) | ("choose", None, top3) | ("none", None, [])."""
    items = db.scalars(select(Item).options(selectinload(Item.aliases))).all()
    if size:
        # Never swap a spoken size for another one: only items of that exact size compete.
        items = [i for i in items if _size_key(i.size) == _size_key(size)]

    query = text.lower()
    exact = [i for i in items if query in (i.name.lower(), *(a.alias for a in i.aliases))]
    if len(exact) == 1:
        return "auto", exact[0], []  # e.g. an alias learned after an "Edhu?" pick
    scored = sorted(
        ((max(fuzz.token_set_ratio(query, c) for c in [i.name.lower(), *[a.alias for a in i.aliases]]), i) for i in items),
        key=lambda pair: pair[0],
        reverse=True,
    )
    scored = [(s, i) for s, i in scored if s >= MIN_SCORE]
    if not scored:
        return "none", None, []
    best = scored[0][0]
    second = scored[1][0] if len(scored) > 1 else 0
    if best >= AUTO_SCORE and best - second >= AUTO_GAP:
        return "auto", scored[0][1], []
    return "choose", None, [i for _, i in scored[:3]]
