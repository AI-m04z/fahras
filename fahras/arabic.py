"""Arabic text handling: normalisation, tokenisation, light stemming.

The whole point of this module is that Arabic spelling is unstable in the wild.
The same word is written with or without hamza, with or without diacritics,
with teh marbuta or heh, with tatweel stretched across the page, and with
Arabic-Indic digits in one place and ASCII digits in another. An index built on
raw strings silently loses half of its matches. Everything here is a rule with
a test next to it.
"""
from __future__ import annotations

import re
import unicodedata

# Harakat, tanween, shadda, sukun, superscript alef, and the Quranic marks.
_DIACRITICS = re.compile(
    "[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u08d3-\u08ff]"
)
_TATWEEL = "\u0640"
_TOKEN = re.compile(
    r"[0-9A-Za-z\u0621-\u064a\u0660-\u0669\u06f0-\u06f9"
    r"\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u08d3-\u08ff\u0640]+"
)

# Letters that are written several ways for the same word.
_LETTER_MAP = {
    "\u0623": "\u0627",  # أ -> ا
    "\u0625": "\u0627",  # إ -> ا
    "\u0622": "\u0627",  # آ -> ا
    "\u0671": "\u0627",  # ٱ -> ا
    "\u0649": "\u064a",  # ى -> ي
    "\u0626": "\u064a",  # ئ -> ي
    "\u0624": "\u0648",  # ؤ -> و
    "\u0629": "\u0647",  # ة -> ه
    "\u06cc": "\u064a",  # Persian yeh
    "\u06a9": "\u0643",  # Persian kaf
    "\u067e": "\u0628",  # پ
    "\u0686": "\u062c",  # چ
    "\u0698": "\u0632",  # ژ
    "\u06af": "\u0643",  # گ
    "\u06a4": "\u0641",  # ڤ
}

_ARABIC_INDIC = {chr(0x0660 + i): str(i) for i in range(10)}
_EXTENDED_ARABIC_INDIC = {chr(0x06F0 + i): str(i) for i in range(10)}

_RAW_STOPWORDS = """
في من على إلى الي عن مع هذا هذه ذلك تلك التي الذي الذين اللاتي هو هي هم هن انا أنا
انت أنت انتم أنتِ نحن كان كانت يكون تكون كانوا قد لقد ثم أو او و لكن بل لا لم لن ما
ماذا متى اين أين كيف كم كل بعض غير بين عند منذ حتى ايضا أيضا كما حيث هناك هنا اي أي
اذا إذا قد كان هناك عليه عليها فيه فيها منه منها اليه إليه لها له به بها هم كما جدا
""".split()


# Filled in after normalize() is defined: the set has to be in the same form the
# tokeniser produces, otherwise على (alef maksura) never matches علي.
STOPWORDS: frozenset[str] = frozenset()


def normalize(token: str) -> str:
    """Fold one token to its matching form. Idempotent."""
    text = unicodedata.normalize("NFKC", token)
    text = text.replace(_TATWEEL, "")
    text = _DIACRITICS.sub("", text)
    out = []
    for ch in text:
        if ch in _ARABIC_INDIC:
            out.append(_ARABIC_INDIC[ch])
        elif ch in _EXTENDED_ARABIC_INDIC:
            out.append(_EXTENDED_ARABIC_INDIC[ch])
        elif ch in _LETTER_MAP:
            out.append(_LETTER_MAP[ch])
        elif ch == "\u0621":  # bare hamza carries no matching information
            continue
        else:
            out.append(ch.lower())
    return "".join(out)


STOPWORDS = frozenset(normalize(word) for word in _RAW_STOPWORDS)


def normalize_text(text: str) -> str:
    """Normalise a whole string, keeping whitespace as separators."""
    return " ".join(normalize(tok) for tok in _TOKEN.findall(text))


def tokens_with_spans(text: str) -> list[tuple[str, int, int]]:
    """Tokenise original text into (normalised token, start, end) triples.

    Offsets point into the *original* string so a snippet can highlight what
    the reader actually sees, not the folded form.
    """
    return [(normalize(m.group()), m.start(), m.end()) for m in _TOKEN.finditer(text)]


def tokenize(text: str) -> list[str]:
    return [tok for tok, _, _ in tokens_with_spans(text)]


def light_stem(token: str) -> str:
    """Strip the definite article and a few safe suffixes.

    Deliberately conservative: no single-letter prefixes (stripping ب from بيت
    gives يت, which is not a word) and no possessive ه (ساعته -> ساعت loses the
    noun). Everything here keeps at least three characters.
    """
    for prefix in ("وال", "بال", "كال", "فال", "لل", "ال"):
        if token.startswith(prefix) and len(token) - len(prefix) >= 3:
            token = token[len(prefix):]
            break
    for suffix in ("هما", "هم", "ها", "كم", "نا", "ات", "ون", "ين"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            token = token[: -len(suffix)]
            break
    return token


def is_stopword(token: str) -> bool:
    return token in STOPWORDS or len(token) <= 1
