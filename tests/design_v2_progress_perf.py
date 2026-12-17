"""Controlled Chromium UI comparison, not native CPU/GPU or network throughput."""
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright
from everyday_ui_smoke import BRIDGE, QuietHandler

BASE=Path(os.environ.get('YWD_PERF_SOURCE_ROOT',Path(__file__).resolve().parents[1])).resolve(strict=True)
ROWS=int(os.environ.get('YWD_PERF_HISTORY_ROWS','1030'))
assert 100<=ROWS<=10000, 'Use an isolated fixture of 100 to 10,000 rows'
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1440,'height':900})
        page.add_init_script(BRIDGE+"""
window.go.main.App.InterfaceDesign=async()=>'v2';
window.go.main.App.ConfirmInterfaceDesignReady=async()=>{};
""")
        page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
        page.wait_for_function('window.ywdV2Downloads')
        results=page.evaluate("""(length) => {
         fixture.jobs=Array.from({length},(_,i)=>({id:'job-'+i,fileName:'Fixture archive '+i+'.zip',
          url:'https://example.test/fixture/'+i+'.zip',status:i<4?'downloading':'held',total:10000000,
          queueHeld:i>=4,downloaded:1000,speed:i<4?250000:0}));
         fixture.emit();
         const list=document.querySelector('#download-list'),patch=window.ywdV2Downloads.patchWindow;
         const series=(enabled)=>{
          window.ywdV2Downloads.patchWindow=enabled?patch:null;
          const time=[];let listMutations=0;
          const watcher=new MutationObserver(()=>{});
          watcher.observe(list,{childList:true});
          for(let i=0;i<34;i++){
           for(const job of fixture.jobs.slice(0,4)){job.downloaded+=5000;job.speed+=200;}
           const start=performance.now();
           fixture.emit();
           const elapsed=performance.now()-start;
           const mutations=watcher.takeRecords().length;
           if(i>=4){time.push(elapsed);listMutations+=mutations;}
          }
          watcher.disconnect();
          time.sort((a,b)=>a-b);
          return {medianSyncMs:Math.round((time[14]+time[15])*50)/100,p95SyncMs:time[28],
           topLevelChildMutations:listMutations,mountedRows:list.querySelectorAll('.download-row').length,samples:time.length};
         };
         const rebuiltEachTick=series(false),patched=series(true);
         window.ywdV2Downloads.patchWindow=patch;
         return {listed:fixture.jobs.length,active:4,rebuiltEachTick,patched};
        }""", ROWS)
        assert results['patched']['topLevelChildMutations']==0,results
        assert results['rebuiltEachTick']['topLevelChildMutations']>=30,results
        assert results['patched']['mountedRows']<60,results
        print(json.dumps(results,indent=2))
        browser.close()
