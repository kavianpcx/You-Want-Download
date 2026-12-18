"""Measure whether real Chrome can request and save only one cooperative prefix.

A disposable Chrome profile uses its ordinary download directory and the
public chrome.downloads API. Only a read-only loopback fixture is contacted.
No production transfer, native handoff, browser cancel, or security bypass.
"""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import tempfile
from threading import Lock, Thread
from urllib.parse import urlencode, urlsplit

from playwright.sync_api import sync_playwright, expect
from nova_windows_browser_held_prefix import wait_file, stop_process

PREFIX = 64 * 1024
DATA = b"".join(hashlib.sha256(i.to_bytes(4, "big")).digest() for i in range(8192))
ETAG = '"controlled-bounded-prefix-v1"'
CASES = ("cooperative", "full-response", "offset-shift")
HTML = """<!doctype html><meta charset="utf-8"><title>One bounded browser request</title>
<button id="start">Try one bounded browser download</button><output id="result"></output>
<script type="module" src="fixture.js"></script>"""
JS = """
import {recordBoundedLifecycle} from "./tests/nova_bounded_lifecycle.mjs";
import {observationHeader} from "./browser-extension/anonymous-proof.js";
const cfg=new URL(location.href).searchParams;
const out=document.getElementById('result');
const button=document.getElementById('start');
const url=cfg.get('url');
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
button.onclick=async()=>{
 button.disabled=true;
 const nonce=Array.from(crypto.getRandomValues(new Uint8Array(32)),x=>x.toString(16).padStart(2,'0')).join('');
 const openedAt=Date.now();
 const lifecycle=recordBoundedLifecycle({url,extensionId:chrome.runtime.id,nonce,etag:cfg.get('etag'),
   prefix:Number(cfg.get('prefix')),total:Number(cfg.get('total')),openedAt,expiresAt:openedAt+30000},new URL(url).origin);
 const events=chrome.webRequest;
 const hooks=[
  [events.onBeforeRequest,lifecycle.beforeRequest,['requestBody']],
  [events.onBeforeSendHeaders,lifecycle.beforeSendHeaders,['requestHeaders','extraHeaders']],
  [events.onHeadersReceived,lifecycle.headersReceived,['responseHeaders','extraHeaders']],
  [events.onCompleted,lifecycle.completed,[]],
  [events.onBeforeRedirect,lifecycle.invalidate,[]],
  [events.onErrorOccurred,lifecycle.invalidate,[]],
 ];
 try {
  for(const [event,callback,info] of hooks)event.addListener(callback,{urls:[url]},info);
  const id=await chrome.downloads.download({
    url, method:'GET', filename:cfg.get('name'), saveAs:false, conflictAction:'uniquify',
    headers:[{name:'Range',value:cfg.get('range')},{name:'If-Match',value:cfg.get('etag')},{name:observationHeader,value:nonce}]
  });
  lifecycle.assignReturnedID(id);
  let item=null;
  for(let n=0;n<48;n++){
   const found=await chrome.downloads.search({id});
   item=found.length===1?found[0]:null;
   if(item&&(item.state==='complete'||item.state==='interrupted')) break;
   await sleep(250);
  }
  out.textContent=JSON.stringify({
    requestedID:id, browserID:item?.id, state:item?.state, filename:item?.filename,
    reportedBytes:item?.bytesReceived, totalBytes:item?.totalBytes, interrupted:item?.error,
    exactOwner:item?.url===url&&item.finalUrl===url&&item.byExtensionId===chrome.runtime.id&&item.incognito===false,
    boundedLifecycleVerified:lifecycle.observeDownload(item,Date.now())!==null,
    lifecycleDiagnostic:lifecycle.diagnostics(),
    bodyOwnerDone:item?.state==='complete'&&item.paused===false&&item.canResume===false
  });
 }catch(err){
   out.textContent=JSON.stringify({apiRejected:true,error:err.message});
 }finally{for(const [event,callback] of hooks)event.removeListener(callback);out.dataset.done='yes';}
};
"""


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        case = self.path.removeprefix("/")
        if case not in CASES:
            self.send_error(404)
            return
        headers = self.headers
        evidence = {
            "requested_range": headers.get_all("Range", []),
            "if_match": headers.get_all("If-Match", []),
            "credential_headers_absent": not any(headers.get(h) for h in ("Authorization", "Cookie", "Referer")),
            "status": None,
            "sent": 0,
            "interval": None,
        }
        with self.server.account_lock:
            self.server.requests[case].append(evidence)
        expected = f"bytes=0-{PREFIX - 1}"
        if case == "cooperative" and (evidence["requested_range"] != [expected] or
                                     evidence["if_match"] != [ETAG] or
                                     not evidence["credential_headers_absent"]):
            # A cooperating origin must not silently return the full file.
            evidence["status"] = 412
            self.send_response(412)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if case == "full-response":
            start, end, status = 0, len(DATA)-1, 200
        elif case == "offset-shift":
            start, end, status = PREFIX, PREFIX*2-1, 206
        else:
            start, end, status = 0, PREFIX-1, 206
        evidence["status"] = status
        evidence["interval"] = [start, end]
        self.send_response(status)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", ETAG)
        self.send_header("Content-Length", str(end-start+1))
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", f'attachment; filename="{case}.bin"')
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(DATA)}")
        self.end_headers()
        try:
            self.wfile.write(DATA[start:end+1])
            self.wfile.flush()
            evidence["sent"] = end-start+1
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def log_message(self, *_):
        pass


def evidence_for(root, case, browser, requests):
    downloaded = browser.pop("filename", None)
    file_size = file_digest = None
    if browser.get("state") == "complete" and downloaded:
        actual = Path(downloaded).resolve(strict=True)
        assert actual == (root / f"{case}.bin").resolve(), "Unexpected pathname from the disposable browser"
        file_size = actual.stat().st_size
        assert file_size <= len(DATA), "Unexpectedly large fixture response"
        file_digest = hashlib.sha256(actual.read_bytes()).hexdigest()
    prefix_eligible = (
        len(requests) == 1 and requests[0] == {
            "requested_range": [f"bytes=0-{PREFIX-1}"], "if_match": [ETAG],
            "credential_headers_absent": True, "status": 206, "sent": PREFIX,
            "interval": [0, PREFIX-1],
        } and browser.get("requestedID") == browser.get("browserID") and browser.get("exactOwner") is True
        and browser.get("bodyOwnerDone") is True and browser.get("reportedBytes") == PREFIX
        and file_size == PREFIX and file_digest == hashlib.sha256(DATA[:PREFIX]).hexdigest()
    )
    return {"browser": browser, "origin": requests, "file_bytes": file_size,
            "file_sha256": file_digest, "fixture_prefix_eligible": prefix_eligible}


def composed_suffix(test_executable, root, observation):
    assert observation["fixture_prefix_eligible"], "No verified Chrome prefix to compose"
    prefix_path = root / "cooperative.bin"
    assert not prefix_path.is_symlink() and prefix_path.resolve(strict=True) == prefix_path
    # Send the fixture-owned path only to the child, never to output.
    env = dict(os.environ, YWD_NOVA_CHROME_PREFIX_FILE=str(prefix_path))
    marker = b"NOVA_COMPOSED_SUFFIX="
    limit = 16 * 1024
    with tempfile.TemporaryFile() as output:
        try:
            completed = subprocess.run(
                [str(test_executable), "-test.v", "-test.run=^TestComposedChromiumPrefixSuffix$"],
                env=env, stdout=output, stderr=subprocess.STDOUT, timeout=60, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise AssertionError("Could not run the isolated Go suffix fixture") from None
        assert completed.returncode == 0, "Isolated Go suffix fixture failed"
        output.seek(0)
        data = output.read(limit + 1)
    assert len(data) <= limit, "Excess diagnostic output from Go suffix fixture"
    reports = [line[len(marker):] for line in data.splitlines() if line.startswith(marker)]
    assert len(reports) == 1, "Expected exactly one Go suffix receipt"
    try:
        report = json.loads(reports[0])
    except (ValueError, UnicodeError):
        raise AssertionError("Invalid Go suffix receipt") from None
    expected = {
        "prefix_bytes": PREFIX, "suffix_bytes": len(DATA) - PREFIX,
        "suffix_first": PREFIX, "suffix_last": len(DATA) - 1,
        "suffix_request_count": 1, "duplicate_bytes": 0,
        "whole_bytes": len(DATA), "whole_sha256": hashlib.sha256(DATA).hexdigest(),
    }
    assert report == expected, "Go receipt did not prove exact disjoint whole-file coverage"
    return expected


def run(browser, headed, suffix_test=None):
    with tempfile.TemporaryDirectory(prefix="ywd-bounded-prefix-",ignore_cleanup_errors=True) as work, \
            ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server, sync_playwright() as pw:
        server.account_lock, server.requests = Lock(), {case: [] for case in CASES}
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        folder=Path(work).resolve(strict=True)
        root,extension,profile=(folder/k for k in ("approved-downloads","extension","browser-profile"))
        for directory in (root,extension,profile/"Default"):
            directory.mkdir(parents=True)
        (profile/"Default"/"Preferences").write_text(json.dumps({
            "download":{"default_directory":str(root),"prompt_for_download":False}}),encoding="utf-8")
        (extension/"manifest.json").write_text(json.dumps({
            "manifest_version":3,"name":"YWD isolated cooperative prefix fixture","version":"1",
            "permissions":["downloads","webRequest"],"host_permissions":[f"http://127.0.0.1/*"],
            "background":{"service_worker":"worker.js"},
        }),encoding="utf-8")
        (extension/"worker.js").write_text("chrome.runtime.onInstalled.addListener(()=>{});",encoding="utf-8")
        (extension/"fixture.html").write_text(HTML,encoding="utf-8")
        (extension/"fixture.js").write_text(JS,encoding="utf-8")
        source_root = Path(__file__).resolve().parents[1]
        for relative in ("tests/nova_bounded_lifecycle.mjs", "browser-extension/anonymous-proof.js"):
            target = extension / relative
            target.parent.mkdir(exist_ok=True)
            target.write_bytes((source_root / relative).read_bytes())
        process = None
        try:
            args=[str(browser),f"--user-data-dir={profile}",f"--load-extension={extension}",
                f"--disable-extensions-except={extension}","--no-first-run","--no-default-browser-check",
                "--remote-debugging-port=0","--remote-debugging-address=127.0.0.1","--no-proxy-server",
                "--disable-background-networking"]
            if not headed:
                args.append("--headless=new")
            process=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
            port=wait_file(profile/"DevToolsActivePort").splitlines()[0]
            attached=pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
            # Restore ordinary Chromium behavior after Playwright CDP attach.
            # No allow override: the disposable profile preference and native
            # download policies still determine the destination.
            session=attached.new_browser_cdp_session()
            session.send("Browser.setDownloadBehavior", {"behavior":"default"})
            session.detach()
            context=attached.contexts[0]
            workers = [worker for worker in context.service_workers
                       if urlsplit(worker.url).scheme == "chrome-extension"
                       and urlsplit(worker.url).path == "/worker.js"]
            worker = workers[0] if workers else context.wait_for_event(
                "serviceworker", predicate=lambda candidate:
                urlsplit(candidate.url).scheme == "chrome-extension"
                and urlsplit(candidate.url).path == "/worker.js", timeout=15_000)
            origin = "chrome-extension://" + urlsplit(worker.url).netloc
            observed={}
            for case in CASES:
                page=context.new_page()
                page.goto(origin+"/fixture.html?"+urlencode({"url":f"http://127.0.0.1:{server.server_port}/{case}",
                          "name":f"{case}.bin","range":f"bytes=0-{PREFIX-1}","etag":ETAG,"prefix":PREFIX,"total":len(DATA)}))
                page.locator("#start").click()
                expect(page.locator("#result")).to_have_attribute("data-done","yes",timeout=20_000)
                item=json.loads(page.locator("#result").inner_text())
                with server.account_lock:
                    requests=list(server.requests[case])
                observed[case]=evidence_for(root,case,item,requests)
                observed[case]["real_browser_lifecycle_verified"] = item.get("boundedLifecycleVerified") is True
                diagnostic = item.get("lifecycleDiagnostic")
                if isinstance(diagnostic, dict):
                    assert set(diagnostic) == {"stage", "refused", "downloadIDAssigned"}
                    assert type(diagnostic["stage"]) is int and 0 <= diagnostic["stage"] <= 4
                    assert all(type(diagnostic[key]) is bool for key in ("refused", "downloadIDAssigned"))
                    observed[case]["real_browser_lifecycle_diagnostic"] = diagnostic
                if case != "cooperative":
                    assert not observed[case]["real_browser_lifecycle_verified"], "Invalid range was accepted by lifecycle validator"
                if case!="cooperative":
                    assert not observed[case]["fixture_prefix_eligible"], observed[case]
                page.close()
            composed = composed_suffix(suffix_test, root, observed["cooperative"]) if suffix_test else None
            if composed is not None:
                with server.account_lock:
                    assert server.requests["cooperative"] == observed["cooperative"]["origin"], (
                        "Browser origin received additional requests during suffix composition")
            evidence = {"scope":"Chrome-owned loopback fixture only; no native resume, handoff, pause or cancellation",
                    "browser_version":attached.version,
                    "prefix_bytes":PREFIX,"prefix_sha256":hashlib.sha256(DATA[:PREFIX]).hexdigest(),
                    "full_bytes":len(DATA),"full_sha256":hashlib.sha256(DATA).hexdigest(),
                    "results":observed,"production_exclusive_transfer_qualified":False}
            if composed is not None:
                evidence["composed_fixture"] = {
                    "scope": "Chrome HTTP prefix and isolated Go TLS suffix; no production ownership transition",
                    "browser_request_count": 1,
                    **composed,
                }
            return evidence
        finally:
            if process is not None:
                stop_process(process)
            server.shutdown()
            thread.join(timeout=3)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser",required=True,type=Path)
    p.add_argument("--headed",action="store_true")
    p.add_argument("--output",type=Path)
    p.add_argument("--suffix-test", type=Path, help="opt-in compiled Go downloader test executable")
    args=p.parse_args()
    suffix_test = args.suffix_test.resolve(strict=True) if args.suffix_test else None
    evidence=json.dumps(run(args.browser.resolve(strict=True),args.headed,suffix_test),indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(evidence+"\n",encoding="utf-8")
    print(evidence)
