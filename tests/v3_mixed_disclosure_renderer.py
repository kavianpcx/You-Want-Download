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
 PreviewMediaBatchRequest:async(token,req)=>{fixture.previewRequests.push(req);return req.choices.map(ch=>({id:ch.id,formatId:ch.formatId||(ch.id==='b'?'original':ch.id==='c'?'derivative':''),eligible:true,fileName:ch.id+'.zip',planToken:'plan-'+fixture.previewRequests.length}))},
 ConfirmMediaBatch:async(token,req)=>{fixture.confirmRequests.push(req);return req.choices.map(ch=>({id:ch.id,jobId:'job-'+ch.id}))}
});
"""
def run(page,url,design):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+BATCH+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
 panel=page.locator('#next-media-batch')
 def review():
  page.evaluate("window.openPastedDownloads(false)")
  assert page.evaluate("window.ywdMixedBatchOpen(['https://files.example/one.zip','https://commons.wikimedia.org/wiki/File:fixture.ogv','https://media.example/unstable'],{})")
  expect(panel.get_by_role('status')).to_contain_text('3 selected')
 def close():
  page.locator('#next-mixed-back').click()
  expect(page.locator('#next-inline-mixed-region')).to_have_count(0)
  page.keyboard.press('Escape')
  expect(page.locator('#add-dialog')).not_to_be_visible()
 review()
 compact=page.viewport_size['width']<=850
 if compact:panel.get_by_role('button',name='Output & location').click()
 more=panel.locator('summary').filter(has_text='More options')
 output=panel.locator('summary').filter(has_text='Output options')
 output.focus();output.press('Enter')
 quality=panel.get_by_role('combobox',name='Common quality');quality.focus();quality.press('End');expect(quality).to_have_value('original')
 more.focus();more.press('Enter')
 duplicates=panel.get_by_role('combobox',name='Existing files');duplicates.focus();duplicates.press('End');expect(duplicates).to_have_value('keep')
 assert page.evaluate('fixture.confirmRequests.length')==0
 # Both policy details live within one independently scrolling inspector.
 inspector=panel.locator('.next-batch-inspector');inspector.evaluate('e=>e.scrollTop=0')
 outside=duplicates.evaluate("e=>{const r=e.getBoundingClientRect(),c=e.closest('.next-batch-inspector').getBoundingClientRect();return r.top>=c.bottom||r.bottom<=c.top}")
 if compact:assert outside, 'Need genuinely offscreen child in compact review'
 duplicates.focus();duplicates.scroll_into_view_if_needed();assert more.evaluate('e=>e.parentElement.open')
 assert duplicates.evaluate("e=>{const r=e.getBoundingClientRect();return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===e}")
 expect(duplicates).to_have_value('keep');quality.focus();quality.scroll_into_view_if_needed();assert output.evaluate('e=>e.parentElement.open');expect(quality).to_have_value('original')
 if compact:
  panel.get_by_role('button',name='Back to items').click();panel.get_by_role('button',name='Output & location').click();expect(quality).to_have_value('original');expect(duplicates).to_have_value('keep')
 expect(panel.locator('.next-media-split>.next-primary')).to_be_enabled();assert page.evaluate("fixture.previewRequests.at(-1).duplicateAction==='keep'&&fixture.previewRequests.at(-1).preset.preference==='original'")
 close();review()
 if compact:panel.get_by_role('button',name='Output & location').click()
 # Fresh review must not inherit the previous draft's disclosure or decisions.
 assert not more.evaluate('e=>e.parentElement.open') and not output.evaluate('e=>e.parentElement.open')
 more.focus();more.press('Enter');expect(duplicates).to_have_value('')
 output.focus();output.press('Enter');expect(quality).to_have_value('recommended')
 assert page.evaluate('fixture.confirmRequests.length')==0
 close()
 print('PASS',design,'offscreen inspector child focus, within-session policy retained, fresh review resets disclosure and values, no admission')

with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for design in ['original','v2']:
   for width,height in [(1024,768),(800,560)]:
    page=browser.new_page(viewport={'width':width,'height':height});run(page,f'http://127.0.0.1:{server.server_port}/',design);page.close()
  browser.close()
