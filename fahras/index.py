"""Inverted index with positions, built in pure Python.

Design notes that matter for the interview:

* Positions are stored per (term, document) so phrase queries and proximity
  scoring are possible without a second structure.
* Titles are indexed separately instead of duplicated into the body, so the
  title boost stays a scoring decision rather than a corpus decision.
* The index serialises to JSON. It is not committed to the repo (it is derived
  data); `python -m fahras.cli build` rebuilds it in a few seconds.
"""
from __future__ import annotations

import gzip
import json
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .arabic import is_stopword, light_stem, normalize, tokens_with_spans


@dataclass
class Document:
    id: int
    title: str
    url: str
    text: str
    source: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "url": self.url,
                "text": self.text, "source": self.source}


@dataclass
class Index:
    docs: dict[int, Document] = field(default_factory=dict)
    postings: dict[str, dict[int, list[int]]] = field(default_factory=dict)
    title_postings: dict[str, dict[int, list[int]]] = field(default_factory=dict)
    doc_len: dict[int, int] = field(default_factory=dict)
    avgdl: float = 0.0
    stem: bool = False
    stopwords: bool = True
    raw: bool = False

    # ---------------------------------------------------------------- build

    @classmethod
    def build(cls, docs: Iterable[Document], stem: bool = False,
              stopwords: bool = True, raw: bool = False) -> "Index":
        idx = cls(stem=stem, stopwords=stopwords, raw=raw)
        postings: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))
        title_postings: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))

        for doc in docs:
            idx.docs[doc.id] = doc
            body = idx.terms(doc.text)
            idx.doc_len[doc.id] = len(body)
            for pos, term in enumerate(body):
                postings[term][doc.id].append(pos)
            for pos, term in enumerate(idx.terms(doc.title)):
                title_postings[term][doc.id].append(pos)

        idx.postings = {t: dict(d) for t, d in postings.items()}
        idx.title_postings = {t: dict(d) for t, d in title_postings.items()}
        idx.avgdl = (sum(idx.doc_len.values()) / len(idx.doc_len)) if idx.doc_len else 0.0
        return idx

    def terms(self, text: str) -> list[str]:
        """Analysis chain applied to both documents and queries.

        `raw=True` is the control condition for the evaluation: whitespace
        tokens, lowercased, nothing folded. It exists so the ablation table in
        eval/results.md measures normalisation instead of asserting it.
        """
        if self.raw:
            return [t.strip(".,;:!?\u060c\u061b\u061f()\"\u00ab\u00bb[]")
                    .lower() for t in text.split() if t.strip()]
        out = []
        for token in (normalize(tok) for tok, _, _ in tokens_with_spans(text)):
            if not token:
                continue
            if self.stopwords and is_stopword(token):
                continue
            out.append(light_stem(token) if self.stem else token)
        return out

    # ----------------------------------------------------------- statistics

    @property
    def vocabulary(self) -> int:
        return len(self.postings)

    def document_frequency(self, term: str) -> int:
        return len(self.postings.get(term, ()))

    def idf(self, term: str) -> float:
        n = len(self.docs)
        df = self.document_frequency(term)
        return math.log(1.0 + (n - df + 0.5) / (df + 0.5))

    def top_terms(self, limit: int = 20) -> list[tuple[str, int]]:
        counts = Counter({t: len(d) for t, d in self.postings.items()})
        return counts.most_common(limit)

    # -------------------------------------------------------------- persist

    def save(self, path: str | Path) -> None:
        path = Path(path)
        payload = {
            "meta": {"stem": self.stem, "stopwords": self.stopwords,
                     "raw": self.raw, "avgdl": self.avgdl, "docs": len(self.docs)},
            "docs": [d.to_dict() for d in self.docs.values()],
            "doc_len": {str(k): v for k, v in self.doc_len.items()},
            "postings": self.postings,
            "title_postings": self.title_postings,
        }
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".gz":
            with gzip.open(path, "wb") as fh:
                fh.write(raw)
        else:
            path.write_bytes(raw)

    @classmethod
    def load(cls, path: str | Path) -> "Index":
        path = Path(path)
        if path.suffix == ".gz":
            with gzip.open(path, "rb") as fh:
                payload = json.loads(fh.read().decode("utf-8"))
        else:
            payload = json.loads(path.read_text(encoding="utf-8"))
        meta = payload["meta"]
        idx = cls(stem=meta["stem"], stopwords=meta["stopwords"],
                  raw=meta.get("raw", False), avgdl=meta["avgdl"])
        idx.docs = {d["id"]: Document(**d) for d in payload["docs"]}
        idx.doc_len = {int(k): v for k, v in payload["doc_len"].items()}
        idx.postings = {t: {int(k): v for k, v in d.items()}
                        for t, d in payload["postings"].items()}
        idx.title_postings = {t: {int(k): v for k, v in d.items()}
                              for t, d in payload["title_postings"].items()}
        return idx


def load_corpus(path: str | Path) -> list[Document]:
    docs = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            docs.append(Document(id=row["id"], title=row["title"], url=row["url"],
                                 text=row["text"], source=row.get("source", "")))
    return docs
