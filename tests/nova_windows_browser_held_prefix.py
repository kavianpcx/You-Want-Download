"""Real Windows Chromium held-prefix diagnostic, never a handoff acceptance.

Uses only a disposable local browser and local fixture. Measures the exact
app-owned Windows file under a read-sharing lock while Chrome reports its
browser item paused. A failure to see stable data is a valid fail-closed
finding. Either way, the same browser item is resumed and verified.
"""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from threading import Event, Lock, Thread
import time

from playwright.sync_api import sync_playwright, expect

PREFIX_LENGTH = 131072
DATA = bytes(range(256)) * (PREFIX_LENGTH * 8 // 256)
SHA = hashlib.sha256(DATA).hexdigest()
EXTENSION_ID = "bbgoclldighafaailfbnaobahnoagabm"


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/pinned-fixture.bin":
            self.send_error(404)
            return
        start = 0
        requested = self.headers.get("Range")
        end = len(DATA) - 1
        if requested:
            ranges = re.fullmatch(r"bytes=(\d+)-(\d*)", requested)
            if not ranges:
                self.send_error(416)
                return
            start = int(ranges[1])
            if ranges[2]:
                end = int(ranges[2])
            if not 0 <= start <= end < len(DATA):
                self.send_error(416)
                return
        self.send_response(206 if requested else 200)
        self.send_header("Content-Length", str(end-start+1))
        self.send_header("Content-Type","application/octet-stream")
        self.send_header("Content-Disposition",'attachment; filename="pinned-fixture.bin"')
        self.send_header("ETag", '"ywd-pinned-prefix-fixture-v1"')
        self.send_header("Accept-Ranges", "bytes")
        if requested:
            self.send_header("Content-Range",f"bytes {start}-{end}/{len(DATA)}")
        self.end_headers()
        with self.server.account_lock:
            self.server.request_ranges.append([start,end])
            first = len(self.server.request_ranges)==1
        try:
            if first:
                part=DATA[start:min(end+1,start+PREFIX_LENGTH)]
                self.wfile.write(part)
                self.wfile.flush()
                start += len(part)
                with self.server.account_lock:
                    self.server.sent += len(part)
                self.server.prefix_sent.set()
                if not self.server.release.wait(55):
                    return
            for offset in range(start,end+1,32768):
                part=DATA[offset:min(end+1,offset+32768)]
                self.wfile.write(part)
                self.wfile.flush()
                with self.server.account_lock:
                    self.server.sent += len(part)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def log_message(self, *_):
        pass


HTML = """<!doctype html><meta charset="utf-8"><title>Browser held prefix fixture</title>
<button id="start">Start one browser-owned fixture download</button>
<button id="pause">Pause the same browser item</button>
<button id="resume">Resume the same browser item</button>
<button id="refresh">Refresh exact item</button>
<output id="current"></output><script src="fixture.js"></script>"""

JS = """
const config=new URL(location.href).searchParams;
const exact=config.get('url');
const relative=config.get('stage');
const out=document.getElementById('current');
let id, busy=false;
async function item() {
  const values=await chrome.downloads.search({id});
  const result=values.length===1 ? values[0] : null;
  if (!result || result.id!==id || result.url!==exact || result.finalUrl!==exact ||
      result.byExtensionId!==chrome.runtime.id || result.incognito)
    return null;
  return result;
}
async function run(action) {
 if(busy)return;
 busy=true;
 try {
  if(action==='start'){
   if(id!==undefined)throw Error('fixture already created one download');
   id=await chrome.downloads.download({url:exact,filename:relative,saveAs:false});
   out.dataset.id=String(id);
  } else {
   const before=await item();
   if(!before)throw Error('no exact browser-owned download');
   if(action==='pause') await chrome.downloads.pause(id);
   if(action==='resume') await chrome.downloads.resume(id);
  }
  let x;
  for(let i=0;i<30;i++){
   x=await item();
   if(x?.filename&&(action!=='pause'||x.paused===true&&x.state==='in_progress'))break;
   await new Promise(resolve=>setTimeout(resolve,200));
  }
  out.textContent=JSON.stringify(x ? {id:x.id, filename:x.filename, state:x.state,
    paused:x.paused, resumeable:x.canResume, browserBytes:x.bytesReceived,
    verifiedAt:new Date().toISOString()} : {error:'exact item unavailable'});
  out.dataset.action=x?.state==='complete'?'complete':action;
 } catch(e) {out.textContent=JSON.stringify({error:e.message});out.dataset.action='error';}
 finally{busy=false;}
}
for(const button of ['start','pause','resume','refresh'])
 document.getElementById(button).onclick=()=>run(button);
chrome.downloads.onChanged.addListener(async delta=>{
 if(busy||delta.id!==id||delta.state?.current!=='complete')return;
 const x=await item();
 if(x?.state==='complete'){
  out.textContent=JSON.stringify({id:x.id, filename:x.filename, state:x.state,
    paused:x.paused, resumeable:x.canResume, browserBytes:x.bytesReceived,
    verifiedAt:new Date().toISOString()});
  out.dataset.action='complete';
 }
});
"""


def wait_file(path, timeout=20):
    stop = time.monotonic() + timeout
    while time.monotonic() < stop:
        try:
            return path.read_text(encoding="utf-8")
        except (FileNotFoundError, PermissionError):
            time.sleep(.05)
    raise AssertionError(f"fixture receipt not available: {path.name}")


def safe_session_evidence(page, action):
    box = page.locator("#current")
    expect(box).to_have_attribute("data-action", re.compile(f"^(?:{action}|error|complete)$"), timeout=15_000)
    tag = box.get_attribute("data-action")
    receipt = json.loads(box.inner_text())
    assert tag != "error" and "error" not in receipt, receipt
    return receipt


def stop_process(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=8)


def run(browser, native_test, manifest_path):
    if os.name!="nt" or os.getenv("RUNNER_ENVIRONMENT")!="github-hosted":
        raise RuntimeError("Run only in disposable hosted Windows Chromium")
    key=json.loads(manifest_path.read_text(encoding="utf-8"))["key"]
    with tempfile.TemporaryDirectory(prefix="ywd-held-prefix-",ignore_cleanup_errors=True) as work, \
            ThreadingHTTPServer(("127.0.0.1",0),Fixture) as server, sync_playwright() as pw:
        server.prefix_sent,server.release,server.account_lock=Event(),Event(),Lock()
        server.sent=0
        server.request_ranges=[]
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        folder=Path(work).resolve(strict=True)
        root,control,extension,profile=(folder/k for k in ("approved-downloads","control","extension","browser-profile"))
        for d in (root,control,extension,profile/"Default"):
            d.mkdir(parents=True)
        (extension/"manifest.json").write_text(json.dumps({
            "manifest_version":3,"name":"YWD isolated held-prefix fixture","version":"1",
            "key":key,"permissions":["downloads"],"background":{"service_worker":"worker.js"},
        }),encoding="utf-8")
        (extension/"worker.js").write_text("chrome.runtime.onInstalled.addListener(()=>{});",encoding="utf-8")
        (extension/"fixture.html").write_text(HTML,encoding="utf-8")
        (extension/"fixture.js").write_text(JS,encoding="utf-8")
        env=dict(os.environ,YWD_PREFIX_FIXTURE_ROOT=str(root),YWD_PREFIX_FIXTURE_CONTROL=str(control),
                 YWD_PREFIX_FIXTURE_LENGTH=str(PREFIX_LENGTH))
        native=subprocess.Popen([str(native_test),"-test.run=^TestIsolatedWindowsBrowserHeldPrefixBridge$"],env=env)
        process=context=page=None
        paused=False
        try:
            plan=json.loads(wait_file(control/"lease.json"))
            # Target the same native lease but pass Chromium a plain basename.
            # Its Windows download API rejected the nested dot-prefixed path.
            leased_file = Path(plan["expected"])
            assert leased_file == root / Path(plan["relative"])
            assert leased_file.parent.parent == root and leased_file.parent.is_dir()
            (profile/"Default"/"Preferences").write_text(json.dumps({
                "download":{"default_directory":str(leased_file.parent),"prompt_for_download":False}}),
                encoding="utf-8")
            from urllib.parse import urlencode
            exact=f"http://127.0.0.1:{server.server_port}/pinned-fixture.bin"
            url=f"chrome-extension://{EXTENSION_ID}/fixture.html?"+urlencode({"stage":leased_file.name,"url":exact})
            # This isolated profile uses the native leased directory.
            process=subprocess.Popen([str(browser),f"--user-data-dir={profile}",f"--load-extension={extension}",
                f"--disable-extensions-except={extension}","--no-first-run","--no-default-browser-check",
                "--remote-debugging-port=0","--remote-debugging-address=127.0.0.1",url],
                stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
            port=wait_file(profile/"DevToolsActivePort").splitlines()[0]
            attached=pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
            # Restore ordinary Chromium behavior after Playwright CDP attach.
            # No allow override: the disposable profile preference and native
            # download policies still determine the destination.
            session=attached.new_browser_cdp_session()
            session.send("Browser.setDownloadBehavior", {"behavior":"default"})
            session.detach()
            context=attached.contexts[0]
            for existing in context.pages:
                if existing.url.startswith(f"chrome-extension://{EXTENSION_ID}/fixture.html"):
                    page=existing
                    break
            if page is None:
                page=context.new_page()
                page.goto(url)
            page.locator("#start").click()
            initial=safe_session_evidence(page,"start")
            assert isinstance(initial["id"],int) and initial["state"]=="in_progress",initial
            assert server.prefix_sent.wait(8),"No controlled payload was sent before the pause"
            # The request could succeed before telemetry is available.
            # Attempt a same-item resume in cleanup on any ambiguous error.
            paused=True
            page.locator("#pause").click()
            held=safe_session_evidence(page,"pause")
            assert held["id"]==initial["id"] and held["state"]=="in_progress" and held["paused"] is True,held
            with server.account_lock:
                sent_before=server.sent
                pre_ranges=list(server.request_ranges)
            assert sent_before>=PREFIX_LENGTH
            pending=control/"paused.tmp"
            pending.write_text(json.dumps({"Filename":held["filename"],"ID":held["id"],
                                            "VerifiedAt":held["verifiedAt"]}),encoding="utf-8")
            pending.replace(control/"paused.json")
            native_result=json.loads(wait_file(control/"prefix-result.json",12))
            assert native.wait(timeout=8)==0
            server.release.set()
            page.locator("#resume").click()
            paused=False
            expect(page.locator("#current")).to_have_attribute("data-action","complete",timeout=30000)
            complete=json.loads(page.locator("#current").inner_text())
            assert complete["id"]==initial["id"] and complete["state"]=="complete",complete
            downloaded=Path(complete["filename"]).resolve(strict=True)
            assert downloaded == leased_file, "Chromium did not publish to the exact disposable lease"
            assert downloaded.stat().st_size == len(DATA)
            assert hashlib.sha256(downloaded.read_bytes()).hexdigest()==SHA
            with server.account_lock:
                delivered,total_ranges=server.sent,list(server.request_ranges)
            return {"scope":"actual local Chrome-owned file and Windows verifier, not transport ownership acceptance",
                "browser_download_id":held["id"],"browser_reported_bytes_at_pause":held["browserBytes"],
                "server_socket_writes_before_pause_bytes":sent_before,"server_ranges_before_pause":pre_ranges,
                "same_expected_destination":Path(held["filename"])==Path(plan["expected"]),
                "native_measurement":native_result,"same_browser_item_resumed":True,"browser_final_sha256":SHA,
                "all_server_socket_writes_bytes":delivered,"all_server_ranges":total_ranges,
                "pre_pause_socket_writes_minus_observed_file_bytes":max(0,sent_before-native_result["stable_held_prefix_size"])
                    if native_result["stable_held_prefix_available"] else None,
                "exclusive_transfer_qualified":False}
        finally:
            server.release.set()
            # Safe recovery even if native verification was unavailable or
            # the evidence file timed out. Never cancel the browser item.
            if paused and page is not None:
                try:
                    page.locator("#resume").click(timeout=1500)
                except Exception:
                    pass
            if process is not None:
                stop_process(process)
            stop_process(native)
            server.shutdown()
            thread.join(timeout=3)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser",required=True,type=Path)
    p.add_argument("--native-test",required=True,type=Path)
    p.add_argument("--extension-manifest",required=True,type=Path)
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    evidence=json.dumps(run(args.browser.resolve(),args.native_test.resolve(),args.extension_manifest.resolve()),indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(evidence+"\n",encoding="utf-8")
    print(evidence)
