# """Deterministic recognition of an explicit owner approval or rejection.

# This module is pure: no database, no LLM, no business state. It answers one
# question: "is this whole utterance nothing but a yes or a no?"

# An utterance is an explicit response only when EVERY word in it is either
#   * a polarity word  (approve: sari, aamam, yes, confirm ...  reject: vendaam, cancel, illa ...), or
#   * a harmless filler (pannu, move, please, sir ...),
# and all polarity words agree. Anything else -- a question, an extra topic, a
# mixed yes+no, a negated verb next to an approval -- returns None, so the
# sentence is interpreted normally and nothing is approved by accident.

# The caller must still check that a proposal is actually pending.
# """
# from __future__ import annotations

# import re
# import unicodedata

# APPROVE = "approve"
# REJECT = "reject"

# # Tamil letters are listed explicitly: \w does not reliably cover Tamil vowel signs.
# _TOKEN_RE = re.compile(r"[a-z0-9஀-௿]+")

# _APPROVE_WORDS = frozenset({
#     # English
#     "yes", "yeah", "yep", "ok", "okay", "confirm", "confirmed", "approve", "approved",
#     "proceed", "goahead", "doit",
#     # Tanglish
#     "sari", "seri", "saringa", "aama", "aamam", "aamaam", "aamaa", "ama", "aamanga",
#     # Tamil script
#     "சரி", "சரிங்க", "ஆம்", "ஆமாம்", "ஆமா", "ஆமாங்க", "ஓகே", "ஒகே", "கன்பார்ம்",
# })

# _REJECT_WORDS = frozenset({
#     # English
#     "no", "nope", "cancel", "cancelled", "reject", "rejected", "stop",
#     # Tanglish
#     "venaam", "venam", "vendam", "vendaam", "venda", "vendaanga", "illa", "illai",
#     # a negated "do it" is a rejection word, so "sari pannaadha" is ambiguous, not an approval
#     "pannaadha", "pannadha", "pannaathe", "pannaadhinga", "pannathinga",
#     # Tamil script
#     "வேண்டாம்", "வேணாம்", "வேண்டாங்க", "இல்லை", "இல்ல", "கேன்சல்", "நிறுத்து",
#     "பண்ணாத", "பண்ணாதே", "பண்ணாதீங்க",
# })

# # Words that carry no decision of their own: "sari, move pannu", "cancel pannunga please".
# _FILLER_WORDS = frozenset({
#     "move", "do", "it", "please", "pls", "da", "sir", "anna", "ayya", "ippo", "now", "then",
#     "pannu", "pannunga", "panunga", "pannungka", "pannidu", "pannidunga", "podu", "podunga",
#     "seiyunga", "seyyunga",
#     "பண்ணு", "பண்ணுங்க", "பண்ணிடு", "பண்ணிடுங்க", "போடு", "போடுங்க", "செய்", "செய்யுங்க",
#     "மூவ்", "ப்ளீஸ்", "இப்போ", "அண்ணா", "சார்", "ஐயா",
# })

# _PHRASES = (("go ahead", "goahead"), ("do it", "doit"))


# def classify_response(text: str) -> str | None:
#     """Return "approve", "reject" or None. Never consults an LLM and never raises."""
#     if not isinstance(text, str):
#         return None
#     value = unicodedata.normalize("NFKC", text).casefold()
#     # A question is not a decision: "what does approve mean?", "sari-ya?".
#     if "?" in value or "？" in value:
#         return None
#     tokens = _TOKEN_RE.findall(value)
#     if not tokens:
#         return None
#     joined = " " + " ".join(tokens) + " "
#     for phrase, merged in _PHRASES:
#         joined = joined.replace(f" {phrase} ", f" {merged} ")
#     tokens = joined.split()

#     approve = reject = False
#     for token in tokens:
#         if token in _APPROVE_WORDS:
#             approve = True
#         elif token in _REJECT_WORDS:
#             reject = True
#         elif token not in _FILLER_WORDS:
#             return None  # any other word means this sentence says something else
#     if approve == reject:  # neither, or both: not an explicit decision
#         return None
#     return APPROVE if approve else REJECT

"""Classify spoken responses to pending Munshi approval proposals.

Returns:
    "approve" - explicit approval
    "reject"  - explicit rejection
    None      - ambiguous, unrelated, or mixed response
"""

from __future__ import annotations

import re
import unicodedata

# Explicit approval words and phrases.
_APPROVE_WORDS = {
    # English
    "yes",
    "yeah",
    "yep",
    "yup",
    "sure",
    "okay",
    "ok",
    "confirm",
    "confirmed",
    "approve",
    "approved",
    "proceed",
    "do",
    "execute",
    "go",
    "correct",
    "right",

    # Tanglish
    "sari",
    "seri",
    "aama",
    "aamam",
    "ama",
    "amam",
    "aah",
    "haan",
    "sariy",
    
    # Tamil
    "சரி",
    "ஆமா",
    "ஆமாம்",
    "ஆம்",
    "செய்",
    "செய்யுங்கள்",
    "செய்துவிடு",
}

# Explicit rejection words and phrases.
_REJECT_WORDS = {
    # English
    "no",
    "nope",
    "nah",
    "cancel",
    "cancelled",
    "canceled",
    "reject",
    "rejected",
    "deny",
    "stop",
    "dont",
    "don't",
    "not",
    "wait",
    "abort",

    # Tanglish
    "vendam",
    "vendaam",
    "venaam",
    "venam",
    "illa",
    "illai",
    "vena",
    "niruthu",

    # Tamil
    "வேண்டாம்",
    "இல்லை",
    "நிறுத்து",
    "நிறுத்துங்கள்",
    "ரத்து",
    "ரத்துசெய்",
}

# Harmless command words that may accompany an explicit approval.
# These words do not independently indicate approval.
_APPROVAL_FILLERS = {
    # English
    "it",
    "this",
    "that",
    "now",
    "please",
    "the",
    "action",
    "move",
    "transfer",
    "do",
    "make",
    "happen",
    "ahead",
    "sir",
    "சார்",

    # Tanglish
    "pannu",
    "pannunga",
    "panunga",
    "panru",
    "sei",
    "seiyunga",
    "senjidu",
    "senjunga",

    # Tamil
    "பண்ணு",
    "பண்ணுங்க",
    "செய்",
    "செய்யுங்க",
    "செய்யுங்கள்",
    "இப்போ",
    "இப்போது",
    "மாற்று",
    "மாத்து",
    "பண்ணிடு",
}

# Words that indicate uncertainty or a question.
_UNCERTAINTY_WORDS = {
    "maybe",
    "perhaps",
    "probably",
    "think",
    "thinking",
    "whether",
    "should",
    "can",
    "could",
    "would",
    "what",
    "why",
    "how",
    "என்ன",
    "ஏன்",
    "வேண்டுமா",
    "சரியா",
}


def _normalize(text: str) -> str:
    """Normalize text while preserving Tamil and English words."""
    text = unicodedata.normalize("NFKC", text or "")
    text = text.casefold().strip()

    # Remove common punctuation and normalize whitespace.
    text = re.sub(r"[^\w\s஀-௿]", " ", text, flags=re.UNICODE)  # keep Tamil vowel signs/virama
    text = re.sub(r"\s+", " ", text).strip()

    return text


def _tokens(text: str) -> list[str]:
    """Split normalized text into tokens."""
    return _normalize(text).split()


def classify_response(text: str) -> str | None:
    """Classify an owner's response to a pending proposal.

    Approval/rejection is accepted only when the complete response
    consists of recognized approval/rejection words and harmless
    command fillers.

    Mixed, uncertain, or unrecognized responses are not classified.
    """
    words = _tokens(text)

    if not words or "?" in (text or ""):
        return None

    word_set = set(words)

    # Questions and uncertainty must never trigger an action.
    if word_set & _UNCERTAINTY_WORDS:
        return None

    has_approval = bool(word_set & _APPROVE_WORDS)
    has_rejection = bool(word_set & _REJECT_WORDS)

    # Contradictory responses are ambiguous.
    if has_approval and has_rejection:
        return None

    # Every token must be recognized. This prevents an unrelated
    # sentence containing "yes" or "no" from approving/rejecting.
    allowed_words = (
        _APPROVE_WORDS
        | _REJECT_WORDS
        | _APPROVAL_FILLERS
    )

    if not all(word in allowed_words for word in words):
        return None

    if has_approval:
        return "approve"

    if has_rejection:
        return "reject"

    return None
