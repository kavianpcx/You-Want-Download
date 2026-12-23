"""Exact browser-renderer count aggregation comparison; not hydration timing."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,json,statistics
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_startup_collection_calls import FIXTURE,wait_ready
ROOT=Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1440,'height':900})
        page.add_init_script(BRIDGE+NEXT_BRIDGE+FIXTURE+"\nwindow.go.main.App.InterfaceDesign=async()=>'v2';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{};")
        page.goto(f'http://127.0.0.1:{server.server_port}/?existing');wait_ready(page)
        result=page.evaluate('''() => {
          const scopes=['all','downloading','queued','completed','error','paused'];
          const old=()=>Object.fromEntries(scopes.map(s=>[s,count(s)]));
          const verify=()=>{const a=old(),b=logicalCounts(); if(JSON.stringify(a)!==JSON.stringify(b))throw Error(JSON.stringify({a,b}));return b;};
          if(state.items.length!==10000)throw Error('wrong fixture');
          const idle=verify();
          const statuses=['completed','paused','queued','downloading','error','cancelled','held','unknown'];
          for(let i=0;i<state.items.length;i++){state.items[i].status=statuses[i%statuses.length];state.items[i].queueHeld=i%19===0;}
          const mixed=verify(); const samples=[];
          // Isolate only count aggregation; compare six previous raw-filter scans
          // with the new six-scope single pass, not whole hydration or UI work.
          const measure=f=>{const t=performance.now();for(let i=0;i<100;i++)f();return performance.now()-t};
          for(let i=0;i<8;i++){const a=i%2===0?measure(old):null;const b=measure(logicalCounts);samples.push({baseline_ms:a??measure(old),optimized_ms:b});}
          return {idle,mixed,samples};
        }''')
        print(json.dumps(result,indent=2)); print('Median 100 count calls baseline/optimized (ms)',statistics.median(s['baseline_ms'] for s in result['samples']),statistics.median(s['optimized_ms'] for s in result['samples']));browser.close()
