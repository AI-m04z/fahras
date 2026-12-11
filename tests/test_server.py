import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from fahras.index import Document, Index
from fahras.search import Searcher
from fahras.server import FahrasHandler


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        index = Index.build([
            Document(1, "القاهرة", "https://example.org/cairo",
                     "القاهرة عاصمة مصر وفيها مترو القاهرة."),
            Document(2, "النيل", "https://example.org/nile",
                     "نهر النيل يمر بالقاهرة ويسقي الزراعة."),
        ])
        handler = type("H", (FahrasHandler,), {"index": index,
                                               "searcher": Searcher(index)})
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def get(self, path: str) -> tuple[int, bytes]:
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (self.port, path)) as res:
            return res.status, res.read()

    def test_search_endpoint(self):
        status, body = self.get("/api/search?q=%D8%A7%D9%84%D9%82%D8%A7%D9%87%D8%B1%D8%A9")
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(payload["query"], "القاهرة")
        self.assertEqual(payload["results"][0]["title"], "القاهرة")
        self.assertIn("took_ms", payload)

    def test_empty_query_is_not_an_error(self):
        status, body = self.get("/api/search?q=")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["results"], [])

    def test_document_endpoint(self):
        status, body = self.get("/api/doc/2")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["title"], "النيل")

    def test_missing_document_is_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.get("/api/doc/999")
        self.assertEqual(ctx.exception.code, 404)

    def test_stats_endpoint(self):
        status, body = self.get("/api/stats")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["documents"], 2)

    def test_index_page_is_served(self):
        status, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("فِهرِس".encode("utf-8"), body)

    def test_path_traversal_is_refused(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.get("/../fahras/arabic.py")
        self.assertIn(ctx.exception.code, (403, 404))


if __name__ == "__main__":
    unittest.main()
