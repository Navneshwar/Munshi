"""Turn spoken Tanglish into something the parser can read: digits, fractions, locations."""
import re

NUMBERS = {
    "onnu": 1, "oru": 1, "rendu": 2, "moonu": 3, "naalu": 4, "anju": 5, "aaru": 6,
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


# Chrome ta-IN speech gives Tamil script. Map the words the parser needs to the Tanglish it
# already reads. Inflected forms ("கோடவுன்ல") are listed whole so their -la/-ku marker survives.
# Team: a fluent speaker must check this list before the demo.
TAMIL = {
    # refused
    "கேட்டாரு": "kettaaru", "கேட்டார்": "kettaar", "கேட்டாங்க": "kettaanga",
    "கேக்குறாங்க": "kekkuraanga", "கேக்கறாங்க": "kekkuraanga", "இல்லை": "illai", "இல்ல": "illa",
    "விற்றேன்": "vithen", "விற்றோம்": "vithom", "விற்றது": "vithathu",
    "வாடிக்கையாளர்": "customer", "சப்ளையர்": "supplier", "புது": "pudhu",
    # move
    "எடுத்துட்டு வா": "eduthutu vaa", "எடுத்துட்டு வாங்க": "eduthutu vaa",
    "கொண்டு வா": "kondu vaa", "கொண்டு வாங்க": "kondu vaa",
    "மூவ்": "move",
    "இருந்து": "irundhu", "லருந்து": "-la irundhu", "லேருந்து": "-la irundhu",
    # shortage
    "தீர்ந்துடுச்சு": "theernduchu", "தீர்ந்துச்சு": "theernduchu", "தீர்ந்து போச்சு": "theerndhu pochu",
    # ask_stock
    "எவ்வளவு இருக்கு": "evlo irukku", "எவ்ளோ இருக்கு": "evlo irukku", "எவ்வளோ இருக்கு": "evlo irukku",
    "இருக்கா": "irukka",
    # briefing / send_order
    "இன்னைக்கு": "innaikku", "என்ன": "enna", "ஆர்டர்": "order", "பண்ணணும்": "pannanum",
    "அனுப்பு": "anuppu", "அனுப்புங்க": "anuppu",
    # add_item / sale / contacts / yes / no / forget
    "புது ஐட்டம்": "pudhu item", "ஆட் பண்ணு": "add pannu",
    "சரி": "sari", "சரியா": "sariya", "ஆமா": "aama", "ஓகே": "ok",
    "வேணாம்": "venaam", "வேண்டாம்": "vendam", "தப்பு": "thappu", "மறந்துடு": "maranthudu",
    # numbers and fractions
    "ஒன்னு": "onnu", "ஒண்ணு": "onnu", "ஒரு": "oru", "ரெண்டு": "rendu", "மூணு": "moonu", "நாலு": "naalu",
    "அஞ்சு": "anju", "ஐந்து": "anju", "ஆறு": "aaru", "ஏழு": "ezhu", "எட்டு": "ettu",
    "ஒன்பது": "ombodhu", "பத்து": "pathu", "ஐம்பது": "aimbadhu",
    "முக்கால்": "mukkal", "அரை": "arai", "கால்": "kaal",
    # locations (longest first is handled in tamil_to_latin)
    "கோடவுன்லருந்து": "godown-la irundhu", "கோடவுன்ல": "godown-la", "கோடவுனுக்கு": "godown-ku",
    "கோடவுன்": "godown", "குடோன்க்கு": "godown-ku", "குடோனுக்கு": "godown-ku",
    "கோடவுன்க்கு": "godown-ku", "ஸ்டோர்ல": "store-la", "ஸ்டோர்": "store",
    "ஷோகேஸ்லருந்து": "showcase-la irundhu", "ஷோகேஸ்ல": "showcase-la", "ஷோகேஸ்க்கு": "showcase-ku",
    "ஷோகேஸ்": "showcase", "முன்னாடி": "munnadi",
    # units and catalogue loanwords, so the matcher gets Latin item words
    "பாக்ஸ்": "box", "இன்ச்": "inch", "எம்எம்": "mm", "லிட்டர்": "litre", "கேன்": "can",
    "ட்ரக்": "truck", "டிரக்": "truck", "லாரி": "lorry", "ஏர்": "air", "ஆயில்": "oil",
    "ஃபில்டர்": "filter", "பில்டர்": "filter", "டீசல்": "diesel", "ஃபேன்": "fan", "பேன்": "fan",
    "பெல்ட்": "belt", "ஆங்கர்": "anchor", "போல்ட்": "bolt", "பில்ட்": "bolt",  # Chrome often hears "bolt" as பில்ட்
    "எல்போ": "elbow", "எல் போல": "elbow", "எல் போ": "elbow",
    "டீ": "tee", "பைப்": "pipe", "வால்வ்": "valve", "டேப்": "tape", "ஸ்க்ரூ": "screw",
    "கிளாம்ப்": "clamp", "பிளேடு": "blade", "பிரேக்": "brake", "கிரீஸ்": "grease",
    "கிளட்ச்": "clutch", "இன்ஜின்": "engine", "சிபிவிசி": "cpvc", "ஜிஐ": "GI",
    "சி பிவிசி": "cpvc", "சி பி வி சி": "cpvc", "பீஸ்": "piece", "பேஸ்": "piece",
    "பண்ணுங்க": "pannunga", "ப்ளீஸ்": "please",
}
_TAMIL_RE = re.compile("|".join(sorted(map(re.escape, TAMIL), key=len, reverse=True)))


# Letter-by-letter Tamil script -> English letters, for words not in TAMIL above, so the rules and the
# item matcher (which compare English letters) can still read them: "தீர்ந்துருச்சு" -> "theernthuruchchu".
_CONSONANTS = {
    "க": "k", "ங": "ng", "ச": "ch", "ஞ": "nj", "ட": "t", "ண": "n", "த": "th", "ந": "n", "ப": "p",
    "ம": "m", "ய": "y", "ர": "r", "ல": "l", "வ": "v", "ழ": "zh", "ள": "l", "ற": "r", "ன": "n",
    "ஜ": "j", "ஷ": "sh", "ஸ": "s", "ஹ": "h",
}
_VOWELS = {"அ": "a", "ஆ": "aa", "இ": "i", "ஈ": "ee", "உ": "u", "ஊ": "oo", "எ": "e", "ஏ": "e",
           "ஐ": "ai", "ஒ": "o", "ஓ": "o", "ஔ": "au"}
_VOWEL_SIGNS = {"ா": "aa", "ி": "i", "ீ": "ee", "ு": "u", "ூ": "oo", "ெ": "e", "ே": "e", "ை": "ai",
                "ொ": "o", "ோ": "o", "ௌ": "au"}
_PULLI = "்"  # the dot that removes a consonant's built-in "a"
_TAMIL_RUN = re.compile(r"[஀-௿]+")


def transliterate(word: str) -> str:
    out = []
    for i, ch in enumerate(word):
        nxt = word[i + 1] if i + 1 < len(word) else ""
        if ch == "ஃ":  # aytham: ஃப is the "f" in borrowed words (ஃபில்டர் = filter)
            continue
        if ch == "ப" and i > 0 and word[i - 1] == "ஃ":
            sound = "f"
        elif ch == "ச" and i == 0:
            sound = "s"  # at the start of a word ச is said "s" (சரி = sari, செல்வம் = Selvam)
        else:
            sound = _CONSONANTS.get(ch)
        if sound is not None:
            out.append(sound if nxt == _PULLI or nxt in _VOWEL_SIGNS else sound + "a")
        else:
            out.append(_VOWELS.get(ch) or _VOWEL_SIGNS.get(ch) or "")
    return "".join(out)


def tamil_to_latin(text: str) -> str:
    """Swap known Tamil-script words for Tanglish, then spell any other Tamil word in English letters."""
    text = _TAMIL_RE.sub(lambda m: f" {TAMIL[m.group(0)]} ", text)
    return " ".join(_TAMIL_RUN.sub(lambda m: transliterate(m.group(0)), text).split())


def normalise(text: str) -> str:
    """Replace Tamil/English number and fraction words with digits. Keeps the case of other words."""
    text = tamil_to_latin(text)

    def repl(m: re.Match) -> str:
        word = m.group(0).lower()
        if word in NUMBERS:
            return str(NUMBERS[word])
        return FRACTIONS.get(word, m.group(0))
    return re.sub(r"[A-Za-z]+", repl, text)


def normalize_alias(text: str) -> str:
    """Return the stable case- and whitespace-normalized form stored for catalogue aliases."""
    return " ".join(normalise(text).casefold().split())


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
