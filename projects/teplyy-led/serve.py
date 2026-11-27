# -*- coding: utf-8 -*-
"""Статический сервер с поддержкой Range — чтобы видео на телефоне
перематывалось потоком, а не качалось целиком.

    python3 serve.py 8080
"""
import os
import re
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs")


class RangeHandler(SimpleHTTPRequestHandler):
    RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        rng = self.headers.get("Range")
        path = self.translate_path(self.path)
        if not rng or os.path.isdir(path):
            return super().do_GET()

        m = self.RANGE_RE.match(rng.strip())
        if not m:
            return super().do_GET()
        try:
            size = os.path.getsize(path)
        except OSError:
            return super().do_GET()

        start_s, end_s = m.groups()
        if start_s == "":
            # bytes=-N — последние N байт
            length = min(int(end_s or 0), size)
            start, end = max(0, size - length), size - 1
        else:
            start = int(start_s)
            end = min(int(end_s), size - 1) if end_s else size - 1
        if start > end or start >= size:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return

        with open(path, "rb") as f:
            f.seek(start)
            data = f.read(end - start + 1)

        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    srv = ThreadingHTTPServer(("0.0.0.0", port), RangeHandler)
    print(f"раздаю {ROOT} на http://0.0.0.0:{port}", flush=True)
    srv.serve_forever()
