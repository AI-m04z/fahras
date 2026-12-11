# فِهرِس · fahras

An Arabic search engine built from scratch: inverted index with positions, BM25 ranking, phrase and prefix matching, and a measured normalisation ablation.

![Search UI](docs/screenshots/search.png)

**The problem it solves.** Arabic is written inconsistently. The same word appears as `الأهرامات` and `الاهرامات`, `القاهرة` and `القاهره`, with and without diacritics, with tatweel stretched through it, with `١٩٥٢` in one document and `1952` in the next. Any index that matches raw strings loses those documents silently. This engine folds that variation before indexing and proves the difference with numbers instead of asserting it.

**Who would use it.** Anyone indexing Arabic content where a keyword search box is expected to work: a news archive, a document store, a catalogue, an internal wiki. The analysis layer is the reusable part; the index and ranker are small enough to embed.

## Results

`python -m fahras.cli eval` over 120 Arabic Wikipedia articles and 32 hand-judged queries, top 10 retrieved. The three rows differ **only** in the text analysis chain; BM25 constants, title weighting and phrase handling are identical.

| configuration | P@5 | P@10 | MRR@10 | nDCG@10 | queries with no result |
| --- | --- | --- | --- | --- | --- |
| naive (whitespace tokens) | 0.250 | 0.128 | 0.723 | 0.716 | 5 |
| **normalised (shipped)** | **0.325** | **0.162** | **1.000** | **0.996** | **0** |
| normalised + light stem | 0.325 | 0.162 | 1.000 | 0.997 | 0 |

The naive index fails to return anything at all for 5 of 32 queries, all of them ordinary Arabic spellings. Normalisation removes every zero-result query and moves mean reciprocal rank from 0.72 to 1.00 on this set. Full per-query table: [`eval/results.md`](eval/results.md).

Light stemming buys nothing here and costs nothing, so it stays off by default and stays available as a flag. That is the honest reading of the numbers.

## Quickstart

```bash
git clone <this repo> && cd fahras
python -m fahras.cli build      # ~5s, writes data/index.json.gz (2.6 MB)
python -m fahras.cli search "الاهرامات"
python -m fahras.cli serve --open   # web UI on http://127.0.0.1:8000
```

No dependencies. Python 3.10+, standard library only. Tests:

```bash
python -m unittest discover -s tests    # 63 tests, ~0.5s
```

Rebuild the corpus from Arabic Wikipedia (polite, rate-limited, reproducible):

```bash
python scripts/fetch_corpus.py
```

## Query syntax

| syntax | meaning |
| --- | --- |
| `الاهرامات` | normal search; hamza/alef/teh-marbuta/diacritics folded |
| `"تلوث الهواء"` or `«تلوث الهواء»` | phrase, adjacent tokens |
| `بورس*` | prefix expansion (capped at 60 terms, weighted 0.5) |
| `+تلوث +الهواء` | require every term |

## How it works

```
corpus.jsonl
    │  wikitext.clean()            MediaWiki markup → prose
    ▼
arabic.normalize()                 hamza/alef/teh-marbuta folding, diacritics,
    │                              tatweel, Arabic-Indic digits, NFKC
    ▼
tokenise with character spans      spans kept so snippets can highlight the
    │                              original text, not the folded form
    ▼
inverted index (positions)         term → doc → [positions]; titles indexed
    │                              separately as their own field
    ▼
BM25 (k1=1.2, b=0.75) + title boost ×3 + phrase bonus
    │
    ▼
snippets as segments, not HTML     the corpus is untrusted text; the front end
                                   never parses markup it did not build
```

### Design decisions worth arguing about

**Folding instead of stemming.** Arabic stemming (ISRI, light10) is where these projects usually go wrong: aggressive stemmers merge words that mean different things and hurt precision. Normalisation fixes the variation that actually breaks matching, and it is reversible and testable rule by rule. The ablation shows the recovery comes from folding, not from stemming.

**Positions in the index.** A phrase query has to know where words are, not just whether they occur. Storing positions costs index size (2.6 MB for 2.5M characters) and buys phrase search, the phrase bonus, and future proximity ranking.

**Snippets as segments.** Returning `<mark>` HTML from the server means trusting the corpus to be safe markup forever. The API returns `[{text, hit}]` and the client builds the DOM, so a document containing `<script>` is just text.

**No framework in the server.** `http.server` plus a 100-line router keeps the dependency list empty, which matters when the person reviewing this has to run it.

## Project layout

```
fahras/arabic.py       normalisation, tokenisation with spans, light stemmer, stopwords
fahras/wikitext.py     MediaWiki markup → plain prose
fahras/index.py        inverted index, statistics, JSON/gzip persistence
fahras/search.py       query parsing, BM25, phrase/prefix, snippets
fahras/evaluate.py     P@k, MRR, nDCG and the normalisation ablation
fahras/server.py       HTTP API + static file serving
fahras/cli.py          build / search / serve / stats / eval
web/                   RTL UI, no build step
tests/                 63 unit and integration tests
eval/queries.json      32 hand-judged queries
eval/results.md        generated evaluation report
```

## API

| endpoint | returns |
| --- | --- |
| `GET /api/search?q=...&k=10` | ranked results with snippet segments and timing |
| `GET /api/doc/<id>` | full cleaned text of one document |
| `GET /api/stats` | document count, vocabulary, average length |

## Limits

- 120 documents. The index is a linear build over the corpus, in memory, and would need sharding and an on-disk format past a few hundred thousand documents.
- No relevance feedback, no synonyms, no transliteration: `Cairo` will not find `القاهرة`.
- The corpus is encyclopedic prose. Search quality on short text (tweets, product titles) is untested, and short documents are exactly where BM25's length normalisation is weakest.
- Light stemming is deliberately conservative, so `كتابات` and `كاتب` still do not meet.

## Licence

Code MIT. Corpus text from Arabic Wikipedia under CC BY-SA 4.0, see [`data/ATTRIBUTION.md`](data/ATTRIBUTION.md).
