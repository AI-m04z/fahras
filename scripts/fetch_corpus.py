"""Fetch a small Arabic evaluation corpus from Arabic Wikipedia.

Rebuild with:  python scripts/fetch_corpus.py

Writes data/corpus.jsonl, one JSON object per article:
  {"id": <pageid>, "title": ..., "text": ..., "url": ..., "source": "ar.wikipedia.org"}

Article bodies arrive as MediaWiki markup and are cleaned by fahras.wikitext,
so the corpus is plain prose. Articles are CC BY-SA 4.0; see data/ATTRIBUTION.md.
Requests are spaced and retried on 429 so the script is polite and repeatable.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fahras.wikitext import clean  # noqa: E402

API = "https://ar.wikipedia.org/w/api.php"
UA = "fahras/1.0 (educational information-retrieval project; contact moaz1082005@gmail.com)"
OUT = Path(__file__).resolve().parent.parent / "data" / "corpus.jsonl"

SEEDS = [
    "القاهرة", "النيل", "الأهرامات", "الإسكندرية", "تاريخ مصر",
    "اللغة العربية", "الأدب العربي", "نجيب محفوظ", "الموسيقى العربية", "أم كلثوم",
    "السينما المصرية", "الفن الإسلامي", "الخط العربي", "الأزهر", "جامعة القاهرة",
    "الاقتصاد المصري", "السياحة في مصر", "قناة السويس", "الزراعة في مصر", "الطاقة الشمسية",
    "علم الفلك", "الرياضيات", "الطب", "الذكاء الاصطناعي", "علم الحاسوب",
    "الإنترنت", "قاعدة بيانات", "الروبوتات", "مترو القاهرة", "تلوث الهواء",
    "كرة القدم", "الأهلي المصري", "المتحف المصري", "وادي الملوك", "سيناء",
    "البحر الأحمر", "أسوان", "الأقصر", "المنصورة", "بورسعيد",
    "الفيوم", "دمياط", "أسيوط", "البحر المتوسط", "الفن القبطي",
    "الإسلام في مصر", "المطبخ المصري", "الحرف اليدوية", "الصحافة المصرية", "الجنيه المصري",
]

SEARCH_PER_SEED = 4
BATCH = 20
TARGET = 120
MIN_CHARS = 1200


def api(params: dict, tries: int = 5) -> dict:
    params = {**params, "format": "json", "formatversion": "2"}
    url = API + "?" + urllib.parse.urlencode(params)
    delay = 5.0
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=40) as fh:
                return json.loads(fh.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 503) or attempt == tries - 1:
                raise
            retry_after = exc.headers.get("Retry-After")
            wait = float(retry_after) if retry_after and retry_after.isdigit() else delay
            time.sleep(wait)
            delay = min(delay * 2, 60)
    raise RuntimeError("unreachable")


def search_titles(seed: str) -> list[str]:
    data = api({"action": "query", "list": "search", "srsearch": seed,
                "srlimit": SEARCH_PER_SEED, "srnamespace": 0})
    return [hit["title"] for hit in data.get("query", {}).get("search", [])]


def fetch_batch(titles: list[str]) -> list[dict]:
    data = api({"action": "query", "prop": "revisions", "rvprop": "content",
                "rvslots": "main", "titles": "|".join(titles), "redirects": 1})
    out = []
    for page in data.get("query", {}).get("pages", []):
        if page.get("missing"):
            continue
        try:
            markup = page["revisions"][0]["slots"]["main"]["content"]
        except (KeyError, IndexError):
            continue
        text = clean(markup)
        if len(text) < MIN_CHARS:
            continue
        out.append({
            "id": page["pageid"],
            "title": page["title"],
            "text": text,
            "url": "https://ar.wikipedia.org/?curid=%d" % page["pageid"],
            "source": "ar.wikipedia.org",
        })
    return out


def main() -> int:
    wanted: list[str] = []
    seen: set[str] = set()
    for seed in SEEDS:
        for title in search_titles(seed):
            if title not in seen:
                seen.add(title)
                wanted.append(title)
        time.sleep(1.0)
        print("\rtitles: %d" % len(wanted), end="", file=sys.stderr)

    articles: dict[str, dict] = {}
    for i in range(0, len(wanted), BATCH):
        for art in fetch_batch(wanted[i:i + BATCH]):
            articles.setdefault(art["title"], art)
        time.sleep(1.5)
        print("\rfetched: %d" % len(articles), end="", file=sys.stderr)

    picked = sorted(articles.values(), key=lambda a: a["title"])[:TARGET]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for art in picked:
            fh.write(json.dumps(art, ensure_ascii=False) + "\n")
    chars = sum(len(a["text"]) for a in picked)
    print("\nwrote %d articles, %d chars -> %s" % (len(picked), chars, OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
