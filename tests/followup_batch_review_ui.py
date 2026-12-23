"""Deterministic renderer exercise of the automatic review; not a provider test."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE,fill_value
from next_phase2_features_ui import PHASE2
BASE=Path(__file__).resolve().parents[1]
JS=r'''
(()=>{
fixture.mode='playlist';fixture.pending=null;fixture.intent=[];fixture.confirmed=[];fixture.forceUnavailable=false;fixture.delay=false;
const inputs=()=>fixture.mode==='playlist'?[2,7].map(i=>({id:'stable-'+i,position:i,url:'https://example.test/track/'+i,status:'ready',result:{title:'Track '+i,creator:'Licensed fixture',durationSeconds:120+i,formats:[{id:'video',label:'720p MP4',downloadable:true,mode:'video-audio',extension:'mp4'},{id:'audio',label:'Audio M4A',downloadable:true,mode:'audio-only',extension:'m4a'}]}})):[{id:'stable-1',position:1,url:'https://files.test/signed.zip?credential=secret',direct:true,status:'ready',result:{}},{id:'stable-2',position:2,url:'https://files.test/signed.zip?credential=othersecret',direct:true,status:'ready',result:{}}];
let token=0, items=[];fixture.reviewState='review';
Object.assign(go.main.App,{
 StartMixedMediaBatch:async()=>go.main.App.StartMediaBatch(),
 StartMediaBatch:async()=>{items=inputs();fixture.reviewState='review';token++;return snapshot()},
 MediaBatch:async()=>snapshot(),CancelMediaBatch:async()=>{fixture.reviewState='cancelled'},
 PreviewMediaBatchRequest:async(t,req)=>{fixture.intent.push(req);const plan='plan-'+fixture.intent.length;const rows=req.choices.map((c,i)=>({id:c.id,formatId:c.formatId||'video',sizeBytes:1024,eligible:!(fixture.forceUnavailable&&i===0),message:'Selected format not available',fileName:fixture.mode==='playlist'?(c.formatId==='audio'?'audio.m4a':'video.mp4'):(i?'signed (1).zip':'signed.zip'),planToken:plan}));if(fixture.delay)return new Promise(resolve=>fixture.pending=()=>resolve(rows));return rows},
 ConfirmMediaBatch:async(t,req)=>{fixture.confirmed.push(req);fixture.reviewState='submitted';for(const it of items)if(req.choices.some(c=>c.id===it.id)){it.status='accepted';it.jobId='job-'+it.id}throw Error('fixture lost acknowledgement')}
});
function snapshot(){return {token:'review-'+token,state:fixture.reviewState,collectionName:fixture.mode==='playlist'?'Authorized collection fixture':'',items:JSON.parse(JSON.stringify(items))}}
})();
'''
def run(page,url,design,out):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JS+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
 panel=page.locator('#next-media-batch');rows=panel.locator('.next-batch-row');confirm=panel.locator('.next-media-split>.next-primary')
 page.evaluate("window.openPastedDownloads(false)");assert page.evaluate("window.ywdMediaBatchOpen(['https://example.test/track/2','https://example.test/track/7'],'fixture',{focusedURL:'https://example.test/track/7'})")
 expect(rows).to_have_count(2);expect(confirm).to_be_enabled();assert page.evaluate("!fixture.intent.at(-1).preset.mode");assert rows.evaluate_all('(r)=>r.map(x=>x.dataset.entryId)')==['stable-2','stable-7']
 # Two-link import at compact size, both rows and action visible, no manual Preview.
 page.set_viewport_size({'width':800,'height':560});expect(rows).to_have_count(2)
 for row in rows.all():expect(row).to_be_in_viewport()
 expect(confirm).to_be_in_viewport();expect(panel.get_by_role('button',name='Edit output for 2 videos')).to_be_visible();assert not panel.get_by_role('button',name='Preview selected formats').count()
 page.screenshot(path=str(out/f'{design}-compact-review.png'))
 rows.nth(1).click();expect(panel.get_by_role('button',name='Audio M4A')).to_be_visible();panel.get_by_role('button',name='Audio M4A').click();
 if panel.get_by_role('button',name='Back to list').is_visible():panel.get_by_role('button',name='Back to list').click()
 expect(confirm).to_be_enabled();assert page.evaluate("fixture.intent.at(-1).choices.map(c=>[c.id,c.formatId]).join(';')==='stable-2,;stable-7,audio'")
 expect(rows.nth(1)).to_contain_text('audio.m4a');page.screenshot(path=str(out/f'{design}-compact-audio.png'))
 # At large dimensions one list + inspector; focus does not invalidate plan.
 page.set_viewport_size({'width':1440,'height':900});expect(confirm).to_be_enabled();count=page.evaluate('fixture.intent.length');rows.nth(0).click();page.wait_for_timeout(250);assert page.evaluate('fixture.intent.length')==count
 # Hold the changed plan until the test releases it: the old planned name and
 # old size must disappear immediately, with one disabled confirmation.
 page.evaluate('fixture.delay=true;fixture.pending=null');panel.get_by_role('textbox',name='Save to').fill('/new-folder');page.wait_for_function('()=>Boolean(fixture.pending)');expect(confirm).to_be_disabled();expect(rows.nth(0)).not_to_contain_text('video.mp4');expect(rows.nth(1)).not_to_contain_text('audio.m4a');expect(panel.locator('.next-batch-item-detail')).not_to_contain_text('Output:');expect(panel.locator('.next-batch-plan-status')).to_have_text('Checking selections…');page.evaluate('fixture.delay=false;fixture.pending()');expect(confirm).to_be_enabled();expect(rows.nth(1)).to_contain_text('audio.m4a')
 page.screenshot(path=str(out/f'{design}-wide-review.png'))
 # Exact explicit selection, no silent ready subset; force one plan ineligible.
 page.evaluate('fixture.forceUnavailable=true');rows.nth(0).get_by_role('checkbox').uncheck();rows.nth(0).get_by_role('checkbox').check();expect(panel.locator('.next-batch-issue').get_by_role('button',name='Exclude this item')).to_be_visible();expect(confirm).to_be_disabled();assert page.evaluate('fixture.confirmed.length')==0
 # Repair rather than exclude; then deliberate confirm resolves lost acknowledgment via receipt lookup.
 page.evaluate('fixture.forceUnavailable=false');rows.nth(0).get_by_role('checkbox').uncheck();rows.nth(0).get_by_role('checkbox').check();expect(confirm).to_be_enabled();confirm.evaluate('(e)=>{e.click();e.click()}');expect(panel.locator('#next-media-batch-receipts')).to_contain_text('Added');assert page.evaluate('fixture.confirmed.length')==1;assert page.evaluate("fixture.confirmed[0].choices.map(x=>x.id).join(',')==='stable-2,stable-7'&&fixture.confirmed[0].planToken.startsWith('plan-')")
 expect(panel.get_by_role('status')).to_contain_text('2 downloads accepted');page.locator('#next-mixed-back').click();expect(page.locator('#next-inline-mixed-region')).to_have_count(0)
 # Different URLs with same basename preserve identity and distinct preview filenames; no secret shown.
 page.evaluate("fixture.mode='mixed'");assert page.evaluate("window.ywdMixedBatchOpen(['https://files.test/signed.zip?credential=secret','https://files.test/signed.zip?credential=othersecret'])")
 expect(confirm).to_be_enabled();expect(rows.nth(1)).to_contain_text('signed (1).zip');assert 'credential=' not in panel.inner_text();page.screenshot(path=str(out/f'{design}-distinct-filenames.png'));page.locator('#next-mixed-back').click();assert page.evaluate('fixture.confirmed.length')==1
 print('PASS',design,'ordered item 2/7 audio intent, two visible rows, no manual Preview, revision/partial validation, exact receipt recovery, two distinct names and no secrets')
if __name__=='__main__':
 out=Path(os.environ.get('BATCH_EVIDENCE','/tmp/ywd-followup-batch'));out.mkdir(parents=True,exist_ok=True)
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start()
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   for design in ['original','v2']:
    page=browser.new_page(viewport={'width':1440,'height':900});run(page,f'http://127.0.0.1:{server.server_port}/',design,out);page.close()
   browser.close()
