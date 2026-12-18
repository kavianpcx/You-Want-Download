"""Real Chromium MV3 downloads lifecycle on one authorized disposable local fixture.

Requires full Chromium/Chrome for Testing, not the older chrome-headless-shell.
This is portability evidence for exact extension-created download ID and browser
pause/cancellation only. It doesn't test real desktop arm/commit, Windows
packaging, production permissions, or arbitrary page-initiated downloads.
"""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
from threading import Event, Lock, Thread
from time import monotonic, sleep

from playwright.sync_api import sync_playwright

CHUNK = bytes(range(256)) * 256
COUNT = 64
SIZE = len(CHUNK) * COUNT
DIGEST = hashlib.sha256(CHUNK * COUNT).hexdigest()


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/explicit-ownership-fixture.bin":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", 'attachment; filename="explicit-ownership-fixture.bin"')
        self.send_header("ETag", '"public-immutable-fixture"')
        self.send_header("Content-Length", str(SIZE))
        self.end_headers()
        try:
            self.wfile.write(CHUNK)
            self.wfile.flush()
            with self.server.accounting_lock:
                self.server.sent += len(CHUNK)
            self.server.begun.set()
            assert self.server.release.wait(35), "download fixture did not release its bounded hold"
            for _ in range(COUNT - 1):
                self.wfile.write(CHUNK)
                self.wfile.flush()
                with self.server.accounting_lock:
                    self.server.sent += len(CHUNK)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        finally:
            self.server.finished.set()

    def log_message(self, *_):
        pass


HTML = """<!doctype html><meta charset="utf-8"><title>Ownership lifecycle fixture</title>
<button id="start">Start the local browser download</button>
<button id="pause">Pause the same browser download</button>
<button id="cancel">Cancel the same fixture download</button>
<pre id="browser-status" aria-label="Browser lifecycle status">{}</pre>
<script src="fixture.js"></script>"""

JS = """
const origin = new URL(location.href).searchParams.get('origin');
const url = origin + '/explicit-ownership-fixture.bin';
const result = {events:[], errors:[]};
const status = document.getElementById('browser-status');
async function render() {
  const found = Number.isSafeInteger(result.id) ? await chrome.downloads.search({id:result.id}) : [];
  status.textContent = JSON.stringify({...result, item:found.length===1 ? found[0] : null});
}
async function op(callback) {
  try { await callback(); } catch(error) { result.errors.push(String(error)); }
  await render();
}
chrome.downloads.onChanged.addListener(delta => {
  result.events.push(delta);
  void render();
});
const updates = setInterval(render, 150);
addEventListener('pagehide', () => clearInterval(updates), {once:true});
document.getElementById('start').onclick = () => op(async()=>{
  result.id = await chrome.downloads.download({url, filename:'explicit-ownership-fixture.bin', saveAs:false});
});
document.getElementById('pause').onclick = () => op(async()=>{
  if (!Number.isSafeInteger(result.id)) throw new Error('No matching extension-created ID');
  await chrome.downloads.pause(result.id);
  result.pausedID = result.id;
});
document.getElementById('cancel').onclick = () => op(async()=>{
  if (result.pausedID !== result.id) throw new Error('No matching confirmed pause');
  result.eventStart = result.events.length;
  await chrome.downloads.cancel(result.id);
  result.cancelledID = result.id;
});
"""


def wait_browser_status(page, check, label, timeout=12):
    # Read the fixture's real browser-API report through its DOM. Do not inject
    # script or disable the extension page's script-src policy.
    deadline = monotonic() + timeout
    status = page.locator("#browser-status")
    while monotonic() < deadline:
        observed = json.loads(status.text_content(timeout=3000))
        assert not observed.get("errors"), (label, observed["errors"])
        if check(observed):
            return observed
        sleep(.1)
    raise AssertionError(f"{label}: {observed!r}")


def run(browser, headed):
    with tempfile.TemporaryDirectory(prefix="nova-real-download-") as directory,             ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server, sync_playwright() as pw:
        server.release, server.begun, server.finished = Event(), Event(), Event()
        server.sent, server.accounting_lock = 0, Lock()
        server_thread = Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        root = Path(directory)
        extension = root / "extension"
        extension.mkdir()
        (extension / "manifest.json").write_text(json.dumps({
            "manifest_version": 3,
            "name": "YWD Disposable Ownership Lifecycle Fixture",
            "version": "1",
            "permissions": ["downloads"],
            "background": {"service_worker": "worker.js"},
        }), encoding="utf-8")
        (extension / "worker.js").write_text("chrome.runtime.onInstalled.addListener(()=>{});", encoding="utf-8")
        (extension / "fixture.html").write_text(HTML, encoding="utf-8")
        (extension / "fixture.js").write_text(JS, encoding="utf-8")
        args = [f"--load-extension={extension}", f"--disable-extensions-except={extension}",
                "--disable-background-networking", "--no-proxy-server"]
        origin = f"http://127.0.0.1:{server.server_port}"
        ctx = None
        try:
            ctx = pw.chromium.launch_persistent_context(
                str(root / "profile"), executable_path=str(browser), headless=False,
                accept_downloads=True, downloads_path=str(root / "downloads"),
                ignore_default_args=["--disable-extensions"],
                args=args + ([] if headed else ["--headless=new"]),
            )
            worker = next(iter(ctx.service_workers), None) or ctx.wait_for_event("serviceworker", timeout=10_000)
            browser_origin = worker.url.removesuffix("/worker.js")
            assert browser_origin.startswith("chrome-extension://")
            extension_id = browser_origin.split("//")[1]
            page = ctx.pages[0]
            page.goto(f"{browser_origin}/fixture.html?origin={origin}")
            page.locator("#start").click()
            wait_browser_status(page, lambda p: type(p.get("id")) is int, "No extension-created download ID")
            assert server.begun.wait(8), "real Chrome download did not contact local fixture"
            def progressing(p):
                item = p.get("item") or {}
                return item.get("state") == "in_progress" and item.get("bytesReceived", 0) > 0
            initial = wait_browser_status(page, progressing, "No received browser payload")["item"]
            expected_url = origin + "/explicit-ownership-fixture.bin"
            assert initial["url"] == initial["finalUrl"] == expected_url, initial
            assert initial["byExtensionId"] == extension_id and initial["danger"] == "safe", initial
            assert initial["incognito"] is False
            item_id = initial["id"]

            page.locator("#pause").click()
            def is_paused(p):
                item = p.get("item") or {}
                return (item.get("paused") is True and item.get("state") == "in_progress"
                        and p.get("pausedID") == item_id == item.get("id"))
            paused = wait_browser_status(page, is_paused, "No verified same-ID browser pause")["item"]
            page.locator("#cancel").click()
            def is_cancelled(p):
                item = p.get("item") or {}
                if (item.get("id") != item_id or item.get("state") != "interrupted"
                        or item.get("error") != "USER_CANCELED" or p.get("cancelledID") != item_id):
                    return False
                events = [event for event in p["events"][p["eventStart"]:] if event.get("id") == item_id]
                return (any(e.get("state", {}).get("current") == "interrupted" for e in events)
                        and any(e.get("error", {}).get("current") == "USER_CANCELED" for e in events))
            browser_proof = wait_browser_status(page, is_cancelled, "No verified same-ID browser cancellation")
            terminal = browser_proof["item"]
            assert terminal["id"] == item_id and terminal["byExtensionId"] == extension_id
            # Chromium can retain the historical paused flag on a terminal
            # USER_CANCELED item. Require actual non-resumable interruption,
            # same-ID browser transition events, and closed payload delivery.
            assert terminal["state"] == "interrupted" and terminal["error"] == "USER_CANCELED", terminal
            assert terminal["canResume"] is False, terminal
            assert not browser_proof["errors"], browser_proof
            server.release.set()
            assert server.finished.wait(8), "browser stream did not clean up"
            with server.accounting_lock:
                sent = server.sent
            # Server writes include bytes accepted by the socket, not an
            # estimate of how many bytes reached the browser.
            assert 0 < sent < SIZE, (sent, SIZE)
            return {"scope": "real test-only Chromium downloads API fixture; no desktop commit",
                    "browser_created_id": item_id,
                    "same_id_pause": True,
                    "same_id_cancel_call_and_events": True,
                    "terminal": {k: terminal[k] for k in ("id", "state", "paused", "error", "canResume")},
                    "browser_reported_bytes_at_pause": paused["bytesReceived"],
                    "bytes_written_to_browser_socket": sent,
                    "fixture_size": SIZE, "fixture_expected_sha256": DIGEST}
        finally:
            server.release.set()
            if ctx is not None:
                ctx.close()
            server.shutdown()
            server_thread.join(timeout=3)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", type=Path, default=os.environ.get("YWD_CHROME_FOR_TESTING"), required="YWD_CHROME_FOR_TESTING" not in os.environ)
    p.add_argument("--headed", action="store_true", help="Use a real desktop browser window, e.g. hosted Windows")
    p.add_argument("--output", type=Path)
    opt = p.parse_args()
    evidence = json.dumps(run(opt.browser, opt.headed), indent=2)
    if opt.output:
        opt.output.parent.mkdir(parents=True, exist_ok=True)
        opt.output.write_text(evidence + "\n", encoding="utf-8")
    print(evidence)
