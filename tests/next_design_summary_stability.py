"""Live activity header must never move virtual row anchors on transfer ticks."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
ROOT=Path(__file__).resolve().parents[1]
SEED='''
fixture.jobs=[...Array.from({length:55},(_,n)=>({id:'job-'+n,fileName:'Fixture '+n+'.bin',url:'https://fixture.example/'+n,status:'paused',total:8388608,downloaded:n===2?2097152:0,speed:0}))];
fixture.jobs[3].status='completed';fixture.jobs[3].downloaded=8388608;
window.go.main.App.InterfaceDesign=async()=>'v2';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{};
'''
# No string polling that requires unsafe-eval; wait for rendering by inspecting
# actual visible state and time-bounded screenshots via native test separately.
def geometry(page):
 return page.evaluate('''() => {
  const box=e=>{const r=e.getBoundingClientRect();return [r.top,r.bottom,r.height]};
  const r=document.querySelector('[data-id="job-2"]'), hero=document.querySelector('.v2-transfer-hero');
  return {hero:box(hero), toolbar:box(document.querySelector('#downloads-screen .action-strip')),list:box(document.querySelector('#download-list')),
   row:box(r),scroll:document.querySelector('#download-list').scrollTop,overflow:document.documentElement.scrollWidth>innerWidth+1,
   figures:box(hero.querySelector('.v2-transfer-figures')),heading:box(hero.querySelector('.v2-progress-heading')),graph:box(hero.querySelector('.v2-hero-chart')),
   cols:getComputedStyle(hero).gridTemplateColumns,children:[...hero.children].map(c=>[c.className,c.getBoundingClientRect().width,c.getBoundingClientRect().height,getComputedStyle(c).display])};
 }''')
def same(before,current,message):
  assert all(abs(a-b)<=.5 for key in ('hero','toolbar','list','row') for a,b in zip(before[key],current[key])),(message,before,current)
  assert current['scroll']==before['scroll'] and not current['overflow'],(message,before,current)

with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1280,'height':980},reduced_motion='reduce')
        page.add_init_script(BRIDGE+SEED);page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
        expect(page.locator('[data-id="job-2"]')).to_be_visible();page.locator('[data-id="job-2"] input.row-select').check()
        for theme in ('classic','cinema','light','cute','matrix','black'):
            page.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
            for lang in ('en','fa','ar','de'):
                page.evaluate('(lang)=>window.ywdSetLanguage(lang)',lang)
                for w,h in ((800,560),(1024,690),(1280,720),(1280,980),(1440,900),(1920,1080)):
                    page.set_viewport_size({'width':w,'height':h})
                    # Wait for the settled application after resizing, not a transfer.
                    page.evaluate("document.querySelector('#download-list').scrollTop=58")
                    page.wait_for_timeout(40)
                    before=geometry(page)
                    context=(theme,lang,w,h)
                    page.evaluate("Object.assign(fixture.jobs[1],{status:'downloading',downloaded:2097152,total:8388608,speed:1024});fixture.emit()")
                    same(before,geometry(page),(context,'active'))
                    page.evaluate("Object.assign(fixture.jobs[1],{speed:0,downloaded:3145728});fixture.emit()")
                    same(before,geometry(page),(context,'active stall'))
                    page.evaluate("Object.assign(fixture.jobs[1],{status:'paused',speed:0});fixture.emit()")
                    same(before,geometry(page),(context,'paused'))
                    page.evaluate("Object.assign(fixture.jobs[1],{status:'downloading',total:null,speed:12000});fixture.emit()")
                    same(before,geometry(page),(context,'unknown-size'))
                    page.evaluate("Object.assign(fixture.jobs[1],{status:'completed',total:8388608,downloaded:8388608,speed:0});fixture.emit()")
                    same(before,geometry(page),(context,'completed'))
                    page.evaluate("Object.assign(fixture.jobs[1],{status:'paused',downloaded:0,speed:0});fixture.emit()")
        # True second sample after real production chart cadence.
        page.evaluate("document.documentElement.dataset.theme='classic';window.ywdSetLanguage('en');fixture.jobs[1].status='paused';fixture.emit()")
        page.set_viewport_size({'width':1280,'height':980});page.wait_for_timeout(40);before=geometry(page)
        page.evaluate("Object.assign(fixture.jobs[1],{status:'downloading',downloaded:1000,speed:2000});fixture.emit()")
        page.wait_for_timeout(1050)
        page.evaluate("Object.assign(fixture.jobs[1],{downloaded:3200,speed:4000});fixture.emit()")
        expect(page.locator('.v2-hero-chart svg:not([hidden])')).to_be_visible();same(before,geometry(page),'two samples with visible scale')
        browser.close()
    print('PASS: 144 theme/language/viewport cases, five state transitions each, and measured graph/scale; row/toolbar/list anchor stable.')
