"""Packaged renderer bridge fixture: durable processing parent vs raw source visibility."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
from next_media_jobs_ui import JOBS
BASE=Path(__file__).resolve().parents[1]
PARENTS=r'''
fixture.jobs.push(
 {id:'second-owned-source',fileName:'second-video.mp4',url:'https://files.example/other.mp4',status:'completed',downloaded:100,total:100,publicMedia:true,mediaIdentity:'second-source'},
 {id:'owned-source',fileName:'source.mp4',url:'https://files.example/source.mp4',status:'downloading',downloaded:100,total:200,publicMedia:true,mediaIdentity:'matching-source'},
 {id:'orphan-source',fileName:'orphan.mp4',url:'https://files.example/orphan.mp4',status:'completed',downloaded:100,total:100,publicMedia:true,mediaIdentity:'orphan'},
 {id:'wrong-source',fileName:'wrong.mp4',url:'https://files.example/wrong.mp4',status:'completed',downloaded:100,total:100,publicMedia:true,mediaIdentity:'wrong-identity'}
);
fixture.mediaJobs=[{id:'durable-parent',title:'Authorized processed media',state:'downloading',downloadedBytes:100,totalBytes:200,canCancel:true,destination:'/safe/result.flac',
 children:[{id:'owned-source',identity:'matching-source',state:'downloading'}, {id:'wrong-source',identity:'not-matching',state:'completed'}]},
 {id:'second-parent',title:'Second processed media',state:'completed',receipt:{sizeBytes:123},destination:'/safe/second.mp4',children:[{id:'second-owned-source',identity:'second-source',state:'completed'}]}];
// Raw source child was intentionally placed in explicit collections and
// matches the smart filter. Unvalidated/orphan source items remain ordinary.
fixture.collections.push({id:'manual-media',name:'Manual media records',kind:'manual',jobIds:['owned-source','orphan-source','wrong-source']},{id:'smart-media',name:'Smart video records',kind:'smart',rule:{fileTypes:['video']},jobIds:[]});
Object.assign(go.main.App,{
 ListCollections:async()=>JSON.parse(JSON.stringify(fixture.collections)),
 ListVirtualCollections:async()=>[{id:'virtual-media',name:'Virtual media records',kind:'virtual',jobIds:['owned-source','orphan-source','wrong-source']}],
 ListDownloadTags:async()=>[{name:'Tagged media records',jobIds:['owned-source','orphan-source','wrong-source']},...(fixture.outputTags||[])],
 SetDownloadTags:async(ids,tags,include)=>{fixture.calls.push(['media-tags',ids,tags,include]);fixture.outputTags=tags.map(name=>({name,jobIds:ids}))},
 ListDownloadCategories:async()=>[{name:'Categorized media records',jobIds:['owned-source','orphan-source','wrong-source']},...(fixture.outputCategories||[])],
 SetDownloadCategory:async(ids,name)=>{fixture.calls.push(['media-category',ids,name]);fixture.outputCategories=name?[{name,jobIds:ids}]:[]},
 CancelMediaJob:async id=>{fixture.calls.push(['cancel-media-parent',id]);fixture.mediaJobs[0]={...fixture.mediaJobs[0],state:'cancelled',canCancel:false,canRetry:true}},
 RetryMediaJob:async id=>{fixture.calls.push(['retry-media-parent',id]);fixture.mediaJobs[0]={...fixture.mediaJobs[0],state:'waiting',canCancel:true,canRetry:false}},
});
'''
def run(p,url,design):
 p.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+PARENTS+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};")
 p.on('pageerror',lambda e: print('PAGE ERROR',e,flush=True))
 p.goto(url+'?existing')
 expect(p.locator('[data-id=older]')).to_be_visible()
 parent=p.locator('[data-id="media-output:durable-parent"]')
 expect(parent).to_be_visible()
 expect(parent).to_contain_text('result.flac')
 expect(p.locator('#next-media-parent-history')).to_have_count(0)
 expect(p.locator('[data-view=media]')).to_have_count(0)
 expect(p.locator('#cnt-all')).to_have_text('7')
 expect(p.locator('#cnt-downloading')).to_have_text('2')
 expect(p.locator('[data-id=owned-source]')).to_have_count(0)
 expect(p.locator('[data-id=orphan-source]')).to_be_visible()
 expect(p.locator('[data-id=wrong-source]')).to_be_visible()
 parent.get_by_role('button',name='More actions for result.flac').click()
 d=p.locator('.media-output-detail');expect(d).to_be_visible()
 d.get_by_text('Source transfers',exact=True).click()
 expect(d.locator('details').filter(has=p.get_by_text('Source transfers',exact=True)).locator('p')).to_be_visible()
 expect(d.locator('details').filter(has=p.get_by_text('Source transfers',exact=True)).locator('p')).to_contain_text('source.mp4')
 assert d.evaluate("e=>{const c=getComputedStyle(e).backgroundColor;return /^rgb\\(/.test(c)||/^rgba\\([^,]+,[^,]+,[^,]+, 1\\)$/.test(c)}"), 'Logical output dialog must have an opaque themed surface'
 assert p.get_by_role('checkbox',name='Select source.mp4',exact=True).count()==0
 d.get_by_role('button',name='Close',exact=True).click()
 # Opening a different media parent's inspector must never inherit an open
 # disclosure from the preceding job. Check actual visibility, not hidden DOM.

 second=p.locator('[data-id="media-output:second-parent"]');expect(second).to_be_visible()
 expect(p.locator('[data-id=second-owned-source]')).to_have_count(0)
 second.get_by_role('button',name='More actions for second.mp4').click()
 expect(d.locator('details').filter(has=p.get_by_text('Source transfers',exact=True))).not_to_have_attribute('open','')
 expect(d.get_by_text('second-video.mp4',exact=False)).not_to_be_visible()
 d.get_by_text('Source transfers',exact=True).click()
 expect(d.get_by_text('second-video.mp4',exact=False)).to_be_visible()
 expect(d.get_by_text('source.mp4',exact=False)).to_have_count(0)
 if os.environ.get('YWD_MEDIA_DISCLOSURE_EVIDENCE'):
  p.screenshot(path=str(Path(os.environ['YWD_MEDIA_DISCLOSURE_EVIDENCE'])/(design+'-second-parent.png')),animations='disabled')
 d.get_by_role('button',name='Close',exact=True).click()
 second.get_by_role('button',name='More actions for second.mp4').click()
 expect(d.get_by_text('second-video.mp4',exact=False)).not_to_be_visible()
 d.get_by_role('button',name='Close',exact=True).click()

 parent.get_by_role('button',name='Cancel job result.flac').click()
 expect(parent).to_contain_text('Cancelled')
 expect(p.locator('#cnt-error')).to_have_text('1')
 p.locator('[data-view=error]').first.click();expect(parent).to_have_count(0)
 p.locator('[data-view=all]').first.click();expect(parent).to_contain_text('Cancelled')
 parent.get_by_role('button',name='Continue processing result.flac').click()
 expect(parent).to_contain_text('Waiting')
 assert p.evaluate("fixture.calls.some(c=>c[0]==='cancel-media-parent'&&c[1]==='durable-parent') && fixture.calls.some(c=>c[0]==='retry-media-parent'&&c[1]==='durable-parent')")
 p.locator('[data-view=queued]').first.click();expect(parent).to_be_visible()
 p.locator('[data-view=completed]').first.click();expect(parent).to_have_count(0)
 p.evaluate("fixture.mediaJobs[0]={...fixture.mediaJobs[0],state:'completed',receipt:{sizeBytes:1974},canCancel:false,canRetry:false}")
 p.locator('[data-view=all]').first.click();expect(parent).to_contain_text('Completed')
 expect(p.locator('#cnt-completed')).to_have_text('5')
 p.locator('[data-view=completed]').first.click();expect(parent).to_be_visible()
 p.locator('[data-view=all]').first.click()
 assert p.locator('[data-id=owned-source]').count()==0
 p.locator('[data-view=paused]').first.click();expect(parent).to_have_count(0)
 p.locator('[data-view=all]').first.click();expect(parent).to_be_visible()
 # Metadata controls are deliberately separate from transfer/destructive APIs.
 parent.get_by_role('button',name='More actions for result.flac').click()
 d.get_by_text('Organize download',exact=True).click()
 d.get_by_role('button',name='Add to collection…').click()
 decision=p.get_by_role('dialog').filter(has_text='Add to collection')
 expect(decision).to_be_visible()
 decision.locator('select').select_option('manual-media')
 decision.get_by_role('button',name='Add to collection',exact=True).click()
 expect(decision).to_have_count(0)
 p.locator('[data-view=collections]').click()
 card=p.locator('.next-collection-card').filter(has_text='Manual media records')
 expect(card).to_contain_text('3 files')
 card.get_by_role('button',name='View downloads: Manual media records').click()
 expect(parent).to_be_visible();expect(p.locator('[data-id=owned-source]')).to_have_count(0)
 parent.get_by_role('button',name='More actions for result.flac').click();d.get_by_text('Organize download',exact=True).click()
 d.get_by_role('button',name='Remove from collection',exact=True).click()
 expect(parent).to_have_count(0)
 p.get_by_role('button',name='Show all downloads').click();expect(parent).to_be_visible()
 parent.get_by_role('button',name='More actions for result.flac').click();d.get_by_text('Organize download',exact=True).click()
 d.get_by_role('button',name='Add tags…').click()
 p.get_by_role('textbox',name='Tags (comma separated)').fill('Audio output')
 p.get_by_role('button',name='Add tags',exact=True).click()
 parent.get_by_role('button',name='More actions for result.flac').click();d.get_by_text('Organize download',exact=True).click()
 d.get_by_role('button',name='Set category…').click()
 p.get_by_role('textbox',name='Category (empty clears it)').fill('Processed outputs')
 p.get_by_role('button',name='Save category',exact=True).click()
 p.locator('[data-view=collections]').click()
 for title in ['Audio output','Processed outputs']:
  c=p.locator('.next-collection-card').filter(has_text=title);expect(c).to_contain_text('1 file')
  c.get_by_role('button',name='View downloads: '+title).click();expect(parent).to_be_visible();expect(p.locator('[data-id=owned-source]')).to_have_count(0)
  p.get_by_role('button',name='Show all downloads').click();p.locator('[data-view=collections]').click()
 assert p.evaluate("fixture.calls.filter(c=>c[0]==='collection-items')")==[['collection-items','manual-media',['media-output:durable-parent'],True],['collection-items','manual-media',['media-output:durable-parent'],False]]
 assert p.evaluate("fixture.calls.filter(c=>c[0]==='media-tags')")==[['media-tags',['media-output:durable-parent'],['Audio output'],True]]
 assert p.evaluate("fixture.calls.filter(c=>c[0]==='media-category')")==[['media-category',['media-output:durable-parent'],'Processed outputs']]
 assert not p.evaluate("fixture.calls.some(c=>['remove','delete-collection'].includes(c[0]))")
 print('PASS',design,'parent rendering, validated source visibility, disclosure, parent-only cancel/retry, exact virtual membership/tag/category')
if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   try:
    for design in ['original','v2']:
     p=browser.new_page(viewport={'width':1024,'height':690});run(p,url,design);p.close()
   finally:browser.close()
