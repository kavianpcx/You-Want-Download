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
 {id:'owned-source',fileName:'source.mp4',url:'https://files.example/source.mp4',status:'downloading',downloaded:100,total:200,publicMedia:true,mediaIdentity:'matching-source'},
 {id:'orphan-source',fileName:'orphan.mp4',url:'https://files.example/orphan.mp4',status:'completed',downloaded:100,total:100,publicMedia:true,mediaIdentity:'orphan'},
 {id:'wrong-source',fileName:'wrong.mp4',url:'https://files.example/wrong.mp4',status:'completed',downloaded:100,total:100,publicMedia:true,mediaIdentity:'wrong-identity'}
);
fixture.mediaJobs=[{id:'durable-parent',title:'Authorized processed media',state:'downloading',downloadedBytes:100,totalBytes:200,canCancel:true,destination:'/safe/result.flac',
 children:[{id:'owned-source',identity:'matching-source',state:'downloading'}, {id:'wrong-source',identity:'not-matching',state:'completed'}]}];
Object.assign(go.main.App,{
 CancelMediaJob:async id=>{fixture.calls.push(['cancel-media-parent',id]);fixture.mediaJobs[0]={...fixture.mediaJobs[0],state:'cancelled',canCancel:false,canRetry:true}},
 RetryMediaJob:async id=>{fixture.calls.push(['retry-media-parent',id]);fixture.mediaJobs[0]={...fixture.mediaJobs[0],state:'waiting',canCancel:true,canRetry:false}},
});
'''
def run(p,url,design):
 p.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+PARENTS+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};")
 p.on('pageerror',lambda e: print('PAGE ERROR',e,flush=True))
 p.goto(url+'?existing')
 expect(p.locator('[data-id=older]')).to_be_visible()
 section=p.locator('#next-media-parent-history');expect(section).to_be_visible()
 expect(section).to_contain_text('Authorized processed media')
 expect(section).to_contain_text('1 media output · 1 verified source transfer')
 if design=='v2':expect(p.locator('.v2-download-summary')).to_contain_text(' · 1 media output')
 expect(p.locator('[data-id=owned-source]')).to_have_count(0)
 expect(p.locator('[data-id=orphan-source]')).to_be_visible()
 expect(p.locator('[data-id=wrong-source]')).to_be_visible()
 section.get_by_role('button',name='Show source transfers').click()
 expect(p.locator('[data-id=owned-source]')).to_be_visible()
 select=p.get_by_role('checkbox',name='Select source.mp4',exact=True);select.scroll_into_view_if_needed();expect(select).to_be_in_viewport()
 section.get_by_role('button',name='Hide source transfers').click()
 expect(p.locator('[data-id=owned-source]')).to_have_count(0)
 section.get_by_role('button',name='Cancel job').click()
 expect(section).to_contain_text('Cancelled')
 section.get_by_role('button',name='Retry job').click()
 expect(section).to_contain_text('Waiting')
 assert p.evaluate("fixture.calls.some(c=>c[0]==='cancel-media-parent'&&c[1]==='durable-parent') && fixture.calls.some(c=>c[0]==='retry-media-parent'&&c[1]==='durable-parent')")
 # A filtered result restores raw source records; cannot silently hide them.
 p.locator('[data-view=downloading]').first.click()
 expect(section).not_to_be_visible()
 expect(p.locator('[data-id=owned-source]')).to_be_visible()
 p.locator('[data-view=all]').first.click()
 expect(section).to_be_visible()
 expect(p.locator('[data-id=owned-source]')).to_have_count(0)
 # The sibling section does not pretend to be an engine row.
 assert p.locator('[data-id=durable-parent]').count()==0
 print('PASS',design,'parent rendering, validated source visibility, disclosure, parent-only cancel/retry')
if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   try:
    for design in ['original','v2']:
     p=browser.new_page(viewport={'width':1024,'height':690});run(p,url,design);p.close()
   finally:browser.close()
