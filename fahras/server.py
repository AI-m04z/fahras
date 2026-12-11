"""Minimal HTTP server for the demo UI and a JSON API.

No framework: http.server with a small router is enough for a local demo and
keeps the dependency list empty, which matters for a project a recruiter has to
run on their own machine in under a minute.
"""
from __future__ import annotations

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .index import Index
from .search import Searcher

WEB = Path(__file__).resolve().parent.parent / "web"
CONTENT_TYPES = {".html": "text/html; charset=utf-8",
                 ".css": "text/css; charset=utf-8",
                 ".js": "application/javascript; charset=utf-8",
                 ".svg": "image/svg+xml"}


class FahrasHandler(BaseHTTPRequestHandler):
    index: Index
    searcher: Searcher
    server_version = "fahras/1.0"

    def log_message(self, fmt: str, *args) -> None:  # quieter console
        if "/api/" in (args[0] if args else ""):
            super().log_message(fmt, *args)

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload: dict | list, status: int = 200) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        if path == "/api/search":
            query = (params.get("q") or [""])[0].strip()
            try:
                k = min(int((params.get("k") or ["10"])[0]), 50)
            except ValueError:
                k = 10
            if not query:
                self._json({"query": "", "results": [], "took_ms": 0.0})
                return
            import time
            started = time.perf_counter()
            results = self.searcher.search(query, k=k)
            took = (time.perf_counter() - started) * 1000
            self._json({"query": query, "took_ms": round(took, 2),
                        "results": [r.to_dict() for r in results]})
            return

        if path == "/api/stats":
            idx = self.index
            self._json({"documents": len(idx.docs), "vocabulary": idx.vocabulary,
                        "avg_doc_length": round(idx.avgdl, 1),
                        "stemming": idx.stem, "stopwords": idx.stopwords})
            return

        if path.startswith("/api/doc/"):
            try:
                doc_id = int(path.rsplit("/", 1)[1])
            except ValueError:
                self._json({"error": "bad id"}, 400)
                return
            doc = self.index.docs.get(doc_id)
            if not doc:
                self._json({"error": "not found"}, 404)
                return
            self._json({"id": doc.id, "title": doc.title, "url": doc.url,
                        "text": doc.text})
            return

        if path in ("/", "/index.html"):
            return self._static("index.html")
        return self._static(path.lstrip("/"))

    def _static(self, name: str) -> None:
        target = (WEB / name).resolve()
        if WEB.resolve() not in target.parents and target != WEB.resolve():
            self._json({"error": "forbidden"}, 403)
            return
        if not target.is_file():
            self._json({"error": "not found"}, 404)
            return
        ctype = CONTENT_TYPES.get(target.suffix, "application/octet-stream")
        self._send(200, target.read_bytes(), ctype)


def serve(index_path: str | Path, port: int = 8000, open_browser: bool = False) -> None:
    index = Index.load(index_path)
    handler = type("BoundFahrasHandler", (FahrasHandler,), {
        "index": index, "searcher": Searcher(index)})
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    url = "http://127.0.0.1:%d/" % port
    print("fahras: %d docs indexed, serving %s (ctrl-c to stop)"
          % (len(index.docs), url))
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        httpd.server_close()
