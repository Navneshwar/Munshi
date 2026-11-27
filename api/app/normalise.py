"""Turn spoken Tanglish into something the parser can read: digits, fractions, locations."""
import re

NUMBERS = {
    "onnu": 1, "rendu": 2, "moonu": 3, "naalu": 4, "anju": 5, "aaru": 6,
    "ezhu": 7, "ettu": 8, "ombodhu": 9, "pathu": 10, "aimbadhu": 50,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twenty": 20, "fifty": 50,
}
FRACTIONS = {"kaal": "1/4", "arai": "1/2", "mukkal": "3/4", "half": "1/2", "quarter": "1/4"}

LOCATION_WORDS = {"godown": "godown", "store": "godown", "showcase": "showcase", "munnadi": "showcase"}
_LOC = r"(godown|store|showcase|munnadi)"
_FROM = [rf"\bfrom\s+(?:the\s+)?{_LOC}\b", rf"\b{_LOC}[\s-]*(?:la|le|lerndhu|lerundhu)\b", rf"\b{_LOC}\s+irundhu\b"]
_TO = [rf"\bto\s+(?:the\s+)?{_LOC}\b", rf"\b{_LOC}[\s-]*k?ku\b", r"\b(munnadi)\b"]

_UNITS = {"mm": "mm", "inch": "inch", "inches": "inch", "l": "L", "litre": "L", "liter": "L", "kg": "kg"}
SIZE_RE = re.compile(r"\b(\d+(?:\s*/\s*\d+)?)[\s-]*(mm|inches|inch|litre|liter|kg|l)\b", re.IGNORECASE)


def normalise(text: str) -> str:
    """Replace Tamil/English number and fraction words with digits. Keeps the case of other words."""
    def repl(m: re.Match) -> str:
        word = m.group(0).lower()
        if word in NUMBERS:
            return str(NUMBERS[word])
        return FRACTIONS.get(word, m.group(0))
    return re.sub(r"[A-Za-z]+", repl, text)


def find_size(text: str) -> tuple[str | None, str]:
    """Return ("3/4 inch", text without the size) or (None, text)."""
    m = SIZE_RE.search(text)
    if not m:
        return None, text
    num = re.sub(r"\s+", "", m.group(1))
    size = f"{num} {_UNITS[m.group(2).lower()]}"
    return size, text[: m.start()] + " " + text[m.end():]


def find_locations(text: str) -> tuple[str | None, str | None]:
    """Return (from, to). "godown-la irundhu" / "from godown" = from; "showcase-ku" / "to showcase" = to."""
    low = text.lower()

    def first(patterns):
        for p in patterns:
            m = re.search(p, low)
            if m:
                return LOCATION_WORDS[m.group(1)]
        return None

    frm, to = first(_FROM), first(_TO)
    if frm is None and to is None:
        # No markers: two bare mentions are read in speaking order.
        found = [LOCATION_WORDS[w] for w in re.findall(rf"\b{_LOC}\b", low)]
        if len(found) >= 2 and found[0] != found[1]:
            frm, to = found[0], found[1]
    return frm, to
