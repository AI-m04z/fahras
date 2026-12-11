import json
import tempfile
import unittest
from pathlib import Path

from fahras.index import Document, Index
from fahras.search import Searcher, parse_query


def corpus() -> list[Document]:
    return [
        Document(1, "النيل", "u1", "نهر النيل أطول نهر في العالم ويمر بالقاهرة ويمر بأسوان."),
        Document(2, "القاهرة", "u2", "القاهرة عاصمة مصر وأكبر مدنها، وفيها مترو القاهرة."),
        Document(3, "الأهرامات", "u3", "أهرام الجيزة تقع غرب القاهرة، وبناء الأهرامات استغرق سنوات."),
        Document(4, "الزراعة", "u4", "الزراعة في مصر تعتمد على مياه النيل."),
        Document(5, "مترو", "u5", "مترو القاهرة شبكة نقل سريع."),
    ]


class IndexTest(unittest.TestCase):
    def setUp(self):
        self.index = Index.build(corpus())

    def test_documents_and_vocabulary(self):
        self.assertEqual(len(self.index.docs), 5)
        self.assertIn("القاهره", self.index.postings)

    def test_positions_are_recorded(self):
        positions = self.index.postings["القاهره"][2]
        self.assertEqual(len(positions), 2)
        self.assertEqual(positions, sorted(positions))

    def test_average_document_length(self):
        lengths = [len(self.index.terms(d.text)) for d in corpus()]
        self.assertAlmostEqual(self.index.avgdl, sum(lengths) / len(lengths))

    def test_document_frequency_and_idf(self):
        self.assertEqual(self.index.document_frequency("القاهره"), 3)
        rare = self.index.idf("اسوان")
        common = self.index.idf("القاهره")
        self.assertGreater(rare, common)

    def test_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "index.json.gz"
            self.index.save(path)
            loaded = Index.load(path)
        self.assertEqual(len(loaded.docs), len(self.index.docs))
        self.assertEqual(loaded.postings["القاهره"], self.index.postings["القاهره"])
        self.assertEqual(loaded.doc_len, self.index.doc_len)
        self.assertAlmostEqual(loaded.avgdl, self.index.avgdl)

    def test_raw_mode_does_not_fold(self):
        raw = Index.build(corpus(), raw=True, stopwords=False)
        self.assertIn("القاهرة", raw.postings)
        self.assertNotIn("القاهره", raw.postings)


class QueryParsingTest(unittest.TestCase):
    def test_terms_and_prefix(self):
        terms, phrases, require_all = parse_query("مترو بورس*")
        self.assertEqual(terms, [("مترو", False), ("بورس", True)])
        self.assertEqual(phrases, [])
        self.assertFalse(require_all)

    def test_phrase_is_extracted_and_not_repeated_as_a_term(self):
        terms, phrases, _ = parse_query('"تلوث الهواء" مصر')
        self.assertEqual(terms, [("مصر", False)])
        self.assertEqual(phrases, [["تلوث", "الهوا"]])

    def test_arabic_quotes_work_too(self):
        _, phrases, _ = parse_query("«مترو القاهرة»")
        self.assertEqual(phrases, [["مترو", "القاهره"]])

    def test_plus_means_require_all(self):
        _, _, require_all = parse_query("+مترو +القاهرة")
        self.assertTrue(require_all)


class SearchTest(unittest.TestCase):
    def setUp(self):
        self.searcher = Searcher(Index.build(corpus()))

    def test_hamza_variant_matches(self):
        results = self.searcher.search("الاهرامات")
        self.assertEqual(results[0].title, "الأهرامات")

    def test_teh_marbuta_variant_matches(self):
        self.assertTrue(self.searcher.search("القاهره"))
        self.assertTrue(self.searcher.search("القاهرة"))

    def test_title_match_outranks_body_match(self):
        results = self.searcher.search("مترو")
        self.assertEqual(results[0].title, "مترو")

    def test_term_frequency_increases_score(self):
        results = self.searcher.search("ويمر")
        self.assertEqual(results[0].title, "النيل")

    def test_phrase_requires_adjacency(self):
        results = self.searcher.search('"نهر النيل"')
        self.assertEqual([r.title for r in results], ["النيل"])
        # Same words, not adjacent: "النيل" and "الزراعة" both mention them.
        loose = self.searcher.search("نهر النيل")
        self.assertGreaterEqual(len(loose), 2)

    def test_phrase_tolerates_the_definite_article(self):
        # The title has "الأهرامات" without ال in "بناء الأهرامات"? both carry ال;
        # this checks that "اهرامات الجيزة" still finds the article.
        results = self.searcher.search('"اهرام الجيزة"')
        self.assertEqual(results[0].title, "الأهرامات")

    def test_prefix_expansion(self):
        results = self.searcher.search("متر*")
        self.assertEqual(results[0].title, "مترو")

    def test_require_all_filters_documents(self):
        results = self.searcher.search("+مترو +القاهرة")
        titles = {r.title for r in results}
        self.assertIn("القاهرة", titles)
        self.assertNotIn("النيل", titles)

    def test_stopword_only_query_returns_nothing(self):
        self.assertEqual(self.searcher.search("في من على"), [])

    def test_empty_query_returns_nothing(self):
        self.assertEqual(self.searcher.search("   "), [])

    def test_limit_is_respected(self):
        self.assertLessEqual(len(self.searcher.search("القاهرة", k=2)), 2)

    def test_unknown_word_returns_nothing(self):
        self.assertEqual(self.searcher.search("زرقنيق"), [])


class SnippetTest(unittest.TestCase):
    def setUp(self):
        self.index = Index.build(corpus())
        self.searcher = Searcher(self.index)

    def test_snippet_segments_rebuild_original_text(self):
        doc = self.index.docs[2]
        segments = self.searcher.snippet(doc.text, {"القاهره"})
        rebuilt = "".join(seg["text"] for seg in segments)
        stripped = rebuilt.replace("… ", "").replace(" …", "")
        self.assertIn(stripped, doc.text)

    def test_snippet_marks_the_query_term(self):
        doc = self.index.docs[2]
        segments = self.searcher.snippet(doc.text, {"القاهره"})
        hits = [seg["text"] for seg in segments if seg["hit"]]
        self.assertTrue(hits)
        self.assertTrue(all("قاهر" in hit for hit in hits))

    def test_snippet_without_terms_returns_the_head(self):
        doc = self.index.docs[2]
        segments = self.searcher.snippet(doc.text, set())
        self.assertEqual(segments[0]["text"], doc.text[:220].strip())


class CorpusIntegrityTest(unittest.TestCase):
    """Guards the shipped corpus: it must exist and be valid JSON lines."""

    def test_corpus_file_is_well_formed(self):
        path = Path(__file__).resolve().parent.parent / "data" / "corpus.jsonl"
        if not path.exists():
            self.skipTest("corpus not fetched in this checkout")
        with path.open(encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh]
        self.assertGreaterEqual(len(rows), 100)
        for row in rows:
            self.assertIn("title", row)
            self.assertIn("url", row)
            self.assertGreater(len(row["text"]), 500)
            self.assertIsInstance(row["id"], int)


if __name__ == "__main__":
    unittest.main()
