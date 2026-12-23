"""Final P14 Smart Download sizing regression through the production renderer.

Fixture resolver and controlled artwork are not live-provider evidence.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
import os
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
from next_media_jobs_ui import JOBS
from p13_media_focus_ui import FIXTURE, WIKI
from p11_media_composition_ui import ART, COVER
from followup_single_media_ui import open_review

ROOT = Path(__file__).resolve().parents[1]
CREATOR = """
const baseP14Resolve=fixture.resolve;
fixture.resolve=(raw,token)=>{
 const reply=baseP14Resolve(raw,token);
 if(reply.result.source==='wikimedia'){
  reply.result.creator='Controlled creator';
  reply.result.album='Controlled collection';
 }
 return reply;
};
"""
def geometry(rail):
    return rail.evaluate("""e=>{
        const track=e.querySelector('.next-choice-options'),r=track.getBoundingClientRect();
        const buttons=[...track.querySelectorAll('button:not([hidden])')],s=getComputedStyle(track);
        return {rail:e.clientWidth,track:r.width,pages:Number(e.dataset.pageCount),
                buttons:buttons.map(b=>b.getBoundingClientRect().width),
                spare:r.width-buttons.reduce((a,b)=>a+b.getBoundingClientRect().width,0)
                      -(parseFloat(s.columnGap)||0)*Math.max(0,buttons.length-1)
                      -(parseFloat(s.paddingLeft)||0)-(parseFloat(s.paddingRight)||0)
                      -(parseFloat(s.borderLeftWidth)||0)-(parseFloat(s.borderRightWidth)||0),
                horizontalOverflow:track.scrollWidth-track.clientWidth};
    }""")
def run(page,origin,shell,shots):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+FIXTURE+CREATOR+
                         f"\nwindow.go.main.App.InterfaceDesign=async()=>'{shell}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
    page.goto(origin+'?existing')
    expect(page.locator('[data-id=older]')).to_be_visible()
    page.evaluate("([art,cover])=>{fixture.art=art;fixture.cover=cover}",[ART,COVER])
    receipts=[]
    for locale,theme,w,h in [('en','classic',1440,900),('en','light',1440,900),
                              ('fa','classic',800,560),('fa','light',800,560),
                              ('en','cinema',1010,660),('en','cute',1010,660),
                              ('en','matrix',1010,660),('en','black',1010,660)]:
        page.set_viewport_size(dict(width=w,height=h))
        page.evaluate("([l,t])=>{document.documentElement.dataset.theme=t;window.ywdSetLanguage(l)}",[locale,theme])
        open_review(page,WIKI)
        expect(page.locator('.next-thumbnail')).to_have_attribute('data-art-state','loaded')
        expect(page.locator('.p11-media-creator')).to_have_attribute('title','Controlled creator · Controlled collection')
        expect(page.locator('#next-media-format')).to_have_value('webm480')
        page.wait_for_function("""()=>[...document.querySelectorAll('#next-media-quality-choices,#next-media-container-choices')].every(e=>e.dataset.pageCount&&!e.classList.contains('next-choice-measuring'))""")
        quality=geometry(page.locator('#next-media-quality-choices'))
        containers=geometry(page.locator('#next-media-container-choices'))
        for rail in (quality,containers):
            assert rail['horizontalOverflow']<=2, (shell,locale,theme,w,h,rail)
            if rail['pages']==1:
                assert abs(rail['spare'])<=6,(shell,locale,theme,w,h,rail)
        assert quality['pages']==1 and quality['rail']-quality['track']>=40,quality
        poster=page.locator('.next-thumbnail').bounding_box()
        expected=(224 if shell=='v2' else 168) if w==1440 else 144
        assert abs(poster['width']-expected)<=2,(shell,locale,w,h,poster)
        expect(page.locator('#next-media-download')).to_be_in_viewport()
        if shots:page.screenshot(path=shots/f'p14-final-{shell}-{locale}-{theme}-{w}x{h}.png')
        page.locator('#next-media-container-choices [data-value$="publisher-original"]').click()
        expect(page.locator('#next-media-format')).to_have_value('original')
        expect(page.locator('#next-media-filename-preview')).to_have_text('Controlled.ogv')
        page.keyboard.press('Escape')
        expect(page.locator('#add-dialog')).not_to_be_visible()
        receipts.append(dict(shell=shell,locale=locale,theme=theme,viewport=[w,h],quality=quality,container=containers,poster=poster))
    print(json.dumps(receipts,ensure_ascii=False))
if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        origin=f'http://127.0.0.1:{server.server_port}/'
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            shots=Path(os.environ['P14_FINAL_MEDIA_SHOTS']) if 'P14_FINAL_MEDIA_SHOTS' in os.environ else None
            if shots:shots.mkdir(parents=True,exist_ok=True)
            for shell in ('original','v2'):
                page=browser.new_page(viewport=dict(width=1440,height=900));run(page,origin,shell,shots);page.close()
            browser.close()
