"""Renderer bridge fixture for real media-job UI control/state semantics, not media integrity proof."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE,fill_value,wait_js,VIDEO
from next_phase2_features_ui import PHASE2
BASE=Path(__file__).resolve().parents[1]
JOBS=r'''
fixture.mediaJobs=[];
Object.assign(go.main.App,{
 MediaProcessingTools:async()=>[{kind:'ffmpeg',version:'7.1.6'},{kind:'ffprobe',version:'7.1.6'}],
 ChooseMediaProcessingTool:async kind=>{fixture.calls.push(['choose-media-tool',kind]);return '/trusted/'+kind},
 MediaProcessingChoices:async(token,id)=>id==='video1'?[{mode:'audio-only',outputFormat:'mp3',description:'MP3 audio'},{mode:'video-only',outputFormat:'mp4',description:'MP4 video only'}]:[],
 PreviewMediaProcessingFilename:async(token,req)=>'Fixture.'+req.outputFormat,
 StartMediaProcessing:async(token,req)=>{fixture.calls.push(['start-processing',token,req]);const job={id:'job1',title:'Fixture movie',state:'waiting',totalBytes:2048,downloadedBytes:0,canCancel:true,destination:'/safe/Fixture.'+req.outputFormat};fixture.mediaJobs=[job];return job},
 ListMediaJobs:async()=>fixture.mediaJobs,
 CancelMediaJob:async id=>{fixture.calls.push(['cancel-media-job',id]);fixture.mediaJobs[0]={...fixture.mediaJobs[0],state:'cancelled',canCancel:false,canRetry:true}},
 RetryMediaJob:async id=>{fixture.calls.push(['retry-media-job',id]);fixture.mediaJobs[0]={...fixture.mediaJobs[0],state:'waiting',canCancel:true,canRetry:false}},
 OpenMediaJobOutput:async id=>fixture.calls.push(['open-media-output',id])
});
'''
def run(page,url,design):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};")
 page.on('pageerror',lambda e: print('PAGE ERROR:',e,flush=True));page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
 page.locator('[data-view=settings]').click();page.locator('[data-settings-tab=downloads]').click()
 tools=page.locator('#next-media-processing-tools');tools.locator('summary').click();expect(tools).to_contain_text('ffmpeg 7.1.6');expect(tools).to_contain_text('ffprobe 7.1.6');tools.get_by_role('button',name='Choose ffprobe').click();wait_js(page,"fixture.calls.some(c=>c[0]==='choose-media-tool'&&c[1]==='ffprobe')")
 page.locator('[data-view=all]').first.click();page.locator('#new-download').click();fill_value(page.locator('#add-url'),VIDEO)
 # Explicit user review invokes the same route as the Add URL form.
 page.evaluate("(url)=>window.ywdNextInspectAdd(url,()=>true)",VIDEO)
 direct=page.locator('#next-media-download');expect(direct).to_be_visible();assert page.evaluate("!fixture.calls.some(c=>c[0]==='start-processing')")
 contents=page.locator('#next-media-contents-choices');contents.get_by_role('radio',name='Video only').click()
 expect(page.locator('#next-media-filename-preview')).to_have_text('Fixture.mp4')
 contents.get_by_role('radio',name='Video + Audio').click();expect(page.locator('#next-media-format')).to_have_value('video1')
 contents.get_by_role('radio',name='Audio only').click();quality=page.locator('#next-media-quality-choices');quality.get_by_role('radio',name='Source quality').click()
 expect(page.locator('#next-media-filename-preview')).to_have_text('Fixture.mp3');expect(page.locator('#next-media-size')).to_contain_text('Converts to MP3');assert page.locator('#next-media-results button.next-primary:visible').count()==1
 direct.click()
 wait_js(page,"fixture.calls.filter(c=>c[0]==='start-processing').length===1 && fixture.calls.find(c=>c[0]==='start-processing')[2].outputFormat==='mp3'")
 jobs=page.locator('[data-id="media-output:job1"]');expect(jobs).to_contain_text('Waiting')
 cancel=jobs.get_by_role('button',name='Cancel job Fixture.mp3');cancel.focus()
 page.evaluate("window.originalMediaJobCard=document.querySelector('[data-id=\"media-output:job1\"]');window.originalCancel=document.activeElement;fixture.mediaJobs[0].downloadedBytes=512")
 expect(jobs).to_contain_text('512 B')
 assert page.evaluate("originalMediaJobCard===document.querySelector('[data-id=\"media-output:job1\"]') && originalCancel===document.activeElement")
 page.evaluate("fixture.mediaJobs[0]={...fixture.mediaJobs[0],state:'processing',progress:{state:'converting'},downloadedBytes:2048}");expect(jobs).to_contain_text('Converting');assert jobs.get_by_role('button',name='Open output Fixture.mp3').count()==0
 page.evaluate("()=>{window.realCancelMediaJob=go.main.App.CancelMediaJob;go.main.App.CancelMediaJob=id=>new Promise(resolve=>{window.finishCancel=()=>resolve(realCancelMediaJob(id))})}")
 cancel=jobs.get_by_role('button',name='Cancel job Fixture.mp3');cancel.focus()
 page.evaluate("document.activeElement.click(); document.activeElement.click()")
 expect(cancel).to_have_attribute('aria-disabled','true');page.evaluate("finishCancel()");expect(jobs).to_contain_text('Cancelled');assert page.evaluate("fixture.calls.filter(c=>c[0]==='cancel-media-job').length===1")
 jobs.get_by_role('button',name='Continue processing Fixture.mp3').click();expect(jobs).to_contain_text('Waiting')
 page.evaluate("fixture.mediaJobs[0]={...fixture.mediaJobs[0],state:'completed',canCancel:false}");expect(jobs).to_contain_text('Output verification unavailable');assert jobs.get_by_role('button',name='Open output Fixture.mp3').count()==0
 page.evaluate("fixture.mediaJobs[0].receipt={sizeBytes:1974,sha256:'f'.repeat(64)}");page.locator('[data-view=completed]').first.click();expect(jobs).to_contain_text('Completed');jobs.get_by_role('button',name='Open output Fixture.mp3').click();wait_js(page,"fixture.calls.some(c=>c[0]==='open-media-output'&&c[1]==='job1')")
 print('PASS',design,'actual media processing control/state fixture; real processing backend proven separately')
if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   try:
    for design in ['original','v2']:
     p=browser.new_page(viewport={'width':1024,'height':690});run(p,url,design);p.close()
   finally:browser.close()
