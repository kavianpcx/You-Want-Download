"""Renderer fixture: visible artwork only, bounded concurrency and stale results."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
BASE=Path(__file__).resolve().parents[1]
JS=r'''
(()=>{let token=0;fixture.artRequests=[];fixture.artActive=0;fixture.artPeak=0;fixture.artwork=true;fixture.artDelay=70;
Object.assign(go.main.App,{
 StartMediaBatch:async()=>({token:'art-'+(++token),state:'review',collectionName:'Fixture artwork',items:Array.from({length:25},(_,i)=>({id:'item-'+i,position:i+1,url:'https://example.test/'+i,status:'ready',artwork:fixture.artwork,result:{title:'Track '+i,formats:[{id:'one',label:'Video',downloadable:true,extension:'mp4'}]}}))}),
 StartMixedMediaBatch:async()=>go.main.App.StartMediaBatch(),CancelMediaBatch:async()=>{},PreviewMediaBatchRequest:async(t,req)=>req.choices.map(c=>({id:c.id,eligible:true,formatId:'one',fileName:c.id+'.mp4',planToken:'fixture'})),
 MediaBatchThumbnail:async(token,id)=>{fixture.artRequests.push([token,id]);fixture.artActive++;fixture.artPeak=Math.max(fixture.artPeak,fixture.artActive);await new Promise(r=>setTimeout(r,fixture.artDelay));fixture.artActive--;return 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC90AAAAASUVORK5CYII='}
 });})();
'''
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for design in ['original','v2']:
   page=browser.new_page(viewport={'width':800,'height':560});page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JS+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};");page.goto(f'http://127.0.0.1:{server.server_port}/?existing');expect(page.locator('[data-id=older]')).to_be_visible();assert page.evaluate('fixture.artRequests.length')==0
   page.evaluate("window.openPastedDownloads(false)");assert page.evaluate("window.ywdMediaBatchOpen(['https://example.test/1'],'fixture')")
   rows=page.locator('#next-media-batch .next-batch-row');expect(rows).to_have_count(25);page.wait_for_function('()=>fixture.artRequests.length>=2&&fixture.artActive===0');initial=page.evaluate('fixture.artRequests.length');assert 0<initial<25,initial;assert page.evaluate('fixture.artPeak<=3');assert page.evaluate("fixture.artRequests.every(r=>r[0]==='art-1'&&r[1].startsWith('item-'))")
   rows.last.scroll_into_view_if_needed();page.wait_for_function("()=>fixture.artRequests.some(r=>r[1]==='item-24')");assert page.evaluate('fixture.artPeak<=3')
   page.evaluate('fixture.artDelay=700');rows.nth(12).scroll_into_view_if_needed();page.locator('#next-mixed-back').click();page.evaluate('fixture.artwork=false');assert page.evaluate("window.ywdMediaBatchOpen(['https://example.test/2'],'fixture')")
   expect(rows).to_have_count(25);page.wait_for_timeout(900);assert page.locator('#next-media-batch .next-batch-art img').count()==0;assert page.evaluate("!fixture.artRequests.some(r=>r[0]==='art-2')");print('PASS',design,'initial '+str(initial)+'/25 lazily requested, max 3, scroll schedules last, old session does not repaint new rows');page.close()
  browser.close()
