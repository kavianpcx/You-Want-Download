"""Renderer-only controlled ten-item regression. Native tagged fixture independently
proves actual media payloads and stable restarted history; this guards context IDs."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import argparse, json, os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
from p8_playlist_route import FIXTURE,route
BASE=Path(__file__).resolve().parents[1]
SCRIPT=r'''
(()=>{
let version=0, items=[],state='review';
const format=(id,ext)=>({id,label:id==='mp4'?'MP4 360p':'WebM 360p',downloadable:true,mode:'video-audio',extension:ext});
const seed=()=>Array.from({length:10},(_,k)=>{const i=k+1;return {id:'track-'+i,position:i,url:'https://www.youtube.com/watch?v=fixture-'+i,status:i===3?'unavailable':'ready',message:i===3?'Fixture discovery unavailable':'',result:{title:'QA track '+String(i).padStart(4,'0'),durationSeconds:2,creator:'Controlled fixture',formats:i===3?[]:[format('mp4','mp4'),format('webm','webm')]}}});
const snap=()=>({token:'review-'+version,state,collectionName:'QA playlist 10',items:JSON.parse(JSON.stringify(items))});
fixture.requests=[];fixture.confirmed=[];fixture.cancelled=[];fixture.retryIDs=[];fixture.retryStarted=null;fixture.retryResolved=null;
Object.assign(go.main.App,{
 StartMediaBatch:async()=>{items=seed();version++;state='review';return snap()},
 StartMixedMediaBatch:async()=>go.main.App.StartMediaBatch(),
 MediaBatch:async()=>snap(),
 CancelMediaBatch:async t=>fixture.cancelled.push(t),
 RetryMediaBatchItem:async(t,id)=>{fixture.retryIDs.push(id);return new Promise(resolve=>{fixture.retryStarted=()=>{version++;state='resolving';const item=items.find(i=>i.id===id);item.status='resolving';resolve(snap())};fixture.retryResolved=()=>{state='review';const item=items.find(i=>i.id===id);item.status='ready';item.message='';item.result.formats=[format('mp4','mp4'),format('webm','webm')]}})},
 PreviewMediaBatchRequest:async(t,req)=>{
  fixture.requests.push({t,req});return req.choices.map(ch=>{const it=items.find(i=>i.id===ch.id),fm=ch.formatId||'mp4',name=it.result.title+'.'+fm;
   return {id:ch.id,eligible:true,fileName:name,formatId:fm,sizeBytes:279765,finalPath:(ch.directory||req.directory||'/default')+'/'+name,planToken:'plan-'+fixture.requests.length,message:''}
  })
 },
 ConfirmMediaBatch:async(t,req)=>{fixture.confirmed.push(req);state='submitted';return req.choices.map(c=>({id:c.id,jobId:'job-'+c.id,fileName:items.find(i=>i.id===c.id).result.title+'.'+(c.formatId||'mp4')}))}
});
})();
'''
def run(page,website,design,out,before):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+FIXTURE+SCRIPT+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(website+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
 panel=page.locator('#next-media-batch');dialog=page.locator('#add-dialog')
 rows=panel.locator('.next-batch-row');search=panel.get_by_role('textbox',name='Filter media batch results');inspector=panel.locator('.next-batch-inspector');details=panel.locator('.next-batch-item-detail');chips=panel.locator('.next-batch-format-chips');confirm=panel.locator('.next-media-split>.next-primary')
 row=lambda id:panel.locator('.next-batch-row[data-entry-id='+id+']')
 state=lambda:json.loads(panel.get_attribute('data-review-state'))
 records=[]
 def record(step):
  vm=state();records.append({'step':step,'review':vm,'inspector':details.inner_text(),'active':page.evaluate("document.activeElement?.getAttribute('aria-label')||document.activeElement?.textContent?.trim()"),'preview':page.evaluate('fixture.requests.at(-1)')})
 def open_review():
  route(page,'https://www.youtube.com/playlist?list=10');expect(rows).to_have_count(10);expect(confirm).to_be_enabled()
 def clear():
  if not before:panel.get_by_role('button',name='More selection actions').click()
  panel.get_by_role('button',name='Clear all selections').click()
 def select_and_retry():
  clear();expect(confirm).not_to_be_visible();stable_height=dialog.bounding_box()['height']
  row('track-2').get_by_role('checkbox').check();row('track-7').get_by_role('checkbox').check()
  row('track-2').click();chips.get_by_role('button',name='MP4 360p',exact=True).click();expect(details).to_contain_text('QA track 0002.mp4')
  row('track-7').click();chips.get_by_role('button',name='WebM 360p',exact=True).click();expect(details).to_contain_text('QA track 0007.webm')
  assert state()['intent']==['track-2','track-7']
  row('track-3').click();details.get_by_role('button',name='Retry').click();page.wait_for_function('()=>Boolean(fixture.retryStarted)')
  if not before:
   search.fill('QA track 0007');expect(inspector).to_have_attribute('data-inspected-id','track-7')
   search.fill('QA track 0002');expect(inspector).to_have_attribute('data-inspected-id','track-2')
  search.fill('QA track 0002');expect(rows).to_have_count(1);expect(search).to_be_focused();record('filtered-before-retry-response')
  page.screenshot(path=str(out/f'{design}-filter2-during-retry.png'))
  page.evaluate('fixture.retryStarted()');expect(rows).to_have_count(1);expect(search).to_be_focused()
  if not before:expect(inspector).to_have_attribute('data-inspected-id','track-2')
  page.evaluate('fixture.retryResolved()');expect(confirm).to_be_enabled();expect(search).to_be_focused();record('filtered-after-retry-response')
  if before:
   expect(details).to_contain_text('QA track 0003')
   page.screenshot(path=str(out/f'{design}-filter2-after-retry.png'))
   return
  expect(details).to_contain_text('QA track 0002.mp4');expect(inspector).to_have_attribute('data-inspected-id','track-2')
  expect(chips.get_by_role('button',name='MP4 360p',exact=True)).to_have_attribute('aria-pressed','true')
  page.screenshot(path=str(out/f'{design}-filter2-after-retry.png'))
  # Explicit stable-ID inspection before the final filename assertion.
  row('track-2').click();expect(inspector).to_have_attribute('data-inspected-id','track-2');expect(details).to_contain_text('QA track 0002.mp4')
  panel.get_by_role('button',name='Show 1 hidden').click();expect(rows).to_have_count(10);expect(row('track-7')).to_be_focused();expect(inspector).to_have_attribute('data-inspected-id','track-7');expect(details).to_contain_text('QA track 0007.webm')
  assert state()['intent']==['track-2','track-7']
  # Multiple matching results that hide the prior inspector must not choose arbitrary first row.
  search.fill('QA track 0010');expect(inspector).to_have_attribute('data-inspected-id','track-10')
  search.fill('QA track 000');expect(rows).to_have_count(9);expect(inspector).to_have_attribute('data-inspected-id','');expect(details).to_contain_text('Select a visible row to inspect it.');expect(search).to_be_focused()
  # Rapid edits, multi-match with hidden inspector, zero matches and Escape clear.
  search.fill('QA track 0007');expect(inspector).to_have_attribute('data-inspected-id','track-7');expect(search).to_be_focused()
  search.fill('');search.fill('QA track 0002');search.fill('no such track')
  expect(rows).to_have_count(0);expect(inspector).to_have_attribute('data-inspected-id','');expect(chips).not_to_be_visible();expect(search).to_be_focused()
  expect(inspector).not_to_be_visible();expect(panel.get_by_text('No matching results.',exact=True)).to_have_count(1)
  expect(panel.get_by_role('button',name='Clear filter')).to_be_visible();assert abs(dialog.bounding_box()['height']-stable_height)<=2,(stable_height,dialog.bounding_box())
  record('zero-results')
  page.screenshot(path=str(out/f'{design}-zero-results.png'))
  page.keyboard.press('Escape');expect(search).to_have_value('');expect(dialog).to_be_visible();expect(search).to_be_focused();expect(rows).to_have_count(10);expect(inspector).to_have_attribute('data-inspected-id','')
  row('track-7').click();expect(details).to_contain_text('QA track 0007.webm');expect(chips.get_by_role('button',name='WebM 360p',exact=True)).to_have_attribute('aria-pressed','true')
  assert state()['intent']==['track-2','track-7']
  assert page.evaluate("fixture.requests.at(-1).req.choices.map(c=>[c.id,c.formatId])")==[['track-2','mp4'],['track-7','webm']]
  record('restored-7-override')
  page.screenshot(path=str(out/f'{design}-restored7.png'))
 open_review();select_and_retry()
 if before:assert not page.evaluate('fixture.confirmed.length');return
 panel.get_by_role('button',name='Cancel',exact=True).click();expect(dialog).not_to_be_visible();assert not page.evaluate('fixture.confirmed.length');page.wait_for_function('()=>fixture.cancelled.length>0')
 open_review();select_and_retry();confirm.click();expect(panel.locator('#next-media-batch-receipts')).to_contain_text('QA track 0002.mp4');expect(panel.locator('#next-media-batch-receipts')).to_contain_text('QA track 0007.webm')
 assert page.evaluate("fixture.confirmed.length===1&&fixture.confirmed[0].choices.map(c=>[c.id,c.formatId]).join(';')==='track-2,mp4;track-7,webm'")
 (out/f'{design}-receipts.json').write_text(json.dumps({'scope':'controlled source renderer; no actual native downloads','records':records,'confirmations':page.evaluate('fixture.confirmed'),'retryIDs':page.evaluate('fixture.retryIDs')},indent=2))
 print('PASS',design,'stable inspect/selection/focus/retry/output IDs, cancel and confirm fixture')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--before',action='store_true');p.add_argument('--out',required=True,type=Path);args=p.parse_args();args.out.mkdir(parents=True,exist_ok=True)
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start()
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   for design in ('original','v2'):
    page=browser.new_page(viewport=dict(width=1440,height=900));run(page,f'http://127.0.0.1:{server.server_port}/',design,args.out,args.before);page.close()
   browser.close()
