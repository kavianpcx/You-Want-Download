"""Paired-review page interaction; real headless DOM, explicit stubbed browser APIs.

This fixture never claims successful Windows native messaging or an actual file
transfer. It checks user permission and browser ownership invariants independently
of desktop evidence.
"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

STUB = r"""
window.qa = {permissions:0, grants:[], downloads:[], searches:[], requests:[], mode:'allow'};
const events={};
for(const name of ['onBeforeRequest','onBeforeSendHeaders','onHeadersReceived','onResponseStarted',
  'onBeforeRedirect','onErrorOccurred']){
  events[name]={listeners:new Set(),addListener(cb){
    if(qa.mode!=='replay')throw Error('observation unavailable');
    this.listeners.add(cb);
  },removeListener(cb){this.listeners.delete(cb)},fire(packet){for(const cb of this.listeners)cb(packet)}};
}
window.chrome = {
  webRequest:events,
  permissions: {request: async grant => {qa.permissions++; qa.grants.push(grant); return qa.mode !== 'deny';}},
  storage: {session: {get:async()=>({}),set:async()=>{}}},
  downloads: {
    download:async arg=>{
      qa.downloads.push(arg);
      qa.started=Date.now()-3;
      if(qa.mode==='replay'){
        const event={url:arg.url,initiator:'chrome-extension://'+'a'.repeat(32),requestId:'observed',
          method:'GET',statusCode:200,fromCache:false,timeStamp:qa.started};
        events.onBeforeRequest.fire(event);
        events.onBeforeSendHeaders.fire({...event,requestHeaders:arg.headers});
        events.onHeadersReceived.fire({...event,responseHeaders:[{name:'ETag',value:'"pin"'},{name:'Content-Length',value:'3'}]});
        events.onResponseStarted.fire({...event,timeStamp:qa.started+1});
      }
      return 24;
    },
    search:async arg=>{
      qa.searches.push(arg);
      return [{id:24,byExtensionId:'a'.repeat(32),incognito:false,url:qa.downloads[0].url,
        finalUrl:qa.mode==='redirect'?'https://else.example/file.zip':qa.downloads[0].url,
        state:qa.mode==='finished'?'complete':'in_progress',danger:'safe',paused:false,startTime:new Date(qa.started).toISOString()}];
    },
    cancel:()=>{throw new Error('test should not cancel');},
    pause:()=>{throw new Error('test should not pause');}
  },
  runtime:{
    id:'a'.repeat(32),
    getManifest:()=>({optional_permissions:['downloads','webRequest']}),
    getPlatformInfo:async()=>({os:new URL(location.href).searchParams.has('linux')?'linux':'win'}),
    sendNativeMessage: async (_,p)=>{
      qa.requests.push(p);
      if(p.check==='handoff-intake-v1') return {ok:qa.mode!=='unready',check:p.check};
      if(p.handoffIntake){
        if(qa.mode==='retry'&&qa.requests.filter(x=>x.handoffIntake).length===1)throw Error('fixture data not for display');
        return {ok:true,handoffIntake:'review-only'};
      }
      if(p.handoffOfferClaim) return {ok:true,handoffOffer:'observed-only'};
      if(p.handoffReplayEvidence) return {ok:true,handoffReplay:'received-browser-owned'};
      throw new Error('unsupported native command');
    }
  }
};
"""


class Silent(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def run(browser):
    extension = Path(__file__).resolve().parents[1] / "browser-extension"
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Silent, directory=str(extension))) as server, sync_playwright() as pw:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        chromium = pw.chromium.launch(executable_path=str(browser), headless=True)
        try:
            page = chromium.new_page()
            page.add_init_script(STUB)
            origin = f"http://127.0.0.1:{server.server_port}/handoff-pair.html"
            page.goto(origin)
            page.wait_for_function("() => !document.getElementById('start').disabled")
            assert page.evaluate("qa.permissions") == 0 and not page.evaluate("qa.downloads")
            page.locator("#address").fill("https://publisher.example/sample.zip?signature=never")
            page.locator("#start").click()
            assert page.evaluate("qa.permissions") == 0 and not page.evaluate("qa.downloads")
            page.locator("#address").fill("https://publisher.example/sample.zip")
            page.locator("#start").dblclick()
            page.locator("#pairing").wait_for(state="visible")
            assert page.evaluate("qa.permissions") == 1
            assert page.evaluate("qa.downloads") == [{"url": "https://publisher.example/sample.zip", "saveAs": False}]
            packet = page.evaluate("qa.requests[1].handoffIntake")
            assert packet["downloadId"] == 24 and packet["code"] == page.locator("#code").input_value()
            assert packet["profileKey"] != packet["code"] and "artifactFingerprint" not in packet
            desktop = {"nonce": "d" * 64, "artifactFingerprint": "e" * 64}
            page.locator("#response").fill(json.dumps(desktop))
            page.locator("#check").click()
            page.wait_for_function("() => document.getElementById('status').textContent.includes('remains browser-owned')")
            claim = page.evaluate("qa.requests[2].handoffOfferClaim")
            assert claim == dict(desktop, profileKey=packet["profileKey"], transaction=packet["transaction"], downloadId=24)
            assert page.evaluate("qa.searches.every(x=>x.id===24)")
            assert len(page.evaluate("qa.downloads")) == 1

            page.reload()
            page.wait_for_function("() => !document.getElementById('start').disabled")
            page.evaluate("qa.mode='retry'")
            page.locator("#address").fill("https://publisher.example/sample.zip")
            page.locator("#start").click()
            page.locator("#send").wait_for(state="visible")
            status = page.locator("#status")
            assert status.get_attribute("data-review-stage") == "native-intake-unavailable"
            assert "fixture data" not in status.inner_text()
            page.locator("#send").click()
            page.locator("#pairing").wait_for(state="visible")
            assert status.get_attribute("data-review-stage") == "review-code-ready"
            intents = page.evaluate("qa.requests.filter(x=>x.handoffIntake)")
            assert len(intents) == 2 and intents[0] == intents[1] and len(page.evaluate("qa.downloads")) == 1

            page.reload()
            page.wait_for_function("() => !document.getElementById('start').disabled")
            page.evaluate("qa.mode='deny'")
            page.locator("#address").fill("https://publisher.example/sample.zip")
            page.locator("#start").click()
            page.wait_for_function("() => document.getElementById('status').textContent.includes('not granted')")
            assert page.evaluate("qa.permissions") == 1 and not page.evaluate("qa.downloads")

            page.reload()
            page.wait_for_function("() => !document.getElementById('start').disabled")
            page.evaluate("qa.mode='redirect'")
            page.locator("#address").fill("https://publisher.example/sample.zip")
            page.locator("#start").click()
            page.locator("#send").wait_for(state="visible")
            page.locator("#send").click()
            page.wait_for_function("() => !document.getElementById('send').disabled")
            assert len(page.evaluate("qa.downloads")) == 1 and len(page.evaluate("qa.requests")) == 1
            assert not page.locator("#pairing").is_visible()
            page.reload()
            page.wait_for_function("() => !document.getElementById('start').disabled")
            page.locator("#address").fill("https://publisher.example/sample.zip")
            page.locator("#observe").check()
            page.locator("#start").click()
            page.wait_for_function("() => document.getElementById('status').textContent.includes('Could not start')")
            assert page.evaluate("qa.grants") == [{
                "permissions": ["downloads", "webRequest"],
                "origins": ["https://publisher.example/*"],
            }]
            # This mock does not expose a working webRequest surface. An opt-in
            # to unavailable proof may not fall through to a second route.
            assert not page.evaluate("qa.downloads")
            for finished in (False, True):
                page.reload()
                page.wait_for_function("() => !document.getElementById('start').disabled")
                page.evaluate("qa.mode='replay'")
                page.locator("#address").fill("https://publisher.example/sample.zip")
                page.locator("#observe").check()
                page.locator("#start").click()
                page.locator("#pairing").wait_for(state="visible")
                if finished:
                    page.evaluate("qa.mode='finished'")
                page.locator("#response").fill(json.dumps(desktop))
                page.locator("#check").click()
                page.wait_for_function("() => document.getElementById('status').textContent.includes('remains browser-owned')")
                evidence = page.evaluate("qa.requests.filter(x=>x.handoffReplayEvidence)")
                assert len(evidence) == (0 if finished else 1)
                if evidence:
                    data = evidence[0]["handoffReplayEvidence"]
                    assert data["claim"]["downloadId"] == 24
                    assert data["metadata"]["etag"] == '"pin"' and data["metadata"]["size"] == 3
                    assert set(data["metadata"]) == {"etag", "size", "requestAtMs", "responseAtMs", "downloadAtMs", "observedAtMs", "state"}
                    assert "Check protected replay" in page.locator("#status").inner_text()
                assert len(page.evaluate("qa.downloads")) == 1
            page.goto(origin+"?linux")
            page.wait_for_function("() => document.getElementById('status').textContent.includes('only in supported Windows')")
            assert not page.locator("#start").is_visible()
            assert not page.evaluate("qa.requests") and not page.evaluate("qa.downloads") and page.evaluate("qa.permissions")==0
            print("PASS: optional permission, signed-link refusal, one opt-in download ID, same-profile review-only frames, no retry download or cancel")
        finally:
            chromium.close()
            server.shutdown()
            thread.join(timeout=3)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", required=True, type=Path)
    run(p.parse_args().browser)
