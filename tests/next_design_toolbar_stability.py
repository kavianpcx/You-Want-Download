"""Selection toolbar must not move existing rows when selected jobs change status.
Wider label metrics and classic scrollbars also exercise compact wrapping.
Renderer fixture only; genuine native Windows test remains independent.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
ROOT=Path(__file__).resolve().parents[1]
SEED='''fixture.jobs=[...Array.from({length:55},(_,n)=>({id:'job-'+n,fileName:'Fixture '+n+'.bin',url:'https://fixture.example/'+n,status:'paused',total:8388608,downloaded:n===2?2097152:0,speed:0}))];window.go.main.App.InterfaceDesign=async()=>'v2';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{};'''

def geometry(page):
 return page.evaluate('''() => {
  const box=e=>{const r=e.getBoundingClientRect();return [r.top,r.bottom,r.height]};
  const toolbar=document.querySelector('#downloads-screen .action-strip'),context=toolbar.querySelector('.v2-contextual-list-actions'),list=document.querySelector('#download-list');
  const t=toolbar.getBoundingClientRect();const controls=[...toolbar.querySelectorAll('button:not([disabled]),input,.searchbox')].filter(e=>e.getBoundingClientRect().width>0&&e.getBoundingClientRect().height>0);
  return {toolbar:box(toolbar),context:box(context),list:box(list),row:box(document.querySelector('[data-id="job-2"]')),scroll:list.scrollTop,
  offscreen:controls.filter(e=>{const r=e.getBoundingClientRect();return r.left<t.left-1||r.right>t.right+1||r.top<t.top-1||r.bottom>t.bottom+1}).map(e=>[e.id,e.className]),
  widths:[...toolbar.children].map(c=>[c.className,c.getBoundingClientRect().width,c.getBoundingClientRect().height])};
 }''')
def same(before,current,message):
 assert all(abs(a-b)<=.5 for key in ('toolbar','list','row') for a,b in zip(before[key],current[key])),(message,before,current)
 assert current['scroll']==before['scroll'] and not current['offscreen'],(message,before,current)

with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox','--disable-features=OverlayScrollbar'])
  page=browser.new_page(bypass_csp=True,viewport={'width':800,'height':560},reduced_motion='reduce');page.add_init_script(BRIDGE+SEED);page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
  expect(page.locator('[data-id="job-2"]')).to_be_visible()
  # The real native progress acceptance checks a selection while scrolled at
  # 1280×980 before resuming the separate active item. Do not trade that
  # invariant for the compact conditional second row.
  page.set_viewport_size({'width':1280,'height':980});page.wait_for_timeout(100)
  page.evaluate("document.querySelector('#download-list').scrollTop=58");page.wait_for_timeout(100)
  anchored=geometry(page);page.locator('[data-id="job-2"] input.row-select').check();same(anchored,geometry(page),'1280×980 selection while scrolled')
  page.locator('[data-id="job-3"] input.row-select').check()
  page.evaluate('document.fonts.ready')
  # Native labels can have different fallback glyph widths. Widen only toolbar
  # labels (not the whole compositor) to assert the intended geometry reserve.
  page.add_style_tag(content='''#downloads-screen .action-strip button, #downloads-screen .action-strip .selection-count {letter-spacing:.7px!important;font-size:14px!important} #download-list{scrollbar-gutter:stable}''')
  for theme in ('classic','cinema','light','cute','matrix','black'):
   page.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
   for lang in ('en','fa','ar','de'):
    page.evaluate('(lang)=>window.ywdSetLanguage(lang)',lang)
    for w,h in ((800,560),(1024,690),(1280,720),(1366,768),(1440,900),(1920,1080)):
     page.set_viewport_size({'width':w,'height':h});page.wait_for_timeout(60)
     before=geometry(page);msg=(theme,lang,w,h)
     assert not before['offscreen'],(msg,before)
     for patch,name in [("{status:'downloading',speed:1000}",'active'),("{status:'downloading',speed:0}",'stall'),("{status:'completed',downloaded:8388608}",'complete'),("{status:'paused',speed:0}",'paused')]:
      page.evaluate(f"Object.assign(fixture.jobs[2],{patch});fixture.emit()")
      same(before,geometry(page),(msg,name))
  browser.close()
print('PASS: 144 adversarial-width toolbar cases, visible controls in bounds, selected pause/resume/completion state transitions and stable row anchors.')
