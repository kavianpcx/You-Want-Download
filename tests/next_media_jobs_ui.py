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
 page.on('pageerror',lambda e: print('PAGE ERROR:',e,flush=True));page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible();page.locator('[data-view=media]').click()
 jobs=page.locator('#next-media-jobs-list');expect(jobs).to_contain_text('No media processing jobs.');tools=page.locator('#next-media-processing-tools');tools.locator('summary').click();expect(tools).to_contain_text('ffmpeg 7.1.6');expect(tools).to_contain_text('ffprobe 7.1.6');tools.get_by_role('button',name='Choose ffprobe').click();wait_js(page,"fixture.calls.some(c=>c[0]==='choose-media-tool'&&c[1]==='ffprobe')");tools.locator('summary').click()
 fill_value(page.locator('#next-media-url'),VIDEO);page.locator('#next-media-analyze').click();box=page.locator('#next-media-process-options');expect(box).to_be_visible()
 direct=page.locator('#next-media-download');expect(direct).to_be_visible();assert page.evaluate("!fixture.calls.some(c=>c[0]==='start-processing')")
 box.get_by_role('checkbox',name='Process downloaded media').check();expect(direct).not_to_be_visible();selector=page.locator('#next-media-process-choice');expect(selector.locator('option')).to_have_count(2);assert selector.locator('option').all_text_contents()==['MP3 · MP3 audio','MP4 · MP4 video only'],selector.locator('option').all_text_contents()
 selector.select_option('1');expect(box).to_contain_text('Fixture.mp4');assert page.evaluate("!fixture.calls.some(c=>c[0]==='start-processing')")
 box.get_by_role('checkbox',name='Process downloaded media').uncheck();expect(direct).to_be_visible();assert page.evaluate("!fixture.calls.some(c=>c[0]==='confirmed-phase2-media')")
 page.locator('#next-media-mode').select_option('audio-only');expect(box).to_have_count(0);expect(direct).to_be_visible()
 page.locator('#next-media-mode').select_option('video-audio');expect(box).to_be_visible();box.get_by_role('checkbox',name='Process downloaded media').check();page.locator('#next-media-process-choice').select_option('0');expect(box).to_contain_text('Fixture.mp3');box.get_by_role('button',name='Download and process').click()
 wait_js(page,"fixture.calls.filter(c=>c[0]==='start-processing').length===1 && fixture.calls.find(c=>c[0]==='start-processing')[2].outputFormat==='mp3'")
 expect(jobs).to_contain_text('Waiting');assert jobs.get_by_role('button',name='Open output').count()==0
 # An active transfer refresh must not replace its card or take keyboard focus.
 cancel=jobs.get_by_role('button',name='Cancel job');cancel.focus()
 page.evaluate("window.originalMediaJobCard=document.querySelector('[data-media-job-id=job1]');window.originalCancel=document.activeElement;fixture.mediaJobs[0].downloadedBytes=512")
 expect(jobs).to_contain_text('512 B')
 assert page.evaluate("originalMediaJobCard===document.querySelector('[data-media-job-id=job1]') && originalCancel===document.activeElement")
 # Set a language, verify the state is translated instead of the raw enum, then restore.
 page.evaluate("window.ywdSetLanguage('fa')")
 expect(jobs.locator('.next-job-state')).to_have_text('در انتظار')
 page.evaluate("window.ywdSetLanguage('zh-Hans')")
 expect(jobs.locator('.next-job-state')).to_have_text('等待中')
 page.evaluate("window.ywdSetLanguage('en')")
 expect(jobs.locator('.next-job-state')).to_have_text('Waiting')

 page.evaluate("fixture.mediaJobs[0]={...fixture.mediaJobs[0],state:'processing',progress:{message:'Converting actual input samples'},downloadedBytes:2048}");expect(jobs).to_contain_text('Processing');expect(jobs).to_contain_text('Converting actual input samples');expect(jobs.get_by_role('button',name='Open output')).to_have_count(0);expect(jobs).not_to_contain_text('Processed output checked',use_inner_text=True)
 page.evaluate("()=>{window.realCancelMediaJob=go.main.App.CancelMediaJob;go.main.App.CancelMediaJob=id=>new Promise(resolve=>{window.finishCancel=()=>resolve(realCancelMediaJob(id))})}")
 cancel=jobs.get_by_role('button',name='Cancel job');cancel.focus()
 page.evaluate("originalCancel.click();originalCancel.click();originalCancel.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}))")
 expect(cancel).to_have_attribute('aria-disabled','true');assert page.evaluate("document.activeElement===originalCancel")
 page.evaluate("finishCancel()");expect(jobs).to_contain_text('Cancelled');assert page.evaluate("fixture.calls.filter(c=>c[0]==='cancel-media-job').length===1")
 expect(jobs.get_by_role('button',name='Retry job')).to_be_focused()
 jobs.get_by_role('button',name='Retry job').click();expect(jobs).to_contain_text('Waiting');wait_js(page,"fixture.calls.some(c=>c[0]==='retry-media-job'&&c[1]==='job1')")
 # A state marked completed without a receipt must not offer output access.
 page.evaluate("fixture.mediaJobs[0]={...fixture.mediaJobs[0],state:'completed',canCancel:false}");expect(jobs).to_contain_text('Output verification unavailable');expect(jobs.get_by_role('button',name='Open output')).to_have_count(0)
 page.evaluate("fixture.mediaJobs[0].receipt={sizeBytes:1974,sha256:'f'.repeat(64)}");page.locator('#next-media-jobs .next-media-diagnostics').last.locator('summary').click();page.get_by_role('button',name='Refresh jobs').click();expect(jobs).to_contain_text('Processed output checked');jobs.get_by_role('button',name='Open output').click();wait_js(page,"fixture.calls.some(c=>c[0]==='open-media-output'&&c[1]==='job1')")
 # Hold an asynchronous refresh, leave Media, and resolve the stale
 # snapshot. It must not repaint the hidden workspace or overwrite history.
 page.evaluate("()=>{window.savedListMediaJobs=go.main.App.ListMediaJobs;go.main.App.ListMediaJobs=()=>new Promise(resolve=>{window.finishOldJobs=()=>resolve([{id:'stale',title:'Late response',state:'failed'}])})}")
 page.get_by_role('button',name='Refresh jobs').click();wait_js(page,"typeof finishOldJobs==='function'")
 page.locator('[data-view=all]').first.click();page.evaluate("()=>{finishOldJobs();go.main.App.ListMediaJobs=savedListMediaJobs}")
 page.wait_for_timeout(200)
 assert page.locator('[data-media-job-id=stale]').count()==0
 page.locator('[data-view=media]').click();expect(jobs).to_contain_text('Completed')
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
