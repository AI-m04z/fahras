"""Command line entry point: build, search, serve, stats, eval."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .index import Index, load_corpus
from .search import Searcher

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "data" / "corpus.jsonl"
INDEX = ROOT / "data" / "index.json.gz"


def cmd_build(args: argparse.Namespace) -> int:
    docs = load_corpus(args.corpus)
    index = Index.build(docs, stem=args.stem, stopwords=not args.no_stopwords)
    index.save(args.out)
    size_mb = Path(args.out).stat().st_size / 1e6
    print("built index: %d docs, %d terms, %.1f tokens/doc, %.1f MB"
          % (len(index.docs), index.vocabulary, index.avgdl, size_mb))
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    index = Index.load(args.index)
    results = Searcher(index).search(args.query, k=args.k)
    if args.json:
        print(json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=2))
        return 0
    if not results:
        print("no results for: %s" % args.query)
        return 0
    for rank, result in enumerate(results, 1):
        plain = "".join(seg["text"] for seg in result.snippet)
        print("%2d. %s  (%.2f)" % (rank, result.title, result.score))
        print("    %s" % plain.replace("\n", " "))
        print("    %s" % result.url)
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    index = Index.load(args.index)
    print("documents      : %d" % len(index.docs))
    print("vocabulary     : %d" % index.vocabulary)
    print("avg doc length : %.1f tokens" % index.avgdl)
    print("stemming       : %s" % index.stem)
    print("stopwords      : %s" % index.stopwords)
    print("most frequent  : %s" % ", ".join(t for t, _ in index.top_terms(12)))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from .server import serve
    serve(index_path=args.index, port=args.port, open_browser=args.open)
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    from .evaluate import run
    return run(corpus=args.corpus, judgments=args.judgments)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fahras", description="Arabic search engine")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="build the index from the corpus")
    build.add_argument("--corpus", default=str(CORPUS))
    build.add_argument("--out", default=str(INDEX))
    build.add_argument("--stem", action="store_true", help="enable light stemming")
    build.add_argument("--no-stopwords", action="store_true")
    build.set_defaults(func=cmd_build)

    search = sub.add_parser("search", help="run a query")
    search.add_argument("query")
    search.add_argument("-k", type=int, default=10)
    search.add_argument("--index", default=str(INDEX))
    search.add_argument("--json", action="store_true")
    search.set_defaults(func=cmd_search)

    stats = sub.add_parser("stats", help="index statistics")
    stats.add_argument("--index", default=str(INDEX))
    stats.set_defaults(func=cmd_stats)

    serve = sub.add_parser("serve", help="start the web UI")
    serve.add_argument("--index", default=str(INDEX))
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--open", action="store_true")
    serve.set_defaults(func=cmd_serve)

    ev = sub.add_parser("eval", help="run the retrieval evaluation")
    ev.add_argument("--corpus", default=str(CORPUS))
    ev.add_argument("--judgments", default=str(ROOT / "eval" / "queries.json"))
    ev.set_defaults(func=cmd_eval)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
