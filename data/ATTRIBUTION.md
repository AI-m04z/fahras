# Corpus attribution

`corpus.jsonl` holds 120 articles fetched from **Arabic Wikipedia**
(ar.wikipedia.org) on 11 December 2026 by `scripts/fetch_corpus.py`.

- Text is licensed **CC BY-SA 4.0** (https://creativecommons.org/licenses/by-sa/4.0/).
- Each record keeps its source page id and a `?curid=` link back to the article.
- Article bodies were converted from MediaWiki markup to plain text by
  `fahras/wikitext.py`; the transformation is lossy (tables, references and
  templates are dropped) but the prose is verbatim.
- Rebuild with `python scripts/fetch_corpus.py`. The script searches a fixed
  seed list, so the same run returns the same article set.

The MIT licence in `LICENSE` covers the code, not this text.
