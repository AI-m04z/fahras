"""Turn MediaWiki markup into readable plain text.

Kept deliberately small and testable: the corpus fetch needs clean prose, not
a full parser. Every rule below is covered by tests/test_wikitext.py, including
the nested cases that a single regex pass gets wrong.
"""
from __future__ import annotations

import re

_COMMENT = re.compile(r"<!--.*?-->", re.S)
_REF = re.compile(r"<ref[^>/]*/>|<ref[^>]*>.*?</ref>", re.S)
_TABLE = re.compile(r"\{\|.*?\|\}", re.S)
_TEMPLATE = re.compile(r"\{\{[^{}]*\}\}", re.S)
_FILE_LINK = re.compile(r"\[\[(?:ملف|صورة|File|Image|تصنيف|Category)\s*:[^\]]*\]\]", re.I)
_LINK_WITH_LABEL = re.compile(r"\[\[[^\]|]*\|([^\]]*)\]\]")
_LINK = re.compile(r"\[\[([^\]]*)\]\]")
_EXT_LINK = re.compile(r"\[(?:https?:)?//[^\s\]]+\s*([^\]]*)\]")
_EXT_LINK_BARE = re.compile(r"\[(?:https?:)?//[^\]]+\]")
_TAG = re.compile(r"</?[a-zA-Z][^>]*>")
_HEADING = re.compile(r"^=+\s*(.*?)\s*=+\s*$", re.M)
_QUOTES = re.compile(r"'{2,5}")
_WS = re.compile(r"[ \t\u00a0]+")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([،.:؛!؟,])")
_BLANK_LINES = re.compile(r"\n{3,}")


def clean(markup: str) -> str:
    """Return plain text for a MediaWiki page body."""
    text = _COMMENT.sub(" ", markup)
    text = _REF.sub(" ", text)
    # Tables before templates: a table may contain templates, never the reverse.
    for _ in range(4):
        new = _TABLE.sub(" ", text)
        if new == text:
            break
        text = new
    # Templates nest; a few passes peel the inner ones first.
    for _ in range(8):
        new = _TEMPLATE.sub(" ", text)
        if new == text:
            break
        text = new
    text = _FILE_LINK.sub(" ", text)
    text = _LINK_WITH_LABEL.sub(r"\1", text)
    text = _LINK.sub(r"\1", text)
    text = _EXT_LINK.sub(r"\1", text)
    text = _EXT_LINK_BARE.sub(" ", text)
    text = _HEADING.sub(r"\1", text)
    text = _TAG.sub(" ", text)
    text = _QUOTES.sub("", text)

    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        # Structural leftovers from tables and lists.
        if not stripped or stripped in {"|", "||", "-", "*", "#"}:
            continue
        if stripped.startswith(("|", "!", "|-")) and len(stripped) < 4:
            continue
        lines.append(stripped)
    text = "\n".join(lines)
    text = _WS.sub(" ", text)
    text = _SPACE_BEFORE_PUNCT.sub(r"\1", text)
    text = _BLANK_LINES.sub("\n\n", text)
    return text.strip()


def paragraphs(text: str) -> list[str]:
    """Split cleaned text into paragraphs of at least 40 characters."""
    return [p.strip() for p in text.split("\n\n") if len(p.strip()) >= 40]
