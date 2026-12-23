"""Focused P8 race/deferred-choice contract; renderer bridge fixtures, not live-source proof."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE,wait_js,fill_value,VIDEO
from next_phase2_features_ui import PHASE2
from next_media_jobs_ui import JOBS
from followup_single_media_ui import EXTRA,open_review
ROOT=Path(__file__).resolve().parents[1]
WIKI='https://commons.wikimedia.org/wiki/File:Fixture.ogv'
EXTRA_RACE=r'''
fixture.pendingDefault=null;fixture.deferDefault=true;
const baseList=go.main.App.ListMediaPresets;
go.main.App.ListMediaPresets=async()=>fixture.deferDefault?new Promise(resolve=>{fixture.pendingDefault=resolve}):baseList();
const basePreviewRace=go.main.App.PreviewMediaFilename;fixture.deferFilename=false;fixture.pendingNames=[];
go.main.App.PreviewMediaFilename=async(token,id,template)=>fixture.deferFilename?new Promise(resolve=>{fixture.pendingNames.push({id,resolve})}):basePreviewRace(token,id,template);
const wikiResolve=fixture.resolve;fixture.resolve=(raw,token)=>{
 const reply=wikiResolve(raw,token);if(raw.includes('commons.wikimedia.org')){reply.result.source='wikimedia';reply.result.kind='video';reply.result.formats.find(f=>f.id==='video1').canHold=true;}return reply;
};
const baseClassify=go.main.App.ClassifyLink;
go.main.App.ClassifyLink=async raw=>raw.includes('commons.wikimedia.org')?{kind:'video',source:'wikimedia',status:'partial-support'}:baseClassify(raw);
const baseClassifyLinks=go.main.App.ClassifyLinks;
go.main.App.ClassifyLinks=async raws=>Promise.all(raws.map(async raw=>raw.includes('commons.wikimedia.org')?{kind:'video',source:'wikimedia',status:'partial-support',url:raw}:(await baseClassifyLinks([raw]))[0]));
go.main.App.HoldResolvedMedia=async(...args)=>{fixture.calls.push(['held-media',...args]);return 'held-id'};
'''
def run(page,url,shell):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+EXTRA+EXTRA_RACE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{shell}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
    page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
    open_review(page,VIDEO);result=page.locator('#next-media-results');action=result.locator('#next-media-download');quality=result.locator('#next-media-quality-choices')
    expect(action).to_be_enabled();wait_js(page,"typeof fixture.pendingDefault==='function'")
    quality.locator('[aria-checked=true]').focus();page.keyboard.press('End')
    expect(result.locator('#next-media-format')).to_have_value('v4320');expect(result.locator('#next-media-filename-preview')).to_have_text('Fixture.webm')
    page.evaluate("""()=>{fixture.deferDefault=false;fixture.pendingDefault({defaultId:'late',presets:[{id:'late',name:'Older preset',mode:'audio-only',directory:'/old'}]})}""")
    page.wait_for_timeout(200)
    expect(result.locator('#next-media-format')).to_have_value('v4320');expect(result.locator('#next-media-folder')).to_have_value('/downloads')
    assert not page.evaluate("fixture.calls.some(c=>c[0]==='match-preset')")
    # A previous output's async preview must not enable the later choice or
    # overwrite its final name. Complete the newer promise first, then old.
    page.evaluate("fixture.deferFilename=true")
    quality.locator('[aria-checked=true]').focus();page.keyboard.press('ArrowLeft')
    expect(result.locator('#next-media-format')).to_have_value('v2160')
    expect(action).to_be_disabled();expect(result.locator('#next-media-filename-preview')).to_have_text('Checking filename…')
    page.keyboard.press('ArrowLeft');expect(result.locator('#next-media-format')).to_have_value('v1440')
    wait_js(page,"fixture.pendingNames.length>=2")
    expect(action).to_be_disabled()
    page.evaluate("fixture.pendingNames.at(-1).resolve('Current.webm')")
    expect(action).to_be_enabled();expect(result.locator('#next-media-filename-preview')).to_have_text('Current.webm')
    page.evaluate("fixture.pendingNames[0].resolve('Obsolete.mp4');fixture.deferFilename=false")
    page.wait_for_timeout(200)
    expect(result.locator('#next-media-filename-preview')).to_have_text('Current.webm')
    expect(result.locator('#next-media-format')).to_have_value('v1440')
    assert not page.evaluate("fixture.calls.some(c=>['start-processing','confirmed-phase2-media','held-media'].includes(c[0]))")
    # Later stays later when a format does not support safe deferred execution.
    page.locator('#next-inline-media-back').click();fill_value(page.locator('#add-url'),WIKI);page.locator('#paste-start').click()
    expect(result.locator('#next-media-download')).to_be_enabled()
    result.get_by_role('group',name='Download timing').count()
    result.locator('.next-media-timing summary').click()
    result.get_by_role('button',name='Add to list').click()
    expect(action).to_have_text('Add to list');expect(action).to_be_enabled()
    result.locator('#next-media-contents-choices').get_by_role('radio',name='Audio only').click()
    expect(action).to_have_text('Add to list');expect(action).to_be_disabled()
    expect(page.locator('#next-media-status')).to_contain_text('Choose Download now explicitly')
    result.locator('.next-media-timing summary').click();result.get_by_role('button',name='Download now',exact=True).click()
    expect(action).to_have_text('Download now');expect(action).to_be_enabled()
    expect(page.locator('#next-media-status')).not_to_contain_text('Choose Download now explicitly')
    result.get_by_role('button',name='Cancel',exact=True).click()
    assert not page.evaluate("fixture.calls.some(c=>['start-processing','confirmed-phase2-media','held-media'].includes(c[0]))")
    print('PASS',shell,'delayed preset cannot overwrite explicit choice; stale filename preview cannot commit/replace current choice; deferred intent never becomes immediate without explicit action')
if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            for shell in ('original','v2'):
                page=browser.new_page(viewport=dict(width=1010,height=660));run(page,url,shell);page.close()
            browser.close()
