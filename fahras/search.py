"""BM25 ranking, phrase and prefix matching, and snippet extraction.

Scoring is BM25 over the body plus a separately indexed title field, which is
weighted because a term in the title says far more about the document than the
same term buried in a paragraph. Snippets are returned as segments with a hit
flag rather than as HTML: the corpus is untrusted text and the front end should
never be handed markup it has to trust.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .arabic import is_stopword, light_stem, normalize, tokens_with_spans
from .index import Index

K1 = 1.2
B = 0.75
TITLE_WEIGHT = 3.0
PHRASE_WEIGHT = 1.5
PREFIX_WEIGHT = 0.5
MAX_PREFIX_EXPANSIONS = 60

_QUOTED = re.compile(r"[\"«]([^\"»]+)[\"»]")


@dataclass
class SearchResult:
    doc_id: int
    title: str
    url: str
    score: float
    matched_terms: list[str]
    snippet: list[dict]

    def to_dict(self) -> dict:
        return {"doc_id": self.doc_id, "title": self.title, "url": self.url,
                "score": round(self.score, 4),
                "matched_terms": self.matched_terms, "snippet": self.snippet}


def parse_query(raw: str) -> tuple[list[tuple[str, bool]], list[list[str]], bool]:
    """Split a raw query into (term, is_prefix) pairs, phrases, and an AND flag.

    Supports "..." / «...» for phrases and a trailing * for prefixes. A + on any
    term turns the query into an AND query.
    """
    phrases: list[list[str]] = []
    for match in _QUOTED.finditer(raw):
        tokens = [normalize(t) for t, _, _ in tokens_with_spans(match.group(1))]
        tokens = [t for t in tokens if t]
        if tokens:
            phrases.append(tokens)
    remainder = _QUOTED.sub(" ", raw)

    require_all = "+" in remainder
    terms: list[tuple[str, bool]] = []
    for tok in remainder.replace("+", " ").split():
        is_prefix = tok.endswith("*")
        tok = normalize(tok.rstrip("*"))
        if not tok:
            continue
        terms.append((tok, is_prefix))
    return terms, phrases, require_all


class Searcher:
    def __init__(self, index: Index):
        self.index = index

    # ------------------------------------------------------------- analysis

    def analyse(self, terms: Iterable[tuple[str, bool]]) -> list[tuple[str, bool]]:
        """Apply the index's analysis chain to query terms, keeping the prefix flag."""
        out: list[tuple[str, bool]] = []
        for token, is_prefix in terms:
            if not token:
                continue
            if self.index.stopwords and is_stopword(token):
                continue
            folded = light_stem(token) if self.index.stem else token
            out.append((folded, is_prefix))
        return out

    def _expand_prefix(self, prefix: str) -> list[str]:
        matches = [t for t in self.index.postings if t.startswith(prefix)]
        matches.sort(key=lambda t: -len(self.index.postings[t]))
        return matches[:MAX_PREFIX_EXPANSIONS]

    # -------------------------------------------------------------- scoring

    def _term_score(self, term: str, weight: float = 1.0) -> dict[int, float]:
        idx = self.index
        idf = idx.idf(term)
        if idf <= 0:
            return {}
        scores: dict[int, float] = {}
        for doc_id, positions in idx.postings.get(term, {}).items():
            tf = len(positions)
            dl = idx.doc_len.get(doc_id, 1)
            denom = tf + K1 * (1 - B + B * dl / idx.avgdl if idx.avgdl else 1)
            scores[doc_id] = weight * idf * (tf * (K1 + 1)) / denom
        for doc_id, positions in idx.title_postings.get(term, {}).items():
            tf = len(positions)
            title = weight * TITLE_WEIGHT * idf * (tf * (K1 + 1)) / (tf + K1)
            scores[doc_id] = scores.get(doc_id, 0.0) + title
        return scores

    def _positions(self, term: str, field: str = "body") -> dict[int, set[int]]:
        """Postings for a term, tolerating a missing or extra definite article.

        A phrase typed with ال has to match the same phrase written without it,
        because Arabic writers do not agree on where the article belongs inside
        a name. Positions are merged per variant.
        """
        variants = [term]
        if term.startswith("ال") and len(term) > 4:
            variants.append(term[2:])
        elif not term.startswith("ال"):
            variants.append("ال" + term)
        table = self.index.title_postings if field == "title" else self.index.postings
        merged: dict[int, set[int]] = {}
        for variant in variants:
            for doc_id, positions in table.get(variant, {}).items():
                merged.setdefault(doc_id, set()).update(positions)
        return merged

    def _phrase_docs(self, phrase: list[str], field: str = "body") -> dict[int, int]:
        """Documents containing the phrase, with its occurrence count."""
        if not phrase:
            return {}
        postings = [self._positions(t, field) for t in phrase]
        if any(not p for p in postings):
            return {}
        candidates = set(postings[0])
        for p in postings[1:]:
            candidates &= set(p)
        hits: dict[int, int] = {}
        for doc_id in candidates:
            count = 0
            for start in postings[0][doc_id]:
                if all(start + offset in postings[offset].get(doc_id, set())
                       for offset in range(1, len(phrase))):
                    count += 1
            if count:
                hits[doc_id] = count
        return hits

    # ---------------------------------------------------------------- search

    def search(self, raw_query: str, k: int = 10, snippet: bool = True) -> list[SearchResult]:
        terms, phrases, require_all = parse_query(raw_query)
        analysed = self.analyse(terms)
        if not analysed and not phrases:
            return []

        scores: dict[int, float] = {}
        matched: dict[int, set[str]] = {}
        per_term: list[set[int]] = []

        for term, is_prefix in analysed:
            if len(term) < 2 and not any(ch.isdigit() for ch in term):
                continue
            expansion = self._expand_prefix(term) if is_prefix else []
            if expansion:
                docs_here: set[int] = set()
                for expanded in expansion:
                    for doc_id, value in self._term_score(expanded, PREFIX_WEIGHT).items():
                        scores[doc_id] = scores.get(doc_id, 0.0) + value
                        docs_here.add(doc_id)
                        matched.setdefault(doc_id, set()).add(expanded)
                per_term.append(docs_here)
                continue
            contribution = self._term_score(term)
            docs_here = set(contribution)
            for doc_id, value in contribution.items():
                scores[doc_id] = scores.get(doc_id, 0.0) + value
                matched.setdefault(doc_id, set()).add(term)
            per_term.append(docs_here)

        for phrase in phrases:
            hits = self._phrase_docs(phrase)
            in_title = self._phrase_docs(phrase, field="title")
            weight = PHRASE_WEIGHT * sum(self.index.idf(t) for t in phrase)
            for doc_id, count in hits.items():
                bonus = TITLE_WEIGHT if doc_id in in_title else 1.0
                scores[doc_id] = scores.get(doc_id, 0.0) + weight * min(count, 3) * bonus
                matched.setdefault(doc_id, set()).update(phrase)
            per_term.append(set(hits))

        if require_all and per_term:
            allowed = set.intersection(*per_term)
            scores = {d: s for d, s in scores.items() if d in allowed}

        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
        results = []
        for doc_id, score in ranked:
            doc = self.index.docs[doc_id]
            results.append(SearchResult(
                doc_id=doc_id, title=doc.title, url=doc.url, score=score,
                matched_terms=sorted(matched.get(doc_id, ())),
                snippet=self.snippet(doc.text, matched.get(doc_id, set())) if snippet else [],
            ))
        return results

    # --------------------------------------------------------------- snippet

    def snippet(self, text: str, terms: set[str], width: int = 28) -> list[dict]:
        """Return the densest window of `width` tokens as marked segments."""
        spans = tokens_with_spans(text)
        if not spans or not terms:
            head = text[:220].strip()
            return [{"text": head, "hit": False}] if head else []

        def hit(token: str) -> bool:
            folded = light_stem(token) if self.index.stem else token
            return folded in terms

        flags = [hit(token) for token, _, _ in spans]
        best_start, best_score = 0, -1
        running = 0
        for i, flag in enumerate(flags):
            running += 1 if flag else 0
            if i >= width:
                running -= 1 if flags[i - width] else 0
            if i >= width - 1 and running > best_score:
                best_score, best_start = running, i - width + 1
        if best_score <= 0:
            best_start = 0
        best_start = max(0, best_start)
        window = spans[best_start:best_start + width]
        if not window:
            return [{"text": text[:220], "hit": False}]

        start_char = window[0][1]
        end_char = window[-1][2]
        segments: list[dict] = []
        cursor = start_char
        if start_char > 0:
            segments.append({"text": "… ", "hit": False})
            cursor = start_char
        for i, (_, s, e) in enumerate(window):
            if s > cursor:
                segments.append({"text": text[cursor:s], "hit": False})
            segments.append({"text": text[s:e], "hit": flags[best_start + i]})
            cursor = e
        if end_char < len(text):
            segments.append({"text": " …", "hit": False})
        return [seg for seg in segments if seg["text"]]
