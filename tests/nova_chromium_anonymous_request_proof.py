"""Hosted Chromium observation of one explicit extension-created browser GET.

The loopback fixture is HTTP and therefore cannot satisfy production HTTPS
replay eligibility. This test answers whether the actual Chromium Chrome API
reports same-extension initiator and exact tagged network events at all; its
result may honestly be blocked. No desk transfer or browser cancellation.
"""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Lock, Thread

from playwright.sync_api import sync_playwright, expect

BODY = b"YWD controlled exact association proof\n" * 2048

HTML = """<!doctype html><meta charset="utf-8"><title>Observe one request</title>
<button id="start">Start one browser download</button><output id="result"></output>
<script type="module" src="fixture.js"></script>"""

JS = """
import {observeOneAnonymousRequest,observationHeader} from './anonymous-proof.js';
const page=new URL(location.href);
const exact=page.searchParams.get('file');
const report=document.getElementById('result');
const btn=document.getElementById('start');
btn.onclick=async()=>{
  btn.disabled=true;
  const tag=Array.from(crypto.getRandomValues(new Uint8Array(32)),x=>x.toString(16).padStart(2,'0')).join('');
  let tracker;
  try {
    tracker=observeOneAnonymousRequest(chrome.webRequest,exact,chrome.runtime.id,tag);
    const id=await chrome.downloads.download({url:exact,method:'GET',saveAs:false,
      headers:[{name:observationHeader,value:tag}]});
    tracker.assignReturnedID(id);
    let status,item;
    for(let i=0;i<30;i++){
      const candidates=await chrome.downloads.search({id});
      item=candidates.length===1?candidates[0]:null;
      status=tracker.result(item);
      if(item?.state==='complete')break;
      await new Promise(resolve=>setTimeout(resolve,300));
    }
    const actualItem=!!item&&item.id===id&&item.byExtensionId===chrome.runtime.id&&
      item.url===exact&&item.finalUrl===exact&&item.incognito===false;
    report.textContent=JSON.stringify({status:status?.status,downloadId:id,actualItem,
      terminal:item?.state,bytes:item?.bytesReceived,diagnostics:tracker.diagnostics()});
  }catch(error){report.textContent=JSON.stringify({status:'error',error:error.name,message:error.message});}
  finally{tracker?.close();report.dataset.done='yes';}
};
"""


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/immutable-fact.txt":
            self.send_error(404)
            return
        nonce = self.headers.get("X-YWD-Observation", "")
        with self.server.account_lock:
            self.server.requests.append({
                "oneTag": len(self.headers.get_all("X-YWD-Observation", [])) == 1,
                "tagFormat": len(nonce) == 64 and all(c in "0123456789abcdef" for c in nonce),
                "credentialHeadersAbsent": not any(self.headers.get(h) for h in ("Authorization", "Cookie", "Referer")),
            })
        self.send_response(200)
        self.send_header("Content-Length", str(len(BODY)))
        self.send_header("Content-Disposition", 'attachment; filename="immutable-fact.txt"')
        self.send_header("Content-Type", "text/plain")
        self.send_header("ETag", '"immutable-test-v1"')
        self.end_headers()
        self.wfile.write(BODY)

    def log_message(self, *_):
        pass


def run(browser, headed):
    module = Path(__file__).resolve().parents[1] / "browser-extension" / "anonymous-proof.js"
    with tempfile.TemporaryDirectory(prefix="ywd-exact-association-") as work, \
            ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server, sync_playwright() as pw:
        server.account_lock, server.requests = Lock(), []
        th = Thread(target=server.serve_forever, daemon=True)
        th.start()
        folder = Path(work)
        extension = folder / "extension"
        extension.mkdir()
        (extension / "manifest.json").write_text(json.dumps({
            "manifest_version": 3, "name": "YWD disposable Chromium association fixture", "version": "1",
            "permissions": ["downloads", "webRequest"], "host_permissions": ["http://127.0.0.1/*"],
            "background": {"service_worker": "worker.js"},
        }), encoding="utf-8")
        (extension / "worker.js").write_text("chrome.runtime.onInstalled.addListener(()=>{});", encoding="utf-8")
        (extension / "fixture.html").write_text(HTML, encoding="utf-8")
        (extension / "fixture.js").write_text(JS, encoding="utf-8")
        (extension / "anonymous-proof.js").write_bytes(module.read_bytes())
        browser_args = [f"--load-extension={extension}", f"--disable-extensions-except={extension}",
                        "--disable-background-networking", "--no-proxy-server"]
        ctx = None
        try:
            ctx = pw.chromium.launch_persistent_context(str(folder / "profile"), executable_path=str(browser),
                headless=False, accept_downloads=True, ignore_default_args=["--disable-extensions"],
                args=browser_args + ([] if headed else ["--headless=new"]))
            worker = next(iter(ctx.service_workers), None) or ctx.wait_for_event("serviceworker", timeout=15_000)
            browser_origin = worker.url.removesuffix("/worker.js")
            assert browser_origin.startswith("chrome-extension://")
            source = f"http://127.0.0.1:{server.server_port}/immutable-fact.txt"
            page = ctx.pages[0]
            page.goto(f"{browser_origin}/fixture.html?file={source}")
            page.locator("#start").click()
            expect(page.locator("#result")).to_have_attribute("data-done", "yes", timeout=20_000)
            info = json.loads(page.locator("#result").inner_text())
            with server.account_lock:
                observed = list(server.requests)
            assert info["status"] in ("observed", "unverified"), info
            assert info["actualItem"] and info["terminal"] == "complete" and info["bytes"] == len(BODY), info
            assert len(observed) == 1, observed
            if info["status"] == "observed":
                assert observed[0] == {"oneTag": True, "tagFormat": True, "credentialHeadersAbsent": True}, observed
                assert all(info["diagnostics"].values()), info
            return {"scope": "real Chromium extension-initiated loopback browser-only GET; never production replay eligible",
                    "browser_api_result": info, "server_requests": observed,
                    "controlled_response_sha256": hashlib.sha256(BODY).hexdigest(),
                    "exclusive_transfer_qualified": False}
        finally:
            if ctx is not None:
                ctx.close()
            server.shutdown()
            th.join(timeout=3)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", required=True, type=Path)
    p.add_argument("--headed", action="store_true")
    p.add_argument("--output", type=Path)
    opts = p.parse_args()
    evidence = json.dumps(run(opts.browser.resolve(), opts.headed), indent=2)
    if opts.output:
        opts.output.parent.mkdir(parents=True, exist_ok=True)
        opts.output.write_text(evidence + "\n", encoding="utf-8")
    print(evidence)
