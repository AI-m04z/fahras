"""Retrieval evaluation: normalisation ablation over hand-judged queries.

The claim this project makes is not "BM25 works" — that is known. The claim is
that Arabic surface variation costs a naive index real recall, and that folding
it before indexing recovers that recall. So the same scorer runs over three
indexes that differ only in the analysis chain:

    naive            whitespace tokens, lowercased, nothing folded
    normalised       hamza/alef/teh-marbuta/diacritic folding, stopwords dropped
    normalised+stem  the above plus light prefix/suffix stripping

Everything else (BM25 constants, title weight, phrase handling) is identical,
so the difference in the table is attributable to analysis.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from .index import Index, load_corpus
from .search import Searcher

K = 10


def precision_at(ranked: list[str], relevant: set[str], k: int) -> float:
    if k == 0:
        return 0.0
    hits = sum(1 for title in ranked[:k] if title in relevant)
    return hits / k


def reciprocal_rank(ranked: list[str], relevant: set[str]) -> float:
    for rank, title in enumerate(ranked, 1):
        if title in relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at(ranked: list[str], relevant: set[str], k: int) -> float:
    dcg = sum(1.0 / math.log2(i + 1)
              for i, title in enumerate(ranked[:k], 1) if title in relevant)
    ideal = sum(1.0 / math.log2(i + 1)
                for i in range(1, min(len(relevant), k) + 1))
    return dcg / ideal if ideal else 0.0


def evaluate_config(index: Index, judgments: list[dict]) -> dict:
    searcher = Searcher(index)
    per_query = []
    for item in judgments:
        results = searcher.search(item["query"], k=K)
        ranked = [r.title for r in results]
        relevant = set(item["relevant"])
        per_query.append({
            "query": item["query"],
            "ranked": ranked,
            "relevant": sorted(relevant),
            "p5": precision_at(ranked, relevant, 5),
            "p10": precision_at(ranked, relevant, 10),
            "mrr": reciprocal_rank(ranked, relevant),
            "ndcg": ndcg_at(ranked, relevant, K),
            "empty": not ranked,
        })
    count = len(per_query) or 1
    return {
        "p5": sum(q["p5"] for q in per_query) / count,
        "p10": sum(q["p10"] for q in per_query) / count,
        "mrr": sum(q["mrr"] for q in per_query) / count,
        "ndcg": sum(q["ndcg"] for q in per_query) / count,
        "empty": sum(1 for q in per_query if q["empty"]),
        "per_query": per_query,
    }


def _table(summary: dict[str, dict]) -> str:
    lines = ["| configuration | P@5 | P@10 | MRR@10 | nDCG@10 | queries with no result |",
             "| --- | --- | --- | --- | --- | --- |"]
    for name, row in summary.items():
        lines.append("| %s | %.3f | %.3f | %.3f | %.3f | %d |"
                     % (name, row["p5"], row["p10"], row["mrr"], row["ndcg"], row["empty"]))
    return "\n".join(lines)


def run(corpus: str | Path, judgments: str | Path) -> int:
    docs = load_corpus(corpus)
    judged = json.loads(Path(judgments).read_text(encoding="utf-8"))["queries"]
    known = {d.title for d in docs}
    missing = {t for item in judged for t in item["relevant"] if t not in known}
    if missing:
        raise SystemExit("judged titles not in corpus: %s" % sorted(missing))

    configs = {
        "naive": Index.build(docs, raw=True, stopwords=False),
        "normalised": Index.build(docs),
        "normalised+stem": Index.build(docs, stem=True),
    }
    summary = {name: evaluate_config(idx, judged) for name, idx in configs.items()}

    print("corpus: %d documents, %d judged queries\n" % (len(docs), len(judged)))
    print(_table(summary))
    print()
    best = summary["normalised"]
    misses = [q for q in best["per_query"] if q["mrr"] == 0.0]
    print("normalised config: %d/%d queries put a relevant document first"
          % (sum(1 for q in best["per_query"] if q["mrr"] == 1.0), len(best["per_query"])))
    if misses:
        print("no relevant document in the top 10 for:")
        for q in misses:
            print("  - %s (top: %s)" % (q["query"], q["ranked"][0] if q["ranked"] else "nothing"))

    out = Path(judgments).with_name("results.md")
    lines = ["# Retrieval evaluation", "",
             "`python -m fahras.cli eval` regenerates this file.", "",
             "Corpus: %d articles, %d hand-judged queries, top 10 retrieved." % (len(docs), len(judged)),
             "", "## Ablation", "", _table(summary), "",
             "## Where the naive index loses", ""]
    for q in summary["naive"]["per_query"]:
        if q["mrr"] == 0.0 and summary["normalised"]["per_query"][
                summary["naive"]["per_query"].index(q)]["mrr"] > 0.0:
            lines.append("- **%s**: naive found nothing relevant, normalised ranked a hit at %.2f"
                         % (q["query"], summary["normalised"]["per_query"][
                             summary["naive"]["per_query"].index(q)]["mrr"]))
    lines += ["", "## Per query, shipped configuration", "",
              "| query | first relevant at | P@5 | nDCG@10 | top result |",
              "| --- | --- | --- | --- | --- |"]
    for q in best["per_query"]:
        rank = next((i for i, t in enumerate(q["ranked"], 1) if t in set(q["relevant"])), None)
        lines.append("| %s | %s | %.2f | %.2f | %s |"
                     % (q["query"], rank or "—", q["p5"], q["ndcg"],
                        q["ranked"][0] if q["ranked"] else "—"))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\nwrote %s" % out)
    return 0
