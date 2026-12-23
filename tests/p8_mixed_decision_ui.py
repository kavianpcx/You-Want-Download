"""Renderer A1-A3: real review component, deterministic bridge; never a packaged/provider claim."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json, os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
BASE=Path(__file__).resolve().parents[1]
SCRIPT=r'''
(()=>{
let version=0, items=[],state='review';
const f=(id,name,ext)=>({id,label:name,downloadable:true,mode:'video-audio',extension:ext});
const seed=()=>[
 {id:'zip-01',position:1,url:'https://files.test/archive.zip',status:'ready',direct:true,result:{}},
 {id:'video-02',position:2,url:'https://media.test/watch/2',status:'ready',result:{title:'Big buck bunny ecu',durationSeconds:3,formats:[f('original','OGV 480p','ogv'),f('web','WEBM 240p','webm')]}},
 {id:'audio-03',position:3,url:'https://files.test/tone.wav',status:'ready',direct:true,result:{}},
 {id:'failed-04',position:4,url:'https://media.test/watch/4',status:'unavailable',message:'Inspection unavailable',result:{title:'Unavailable title'}},
 {id:'signed-05',position:5,url:'https://files.test/signed.zip?one=1',status:'ready',direct:true,result:{}},
 {id:'signed-06',position:6,url:'https://files.test/signed.zip?two=2',status:'ready',direct:true,result:{}}
];
const snap=()=>({token:'review-'+version,state,items:JSON.parse(JSON.stringify(items))});
fixture.requests=[];fixture.confirmed=[];fixture.cancelled=[];fixture.retryIDs=[];fixture.pending=null;fixture.block=false;fixture.delay=false;fixture.forceSelectedUnavailable=false;
Object.assign(go.main.App,{
 StartMixedMediaBatch:async()=>{items=seed();version++;state='review';return snap()},
 StartMediaBatch:async()=>go.main.App.StartMixedMediaBatch(),
 MediaBatch:async()=>snap(),
 CancelMediaBatch:async t=>fixture.cancelled.push(t),
 RetryMediaBatchItem:async(t,id)=>{fixture.retryIDs.push(id);version++;if(fixture.forceSelectedUnavailable){const it=items.find(i=>i.id==='video-02');it.status='unavailable';it.message='Original no longer available'}return snap()},
 PreviewMediaBatchRequest:async(t,req)=>{
  fixture.requests.push({t,req});
  let rows=req.choices.map(ch=>{
   let it=items.find(i=>i.id===ch.id),fm=ch.formatId||'web',name=it.direct?new URL(it.url).pathname.split('/').pop():'Big buck bunny ecu.'+(fm==='original'?'ogv':'webm');
   let conflict=ch.id==='signed-06'&&req.choices.some(c=>c.id==='signed-05')&&req.duplicateAction!=='keep';
   let blocked=fixture.block&&ch.id==='video-02';
   if(ch.id==='signed-06'&&req.duplicateAction==='keep')name='signed (1).zip';
   return {id:ch.id,eligible:!conflict&&!blocked,fileName:name,formatId:it.direct?'':fm,sizeBytes:it.direct?0:279*1024,
     finalPath:(ch.directory||req.directory||'/default')+'/'+name,planToken:conflict||blocked?'':'plan-'+fixture.requests.length,
     message:conflict?'Filename already exists or conflicts with another selected item. Choose keep both or exclude this item.':blocked?'No available format matches the common preference; choose an individual format.':''}
  });
  if(rows.some(r=>!r.eligible))rows=rows.map(r=>({...r,planToken:''}));
  if(fixture.delay)return new Promise(resolve=>fixture.pending=()=>resolve(rows));
  return rows;
 },
 ConfirmMediaBatch:async(t,req)=>{fixture.confirmed.push(req);state='submitted';for(const it of items)if(req.choices.some(c=>c.id===it.id)){it.status='accepted';it.jobId='job-'+it.id}throw Error('fixture lost acknowledgement')}
});
})();
'''
def run(page,url,design,out):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+SCRIPT+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
 panel=page.locator('#next-media-batch');rows=panel.locator('.next-batch-row');confirm=panel.locator('.next-media-split>.next-primary')
 row=lambda id:panel.locator('[data-entry-id='+id+']')
 state=lambda:json.loads(panel.get_attribute('data-review-state'))
 receipts=[]
 def record(name):receipts.append({'step':name,'review':state(),'last_preview':page.evaluate('fixture.requests.at(-1)')})
 def open_review():
  page.evaluate("window.openPastedDownloads(false)")
  assert page.evaluate("window.ywdMixedBatchOpen(['https://files.test/archive.zip','https://media.test/watch/2','https://files.test/tone.wav','https://media.test/watch/4','https://files.test/signed.zip?one=1','https://files.test/signed.zip?two=2'])")
  expect(rows).to_have_count(6)
  page.wait_for_function("()=>JSON.parse(document.querySelector('#next-media-batch').dataset.reviewState).needsDecision.includes('signed-06')")
 open_review()
 # Compact keyboard boundary: closed row and timing details expose DOM
 # rectangles but are not sequential focus stops. Test actual Tab behavior
 # both with mixed list and media inspector, in both languages.
 page.set_viewport_size({'width':800,'height':560})
 for lang in ('en','fa'):
  page.evaluate('lang=>window.ywdSetLanguage(lang)',lang)
  for inspect_media in (False,True):
   if inspect_media:row('video-02').click()
   first=page.locator('#next-mixed-back');last=panel.locator('.next-batch-close')
   expect(first).to_be_visible();expect(last).to_be_visible()
   last.focus();expect(last).to_be_focused();page.keyboard.press('Tab');expect(first).to_be_focused()
   page.keyboard.press('Shift+Tab');expect(last).to_be_focused()
   assert page.evaluate('fixture.confirmed.length')==0
   if inspect_media:
    back=panel.get_by_role('button',name='Back to list' if lang=='en' else 'بازگشت به فهرست',exact=True)
    if back.is_visible():back.click()
 page.evaluate("window.ywdSetLanguage('en')")
 page.set_viewport_size({'width':1440,'height':900})
 vm=state();record('initial-conflict-vs-unavailable');assert vm['intent']==['zip-01','video-02','audio-03','signed-05','signed-06'];assert vm['needsDecision']==['signed-06'];assert vm['rows'][3]['checked'] is False
 expect(panel.locator('.next-batch-issue-title')).to_contain_text('signed.zip');expect(panel.get_by_role('status')).to_contain_text('4 ready · 1 needs a decision');expect(confirm).to_be_disabled();page.screenshot(path=str(out/f'{design}-decision-before.png'))
 # Box unchecked is separate from row focus. Inspect archive: no media controls.
 row('zip-01').click();expect(row('zip-01').get_by_role('checkbox')).to_be_checked();expect(panel.locator('.next-batch-format-chips')).not_to_be_visible();expect(panel.locator('.next-batch-item-detail')).to_contain_text('archive.zip');expect(panel.get_by_role('textbox',name='Item destination override')).to_be_visible()
 row('zip-01').focus();row('zip-01').press('Space');expect(row('zip-01').get_by_role('checkbox')).not_to_be_checked()
 row('zip-01').press('Space');expect(row('zip-01').get_by_role('checkbox')).to_be_checked()
 panel.get_by_role('textbox',name='Item destination override').fill('/alternate-folder');page.wait_for_function("()=>fixture.requests.at(-1).req.choices.some(x=>x.id==='zip-01'&&x.directory==='/alternate-folder')")
 # Resolve exact collision; unavailable discovery now poses no blocker.
 panel.get_by_role('button',name='Resolve conflict',exact=True).first.click();expect(panel.locator('.next-batch-item-detail')).to_contain_text('signed.zip');panel.get_by_role('button',name='Keep both filenames').click();expect(confirm).to_be_enabled();expect(panel.get_by_role('status')).to_contain_text('5 selected · 1 unavailable');assert state()['needsDecision']==[]
 record('collision-resolved');page.screenshot(path=str(out/f'{design}-decision-resolved.png'))
 search=panel.get_by_role('textbox',name='Filter media batch results');search.fill('signed');expect(rows).to_have_count(2);expect(panel.get_by_role('status')).to_contain_text('3 hidden selected');record('filtered-hidden-selected')
 panel.get_by_role('checkbox',name='Select visible').uncheck();expect(panel.get_by_role('status')).to_contain_text('3 selected');assert state()['intent']==['zip-01','video-02','audio-03']
 panel.get_by_role('checkbox',name='Select visible').check();expect(panel.get_by_role('status')).to_contain_text('5 selected');search.fill('')
 row('failed-04').click();expect(panel.locator('.next-batch-format-chips')).not_to_be_visible();panel.locator('.next-batch-item-detail').get_by_role('button',name='Retry').click();expect(confirm).to_be_enabled();assert page.evaluate("fixture.retryIDs.at(-1)==='failed-04'");assert not row('failed-04').get_by_role('checkbox').is_checked();assert state()['intent']==vm['intent'];record('retry-unavailable-unselected')
 # Scope and exact stale-validation guard. New format changes only selected video.
 row('video-02').click();expect(panel.locator('.next-batch-item-detail')).to_contain_text('Big buck bunny ecu');expect(panel.locator('.next-batch-format-chips')).to_be_visible();assert not panel.get_by_role('button',name='Edit output for 1 videos').count()
 page.evaluate("fixture.delay=true;fixture.pending=null")
 panel.get_by_role('button',name='OGV 480p',exact=True).click();page.wait_for_function('()=>Boolean(fixture.pending)');expect(confirm).to_be_disabled()
 row('video-02').get_by_role('checkbox').uncheck();page.evaluate('fixture.delay=false;fixture.pending()');expect(confirm).to_be_enabled();assert page.evaluate("!fixture.requests.at(-1).req.choices.some(x=>x.id==='video-02')")
 row('video-02').get_by_role('checkbox').check();expect(confirm).to_be_enabled();assert page.evaluate("fixture.requests.at(-1).req.choices.find(x=>x.id==='video-02').formatId==='original'&&fixture.requests.at(-1).req.choices.find(x=>x.id==='zip-01').formatId===''")
 # Previously selected media becomes unavailable: preserve checked intent.
 page.evaluate('fixture.forceSelectedUnavailable=true');row('failed-04').click();panel.locator('.next-batch-item-detail').get_by_role('button',name='Retry').click();expect(confirm).to_be_disabled();assert state()['needsDecision']==['video-02'];expect(row('video-02').get_by_role('checkbox')).to_be_checked();expect(row('video-02').get_by_role('checkbox')).to_be_disabled();record('retry-selected-unavailable-intent-preserved')
 # Excluding previously chosen failed item is a deliberate user action and
 # must not be required again for this review.
 panel.locator('.next-batch-issue').get_by_role('button',name='Exclude this item').click();expect(confirm).to_have_text('Download 4 now');expect(confirm).to_be_enabled();assert state()['needsDecision']==[];expect(row('video-02').get_by_role('checkbox')).not_to_be_checked();record('explicitly-excluded-selected-unavailable')
 # Cancel after a real decision and prove no admissions.
 page.locator('#next-mixed-back').click();assert page.evaluate('fixture.confirmed.length')==0;page.keyboard.press('Escape')
 open_review();row('signed-06').click();panel.get_by_role('button',name='Keep both filenames').click();expect(confirm).to_be_enabled()
 page.set_viewport_size({'width':800,'height':560});expect(confirm).to_be_in_viewport()
 # Compact inspector has intentional full-width mode, back restores filter/anchor/selection.
 if panel.locator('.next-batch-workspace').evaluate('e=>e.clientWidth')<693:
  row('video-02').click();expect(panel.get_by_role('button',name='Back to list')).to_be_visible();expect(panel.locator('.next-batch-format-chips')).to_be_visible();panel.get_by_role('button',name='Back to list').click();expect(row('video-02')).to_be_visible()
 page.screenshot(path=str(out/f'{design}-compact.png'))
 # Exercise the content container fallback below 692 px (separate from
 # supported packaged minimum): do not invent native 650 px evidence.
 page.set_viewport_size({'width':650,'height':560})
 panel.locator('[data-entry-id=signed-06]').scroll_into_view_if_needed()
 last=row('signed-06');box=last.get_by_role('checkbox');menu=last.locator('summary')
 for target in [box,menu]:
  target.scroll_into_view_if_needed()
  assert target.evaluate("e=>{const r=e.getBoundingClientRect(),l=e.closest('.next-media-items').getBoundingClientRect();return r.top>=l.top&&r.bottom<=l.bottom&&document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===e}")
 before_scroll=panel.locator('.next-media-items').evaluate('e=>e.scrollTop')
 last.click();expect(panel.get_by_role('button',name='Back to list')).to_be_visible();expect(panel.locator('.next-batch-item-detail')).to_contain_text('6. signed.zip');expect(confirm).to_be_in_viewport()
 panel.get_by_role('button',name='Back to list').click()
 assert abs(panel.locator('.next-media-items').evaluate('e=>e.scrollTop')-before_scroll)<3
 expect(last).to_be_focused();expect(last.get_by_role('checkbox')).to_be_checked()
 page.screenshot(path=str(out/f'{design}-container-fallback.png'))
 page.set_viewport_size({'width':800,'height':560})
 panel.get_by_role('button',name='Clear all selections').click();expect(confirm).not_to_be_visible();assert not state()['intent']
 row('zip-01').focus();row('zip-01').press('Space');row('zip-01').press('End');expect(row('signed-06')).to_be_focused();row('signed-06').press('Shift+Space');expect(confirm).to_be_enabled();assert state()['intent']==vm['intent']
 # Confirmation is one exact ordered ID payload, including lost ack recovery.
 record('final-selected-before-confirm')
 # A real DOM keyboard event (not HTMLElement.click) must activate exactly
 # once. The second Enter during/after the acknowledgement is harmless.
 confirm.focus();expect(confirm).to_be_focused();page.keyboard.press('Enter');page.keyboard.press('Enter');expect(panel.locator('#next-media-batch-receipts')).to_contain_text('Added')
 assert page.evaluate('fixture.confirmed.length')==1;assert page.evaluate("fixture.confirmed[0].choices.map(x=>x.id)")==vm['intent']
 (out/f'{design}-decision-receipts.json').write_text(json.dumps({'scope':'renderer bridge fixture only','cases':receipts,'confirmation':page.evaluate('fixture.confirmed')},indent=2))
 print('PASS',design,'six stable IDs, actual collision vs never-selectable discovery, focus/check separation, directory override, filter hidden count, retry intent preservation, stale revision, compact/keyboard, cancel and one exact receipt')
if __name__=='__main__':
 out=Path(os.environ.get('BATCH_EVIDENCE','/tmp/ywd-p8-mixed'));out.mkdir(parents=True,exist_ok=True)
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start()
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   for design in ['original','v2']:
    page=browser.new_page(viewport={'width':1440,'height':900});run(page,f'http://127.0.0.1:{server.server_port}/',design,out);page.close()
   browser.close()
