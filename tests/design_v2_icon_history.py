"""Large-history icon-cache/virtualization check with a local mocked Wails bridge."""
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright
from everyday_ui_smoke import BRIDGE, QuietHandler

BASE=Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1440,'height':900})
            page.add_init_script(BRIDGE+"""
window.go.main.App.InterfaceDesign=async()=>'v2';
window.go.main.App.ConfirmInterfaceDesignReady=async()=>{};
window.associationCalls=[];
window.go.main.App.DownloadTypeIconAt=async function(ext,size,refresh){
  associationCalls.push({ext,size,refresh});
  return 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGPQyfv/HwAE/AKZA3hCDgAAAABJRU5ErkJggg==';
};
""")
            page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
            page.wait_for_function('window.ywdV2Downloads')
            results=page.evaluate("""async() => {
              const types=['rar','zip','7z','pdf','docx','xlsx','mp4','iso','exe','msi'];
              fixture.jobs=Array.from({length:4000},(_,i)=>({id:'job-'+i,fileName:'Training resource '+i+'.'+types[i%types.length],
                url:'https://example.test/fixture/'+i+'.'+types[i%types.length],status:i<4?'downloading':'held',
                total:10000000,queueHeld:i>=4,downloaded:1000,speed:i<4?250000:0}));
              associationCalls.splice(0,associationCalls.length);
              fixture.emit();
              const list=document.querySelector('#download-list');
              const frame=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
              const observations=[];
              for(const ratio of [0,.15,.4,.7,1,.4,0]){
                list.scrollTop=Math.floor((list.scrollHeight-list.clientHeight)*ratio);
                list.dispatchEvent(new Event('scroll'));
                await frame();
                observations.push({ratio,mounted:list.querySelectorAll('.download-row').length,top:list.scrollTop});
              }
              return {history:fixture.jobs.length,observations,calls:[...associationCalls]};
            }""")
            assert results['history']==4000 and max(o['mounted'] for o in results['observations'])<=42,results
            keys={(x['ext'],x['size']) for x in results['calls']}
            assert len(keys)==len(results['calls'])<=10,results
            assert results['observations'][4]['top']>0 and results['observations'][-1]['top']==0,results
            print(json.dumps(results,indent=2))
            browser.close()
    finally:server.shutdown()
