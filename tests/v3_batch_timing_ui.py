"""Renderer fixture: timing menu selection/preview bound; no real remote transfers."""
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
BATCH=r"""
const batchItems=[
 {id:'a',direct:true,url:'https://files.example/one.zip',status:'ready',result:{}},
 {id:'b',url:'https://commons.wikimedia.org/wiki/File:fixture.ogv',status:'ready',result:{title:'Publisher fixture',formats:[{id:'original',mode:'video-audio',label:'Original OGV',extension:'ogv',downloadable:true,canHold:true}]}},
 {id:'c',url:'https://media.example/unstable',status:'ready',result:{title:'Unstable media fixture',formats:[{id:'derivative',mode:'video-audio',label:'720p MP4',extension:'mp4',downloadable:true}]}}
];
fixture.previewRequests=[];fixture.confirmRequests=[];
Object.assign(go.main.App,{
 StartMixedMediaBatch:async()=>({token:'fixture-batch',state:'review',items:batchItems}),
 StartMediaBatch:async()=>({token:'fixture-batch',state:'review',items:batchItems}),
 CancelMediaBatch:async()=>{},
 MediaBatch:async()=>({token:'fixture-batch',state:'review',items:batchItems}),
 PreviewMediaBatchRequest:async(token,req)=>{fixture.previewRequests.push(req);return req.choices.map(ch=>({id:ch.id,formatId:ch.formatId||(ch.id==='b'?'original':ch.id==='c'?'derivative':''),eligible:true,fileName:ch.id+'.zip'}))},
 ConfirmMediaBatch:async(token,req)=>{fixture.confirmRequests.push(req);return req.choices.map(ch=>({id:ch.id,jobId:'job-'+ch.id}))}
});
"""
def run(page,url,design):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+BATCH+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
 page.evaluate("window.openPastedDownloads(false)")
 assert page.evaluate("window.ywdMixedBatchOpen(['https://files.example/one.zip','https://commons.wikimedia.org/wiki/File:fixture.ogv','https://media.example/unstable'],{queues:[{id:'later',name:'Later'},{id:'scheduled',name:'Scheduled',scheduledAt:'2035-10-12T08:30:00Z'},{id:'running',name:'Running',running:true}]})")
 panel=page.locator('#next-media-batch');expect(panel.get_by_role('status')).to_contain_text('3 selected')
 # Keyboard opens the exact advanced disclosure and can select both policies.
 if page.viewport_size['width']<=850:panel.get_by_role('button',name='Output & location').click()
 more=panel.locator('summary').filter(has_text='More options');more.focus();more.press('Enter')
 duplicates=panel.get_by_role('combobox',name='Existing files');expect(duplicates).to_be_visible();duplicates.focus()
 # The previously focused select could be obscured by the sticky footer.
 # Verify actual hit testing, not just DOM visibility and keyboard events.
 duplicates.scroll_into_view_if_needed()
 assert duplicates.evaluate("e=>{let r=e.getBoundingClientRect();return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===e}")
 duplicates.press('End');expect(duplicates).to_have_value('keep')
 more.focus();more.press('Enter');expect(duplicates).not_to_be_visible()
 if page.viewport_size['width']<=850:panel.get_by_role('button',name='Back to items').click()
 first=panel.get_by_role('checkbox',name='Select one.zip');first.focus();first.press('Space');expect(first).not_to_be_checked()
 master=panel.get_by_role('checkbox',name='Select all available');assert master.evaluate('(e)=>e.indeterminate');master.focus();master.press('Space');expect(master).to_be_checked();expect(first).to_be_checked()
 assert page.evaluate('fixture.confirmRequests.length')==0
 menu=panel.locator('.next-media-timing');trigger=menu.locator('summary');confirm=panel.locator('.next-media-split>.next-primary')
 trigger.click()
 expect(menu.get_by_role('button',name='Add to list')).to_be_disabled()
 expect(menu.get_by_role('button',name='Add to queue')).to_be_disabled()
 trigger.click()
 expect(confirm).to_have_text('Download 3 now');expect(confirm).to_be_enabled()
 panel.locator('[data-entry-id=c]').get_by_role('checkbox').uncheck()
 panel.locator('[data-entry-id=b]').get_by_role('checkbox').uncheck()
 expect(confirm).to_have_text('Download now');expect(confirm).to_be_enabled()
 assert page.evaluate("fixture.previewRequests.at(-1).choices.map(c=>c.id).join(',')==='a'")
 trigger.click();menu.get_by_role('button',name='Add to list').click()
 expect(confirm).to_have_text('Add to list')
 expect(confirm).to_be_enabled()
 assert page.evaluate("fixture.previewRequests.at(-1).hold===true&&fixture.previewRequests.at(-1).choices.map(c=>c.id).join(',')==='a'")
 trigger.click();menu.get_by_role('button',name='Add to queue').click()
 expect(confirm).to_be_disabled()
 panel.get_by_role('combobox',name='Destination queue').select_option('later')
 expect(confirm).to_have_text('Add 1 to Later');expect(confirm).to_be_enabled()
 assert page.evaluate("fixture.previewRequests.at(-1).queueId==='later'&&!fixture.previewRequests.at(-1).hold")
 panel.get_by_role('combobox',name='Destination queue').select_option('scheduled')
 expect(panel.locator('.next-batch-timing-reason')).to_contain_text('Next start:')
 expect(confirm).to_have_text('Add 1 to Scheduled');expect(confirm).to_be_enabled()
 assert page.evaluate("fixture.previewRequests.at(-1).queueId==='scheduled'")
 panel.get_by_role('combobox',name='Destination queue').select_option('running')
 expect(panel.locator('.next-batch-timing-reason')).to_contain_text('May start immediately')
 expect(confirm).to_have_text('Add 1 to Running');expect(confirm).to_be_enabled()
 assert page.evaluate("fixture.previewRequests.at(-1).queueId==='running'")

 panel.locator('[data-entry-id=b]').get_by_role('checkbox').check()
 expect(confirm).to_be_disabled();assert not panel.get_by_role('button',name='Preview selected formats').count()
 trigger.click();menu.get_by_role('button',name='Download now').click()
 if page.viewport_size['width']<=850:panel.get_by_role('button',name='Output & location').click()
 output=panel.locator('summary').filter(has_text='Output options');output.focus();output.press('Enter');quality=panel.get_by_role('combobox',name='Common quality');expect(quality).to_be_visible();quality.focus();quality.press('End');expect(quality).to_have_value('original')
 trigger.click();expect(menu.get_by_role('button',name='Add to list')).to_be_enabled();menu.get_by_role('button',name='Add to list').click()
 expect(confirm).to_have_text('Add 2 to list');expect(confirm).to_be_enabled()
 assert page.evaluate("fixture.previewRequests.at(-1).hold===true&&fixture.previewRequests.at(-1).choices.map(c=>c.id).join(',')==='a,b'")
 assert page.evaluate('fixture.confirmRequests.length')==0
 confirm.evaluate('(e)=>{e.click();e.click()}')
 page.wait_for_function('fixture.confirmRequests.length===1')
 assert page.evaluate("fixture.confirmRequests[0].hold===true&&fixture.confirmRequests[0].choices.map(c=>c.id).join(',')==='a,b'")
 print('PASS',design,'timing exact selection, no silent fallback/subset, stale preview invalidation, one held receipt')
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for design in ['original','v2']:
   for width,height in [(1024,768),(800,560)]:
    page=browser.new_page(viewport={'width':width,'height':height});run(page,f'http://127.0.0.1:{server.server_port}/',design);page.close()
  browser.close()
