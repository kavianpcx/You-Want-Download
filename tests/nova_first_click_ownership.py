"""Controlled browser gesture + real stdio helper and downloader traffic proof, not packaged Windows evidence."""
import argparse
from collections import Counter
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
from threading import Lock, Thread
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

PREFIX = "http://downloads.ywd-fixture.example"
ORIGIN = "chrome-extension://bbgoclldighafaailfbnaobahnoagabm/"
SIZE = 10 * 1024 * 1024
DATA = bytes(range(256)) * (SIZE // 256)
SHA256 = hashlib.sha256(DATA).hexdigest()
HTML = f'''<!doctype html><meta charset=utf-8>
<a id=eligible href="{PREFIX}/eligible.zip">Native review</a><p>
<a id=signed href="{PREFIX}/browser.zip?signature=doNotReplay">Browser download</a>
'''.encode()
counts = Counter()
lock = Lock()


class Server(BaseHTTPRequestHandler):
    def respond(self, write):
        url = urlsplit(self.path)
        if url.netloc and url.netloc != "downloads.ywd-fixture.example":
            self.send_error(403)  # closed fixture proxy, never forwards
            return
        path = url.path
        if path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            if write:
                self.wfile.write(HTML)
            return
        if path not in ("/eligible.zip", "/browser.zip"):
            self.send_error(404)
            return
        low, high = 0, SIZE - 1
        span = self.headers.get("Range")
        if span:
            assert span.startswith("bytes=")
            parts = span[6:].split("-", maxsplit=1)
            low = int(parts[0])
            high = int(parts[1]) if parts[1] else SIZE - 1
            if not 0 <= low <= high < SIZE:
                self.send_error(416)
                return
        self.send_response(206 if span else 200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", f'attachment; filename="{path[1:]}"')
        self.send_header("Content-Length", str(high - low + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", '"nova-ownership-fixture"')
        if span:
            self.send_header("Content-Range", f"bytes {low}-{high}/{SIZE}")
        self.end_headers()
        if write:
            owner = "browser" if self.headers.get("User-Agent", "").startswith("Mozilla/") else "desktop"
            for at in range(low, high + 1, 65536):
                chunk = DATA[at:min(at + 65536, high + 1)]
                try:
                    written = self.wfile.write(chunk)
                except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                    break
                with lock:
                    counts[(owner, path)] += written

    def do_GET(self):
        self.respond(True)

    def do_HEAD(self):
        self.respond(False)

    def log_message(self, *_):
        pass


def run(browser, native, commit):
    script = (Path(__file__).resolve().parents[1] / "browser-extension" / "selection-button.js").read_text()
    with tempfile.TemporaryDirectory(prefix="nova-first-click-") as root,             ThreadingHTTPServer(("127.0.0.1", 0), Server) as server, sync_playwright() as pw:
        serving = Thread(target=server.serve_forever, daemon=True)
        serving.start()
        address = f"127.0.0.1:{server.server_port}"
        env = dict(os.environ, XDG_CONFIG_HOME=root, APPDATA=root)
        chromium = pw.chromium.launch(executable_path=str(browser), headless=True,
                                     args=[f"--proxy-server=http://{address}"])
        try:
            page = chromium.new_page(accept_downloads=True)
            packets = []

            def transport(packet):
                packets.append(packet)
                native_json = json.dumps(packet).encode()
                result = subprocess.run([str(native), ORIGIN], env=env, input=struct.pack("<I", len(native_json))+native_json,
                                        capture_output=True, check=True, timeout=5)
                length, = struct.unpack("<I", result.stdout[:4])
                assert len(result.stdout[4:]) == length
                return json.loads(result.stdout[4:])

            page.expose_function("fixtureNative", transport)
            page.goto(PREFIX + "/")
            page.evaluate("""() => {
              window.chrome ||= {};
              chrome.runtime={sendMessage:msg=>fixtureNative({links:msg.links,requestId:msg.requestId})};
              // A delegated site initiator would also fetch the same file if
              // the opt-in gesture reached the website after handoff.
              document.addEventListener('click',e=>{
                if(e.target.id==='eligible') fetch(e.target.href,{mode:'no-cors'}).catch(()=>{});
              });
            }""")
            assert page.evaluate(script) is True
            page.evaluate("window.__ywdDirectClicks=true")
            file = page.locator("#eligible")
            file.dblclick()
            page.wait_for_timeout(250)
            assert len(packets) == 1, packets
            assert packets[0]["links"] == [PREFIX + "/eligible.zip"]
            assert not counts, counts  # no transfer before real native receipt / explicit commit
            target = Path(subprocess.check_output([str(commit), root, address, SHA256], env=env,
                                                  timeout=30, text=True).strip())
            assert hashlib.sha256(target.read_bytes()).hexdigest() == SHA256
            assert counts["browser", "/eligible.zip"] == 0
            assert SIZE <= counts["desktop", "/eligible.zip"] <= SIZE + 1, counts
            with page.expect_download(timeout=6_000) as downloaded:
                page.locator("#signed").click()
            assert hashlib.sha256(downloaded.value.path().read_bytes()).hexdigest() == SHA256
            assert len(packets) == 1
            assert counts["browser", "/browser.zip"] == SIZE
            assert counts["desktop", "/browser.zip"] == 0
            print(json.dumps({"scope": "real Chromium clicks, fixture transport bridge into actual Go helper, explicit Go engine commit; not Windows UI",
                              "bytes": {f"{owner} {path}": counts[owner, path] for owner in ("browser", "desktop")
                                        for path in ("/eligible.zip", "/browser.zip")},
                              "sha256": SHA256, "desktop_jobs": 1, "native_packets": len(packets)}))
        finally:
            chromium.close()
            server.shutdown()
            serving.join(timeout=3)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("browser", "native", "commit"):
        p.add_argument("--"+arg, required=True, type=lambda s: Path(s).resolve(strict=True))
    a = p.parse_args()
    run(a.browser, a.native, a.commit)
