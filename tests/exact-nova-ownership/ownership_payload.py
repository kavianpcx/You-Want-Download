"""Loopback HTTP evidence for real browser + packaged Windows ownership QA."""
from collections import Counter
import hashlib
from http.server import BaseHTTPRequestHandler
from threading import Lock
from urllib.parse import urlsplit

HOST = "downloads.ywd-nova-qa.example"
PAYLOAD = bytes(range(256)) * 40960
PAYLOAD_SHA256 = hashlib.sha256(PAYLOAD).hexdigest()
FILES = ("/eligible.zip", "/browser-owned.zip")


class OwnershipFixture(BaseHTTPRequestHandler):
    payload_bytes = Counter()
    requests = Counter()
    mutex = Lock()

    def log_message(self, *_):
        pass

    def serve_fixture(self):
        target = urlsplit(self.path)
        if self.headers.get("Host", "").lower() != HOST:
            self.send_error(404)
            return
        if target.path == "/ownership" and self.command == "GET":
            html = (b'<!doctype html><meta charset=utf-8><title>Nova ownership acceptance</title>'
                    b'<a id="eligible" href="/eligible.zip">Eligible file</a><p>'
                    b'<a id="browser-owned" href="/browser-owned.zip?qa=opaque">Browser-owned file</a>')
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        if target.path not in FILES:
            self.send_error(404)
            return
        owner = "chrome" if self.headers.get("User-Agent", "").startswith("Mozilla/") else "desktop"
        key = owner, target.path
        span = self.headers.get("Range")
        low, high = 0, len(PAYLOAD) - 1
        if span:
            try:
                first, last = span.removeprefix("bytes=").split("-", 1)
                low, high = int(first), int(last) if last else high
                if not span.startswith("bytes=") or not 0 <= low <= high < len(PAYLOAD):
                    raise ValueError
            except ValueError:
                self.send_error(416)
                return
        with self.mutex:
            self.requests[key, self.command] += 1
        self.send_response(206 if span else 200)
        self.send_header("Content-Disposition", f'attachment; filename="{target.path[1:]}"')
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(high - low + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", '"ywd-nova-qa-owned"')
        if span:
            self.send_header("Content-Range", f"bytes {low}-{high}/{len(PAYLOAD)}")
        self.end_headers()
        if self.command == "GET":
            for at in range(low, high + 1, 65536):
                chunk = PAYLOAD[at:min(at + 65536, high + 1)]
                try:
                    written = self.wfile.write(chunk)
                except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                    break
                with self.mutex:
                    self.payload_bytes[key] += written

    do_GET = serve_fixture
    do_HEAD = serve_fixture

    @classmethod
    def evidence(cls):
        with cls.mutex:
            return {
                name: {owner: {"body_bytes_written": cls.payload_bytes[owner, name],
                               "get_requests": cls.requests[(owner, name), "GET"],
                               "head_requests": cls.requests[(owner, name), "HEAD"]}
                       for owner in ("chrome", "desktop")}
                for name in FILES
            }
