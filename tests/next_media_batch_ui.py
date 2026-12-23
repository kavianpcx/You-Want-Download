"""Renderer bridge fixture for media batch and direct URL routing. Not live service proof."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE,fill_value,wait_js,VIDEO,OTHER,SPOTIFY,DIRECT
from next_phase2_features_ui import PHASE2
BASE=Path(__file__).resolve().parents[1]
BATCH=r'''
fixture.mediaBatches=[];fixture.pendingPreview=null;fixture.mediaBatchState='review';
const batchItems=[{id:'a',url:'https://www.youtube.com/watch?v=fixture01',status:'ready',result:{title:'Fixture one',formats:[{id:'mp4',label:'720p MP4',extension:'mp4',downloadable:true},{id:'m4a',label:'M4A audio',extension:'m4a',downloadable:true}]}},{id:'b',url:'https://vimeo.com/fixture02',status:'ready',result:{title:'Fixture two',formats:[{id:'webm',label:'720p WebM',extension:'webm',downloadable:true}]}},{id:'c',url:'https://open.spotify.com/track/fixture',status:'metadata-only',message:'Protected stream not offered',result:{title:'Metadata fixture',formats:[]}}];
Object.assign(go.main.App,{
 StartMixedMediaBatch:async links=>go.main.App.StartMediaBatch(links,''),
 StartMediaBatch:async(links,collectionToken)=>{fixture.calls.push(['media-batch-start',links,collectionToken]);fixture.mediaBatchState='review';return {token:'batch-1',state:'review',items:batchItems}},
 MediaBatch:async()=>({token:'batch-1',state:fixture.mediaBatchState,items:batchItems}),
 CancelMediaBatch:async token=>{fixture.calls.push(['media-batch-cancel',token]);fixture.mediaBatchState='cancelled'},
 PreviewMediaBatch:async(token,preset,choices)=>{fixture.calls.push(['media-batch-preview',token,preset,choices]);const rows=choices.map(c=>({id:c.id,formatId:c.formatId||(c.id==='a'?'mp4':'webm'),fileName:c.id+'.mp4',eligible:true,sizeBytes:1024}));if(fixture.delayPreview)return new Promise(resolve=>fixture.pendingPreview=()=>resolve(rows));return rows},
 ConfirmMediaBatch:async(token,req)=>{fixture.calls.push(['media-batch-confirm',token,req]);return {items:req.choices.map(c=>({...c,jobId:'fixture-job-'+c.id,fileName:c.id+'.mp4'}))}},
});
'''
def run(page,url,design):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+BATCH+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};")
 page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible();page.evaluate('window.openPastedDownloads(false)');page.evaluate('()=>window.ywdMediaBatchOpen(["'+VIDEO+'","'+OTHER+'","'+SPOTIFY+'"],"fixture-token")')
 panel=page.locator('#next-media-batch')
 rows=panel.locator('.next-batch-row');expect(rows).to_have_count(3);assert rows.nth(2).get_by_role('checkbox').is_disabled();confirm=panel.locator('button.next-primary').last;expect(confirm).to_be_disabled()
 panel.get_by_role('checkbox',name='Select available items on this page').check();expect(rows.nth(0).get_by_role('checkbox')).to_be_checked();expect(rows.nth(1).get_by_role('checkbox')).to_be_checked();expect(rows.nth(2).get_by_role('checkbox')).not_to_be_checked()
 filterbox=panel.get_by_role('textbox',name='Filter media batch results');fill_value(filterbox,'Fixture one');expect(rows).to_have_count(1);expect(panel.get_by_role('status')).to_contain_text('1 outside this page');assert page.evaluate("!fixture.calls.some(c=>c[0]==='media-batch-confirm')")
 rows.nth(0).locator('summary').click();override=rows.nth(0).get_by_role('combobox');override.select_option('m4a');preview=panel.get_by_role('button',name='Preview selected formats');page.evaluate('fixture.delayPreview=true');preview.click();wait_js(page,'Boolean(fixture.pendingPreview)')
 # A late preview must not re-enable confirmation after a different selection.
 rows.nth(0).get_by_role('checkbox').uncheck();page.evaluate('fixture.pendingPreview();fixture.delayPreview=false');page.wait_for_timeout(500);expect(confirm).to_be_disabled()
 fill_value(filterbox,'');expect(rows).to_have_count(3);rows.nth(0).get_by_role('checkbox').check();preview.click();expect(confirm).to_be_enabled();expect(panel.locator('#next-media-batch-preview')).to_contain_text('a.mp4');assert page.evaluate("!fixture.calls.some(c=>c[0]==='media-batch-confirm')")
 confirm.click();wait_js(page,"fixture.calls.filter(c=>c[0]==='media-batch-confirm').length===1");assert page.evaluate("fixture.calls.find(c=>c[0]==='media-batch-confirm')[2].choices.some(c=>c.id==='a'&&c.formatId==='m4a')");expect(panel.get_by_role('status')).to_contain_text('2 downloads accepted');expect(panel.locator('#next-media-batch-receipts')).to_contain_text('Added')
 # Ordinary direct batch stays out of media workflow; no external request or added job.
 assert page.evaluate("window.ywdNextCheckBatch(['https://files.example/a.zip','https://files.example/b.pdf'],()=>true).then(r=>r.handled===false)")
 assert page.evaluate("fixture.calls.filter(c=>c[0]==='media-batch-start').length===1")
 if os.environ.get('BATCH_ONLY'):
  print('PASS',design,'batch selection, hidden scope, format override, stale preview invalidation, one confirmation, ordinary batch routing');return
 # Large bounded collection: test metadata paging, explicit selection budget,
 # preserved hidden selections and exact URL deduplication (no live provider).
 page.evaluate("""()=>{fixture.resolve=(raw,token)=>({token,result:{kind:'playlist',source:'youtube',status:'metadata-only',title:'Large authorized fixture collection',collectionCount:120,enumeratedCount:50,unavailableCount:2,collectionTruncated:true,formats:[],items:Array.from({length:50},(_,i)=>({id:'id-'+i,title:'Track '+String(i+1).padStart(2,'0'),creator:'Artist '+(i+1),album:'Fixture album',url:i===3?'https://www.youtube.com/watch?v=fixture-0':'https://www.youtube.com/watch?v=fixture-'+i,availability:i===4?'private':''}))}})}""")
 page.locator('#next-mixed-back').click();expect(page.locator('#next-inline-mixed-region')).to_have_count(0);page.get_by_role('button',name='Close Add URLs',exact=True).click();expect(page.locator('#add-dialog')).not_to_be_visible();page.evaluate('window.openPastedDownloads(false)');fill_value(page.locator('#add-url'),'https://www.youtube.com/playlist?list=fixture-large');expect(page.locator('#paste-start')).to_contain_text('Configure selected media');page.locator('#paste-start').click()
 items=page.locator('#next-media-items');summary=page.locator('#next-media-items-summary')
 first_all=page.locator('#next-media-results').get_by_role('checkbox',name='Select this page')
 expect(items.locator('li')).to_have_count(25)
 expect(page.locator('#next-media-enumeration-summary')).to_contain_text('50 inspected · 2 unavailable · 120 total reported · Partial enumeration')
 expect(items.get_by_role('checkbox',name='Select Track 04')).to_be_disabled()
 expect(items.get_by_role('checkbox',name='Select Track 05')).to_be_disabled()
 first_all.check();expect(summary).to_contain_text('23/1000 selected')
 page.locator('#next-media-results').get_by_role('button',name='Next page').click();expect(items.locator('li')).to_have_count(25);expect(summary).to_contain_text('23 off this page')
 page.locator('#next-media-results').get_by_role('checkbox',name='Select this page').check();expect(summary).to_contain_text('48/1000 selected')
 expect(page.locator('#next-media-results').get_by_role('button',name='Next page')).to_be_disabled()
 assert page.evaluate("fixture.calls.filter(c=>c[0]==='media-batch-start').length===1"),'selection silently started a batch'
 fill_value(page.locator('#next-media-items-search'),'Artist 50')
 expect(items.locator('li')).to_have_count(1);expect(summary).to_contain_text('47 off this page');expect(items.get_by_role('checkbox')).to_be_checked()
 page.evaluate("window.ywdSetLanguage('fa')")
 expect(summary).to_contain_text('خارج از صفحه')
 page.evaluate("window.ywdSetLanguage('en')")
 expect(summary).to_contain_text('47 off this page')
 page.locator('#next-media-items-clear').click()
 expect(summary).to_contain_text('0/1000 selected');expect(items.get_by_role('checkbox')).to_be_enabled()
 items.get_by_role('checkbox').check();expect(summary).to_contain_text('1/1000 selected')
 page.get_by_role('button',name='Review selected items').click()
 wait_js(page,"fixture.calls.filter(c=>c[0]==='media-batch-start').length===2")
 assert page.evaluate("fixture.calls.filter(c=>c[0]==='media-batch-start').at(-1)[1].join('')==='https://www.youtube.com/watch?v=fixture-49'")
 assert page.evaluate("fixture.calls.filter(c=>c[0]==='media-batch-confirm').length===1"),'collection review started a transfer without confirmation'
 print('PASS',design,'batch selection, hidden scope, format override, stale preview invalidation, one confirmation, ordinary batch routing, bounded collection paging and exact URL review')
if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   try:
    for design in ['original','v2']:
     p=browser.new_page(viewport={'width':1024,'height':690});run(p,url,design);p.close()
   finally:browser.close()
