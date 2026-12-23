"""Renderer-only evidence for P14 geometry and branding; native CI is separate."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,json
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler

DIST=Path(os.environ.get('YWD_RENDERER_DIST',Path(__file__).resolve().parents[1]/'frontend'/'dist'))
OUT=Path(os.environ.get('YWD_RENDERER_EVIDENCE','/tmp/ywd-p14-visual'))
OUT.mkdir(parents=True,exist_ok=True)
BASELINE=os.environ.get('P14_BASELINE')=='1'
def rect(page,sel):
 return page.locator(sel).evaluate('e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right,bottom:r.bottom}}')
def create(page,base,design):
 page.add_init_script(BRIDGE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(base+'/?existing')
 expect(page.locator('.nav-btn[data-view=all]')).to_be_visible()
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=DIST)) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 base=f'http://127.0.0.1:{server.server_port}'
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  p=browser.new_page(viewport={'width':1440,'height':900})
  create(p,base,'original')
  p.locator('.nav-btn[data-view=settings]').click();p.locator('[data-settings-tab=appearance]').click()
  expect(p.locator('.appearance-choices')).to_be_visible()
  cards=p.locator('.appearance-choice')
  # Use actual initial viewport without scrolling.
  geometry=[]
  for size in [(1920,1080),(1440,900),(1280,720),(1024,768),(1000,660),(800,560)]:
   w,h=size;p.set_viewport_size({'width':w,'height':h});p.locator('#settings-scroll').evaluate('e=>e.scrollTop=0')
   p.wait_for_timeout(120)
   boxes=cards.evaluate_all('es=>es.map(e=>{let r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height,r.bottom]})')
   scroll=rect(p,'#settings-scroll');save=rect(p,'.setting-savebar')
   geometry.append({'interface':'original','view':'appearance','size':size,'cards':boxes,'scroll':scroll,'save':save})
   if not BASELINE:
    assert save['bottom']<=h and scroll['bottom']<=save['y']+1,(size,scroll,save)
    if w>=1440:
     assert len({round(b[1]) for b in boxes})==2 and max(b[4] for b in boxes)<=scroll['bottom'],(size,boxes,scroll)
   if w in (1440,800):p.screenshot(path=OUT/f'original-appearance-{w}.png')
  p.close()
  p=browser.new_page(viewport={'width':1440,'height':900})
  create(p,base,'v2')
  if BASELINE:expect(p.locator('.v2-transfer-hero')).to_be_visible()
  else:expect(p.locator('.v2-transfer-hero')).to_be_hidden()
  p.evaluate("fixture.jobs.forEach(j=>{if(j.status==='downloading')j.status='paused';j.speed=0});fixture.emit()");expect(p.locator('.v2-idle-transfer')).to_have_count(1)
  if not BASELINE:expect(p.get_by_role('button',name='Pause all')).to_be_disabled()
  for w,h in [(1920,1080),(1440,900),(1280,720),(1024,768),(1000,660),(800,560)]:
   p.set_viewport_size({'width':w,'height':h});p.wait_for_timeout(100)
   lane=rect(p,'.v2-download-hero-lane')
   geometry.append({'interface':'v2','view':'downloads','size':[w,h],'lane':lane})
   if not BASELINE:
    head=rect(p,'.v2-download-top');assert lane['h']<=88 and head['h']<=88,(lane,head);assert head['right']<=w+1,(w,head)
    expect(p.get_by_role('button',name='Add URL',exact=True)).to_be_visible()
    expect(p.locator('.v2-transfer-hero')).to_be_hidden()
   if w in (1440,800):p.screenshot(path=OUT/f'v2-downloads-{w}.png')
  p.set_viewport_size({'width':1440,'height':900})
  p.locator('.nav-btn[data-view=updates]').click();expect(p.locator('.v2-update-app-mark img')).to_be_visible()
  for theme,asset in [('classic','classic'),('cinema','cinema'),('light','light'),('cute','pink'),('matrix','matrix'),('black','pure-black')]:
   p.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme);p.wait_for_timeout(60)
   content=p.locator('.v2-update-app-mark img').evaluate('e=>getComputedStyle(e).content')
   geometry.append({'interface':'v2','view':'updates','theme':theme,'logo':content})
   if not BASELINE:assert f'application-brand-{asset}.svg' in content,(theme,content)
   p.screenshot(path=OUT/f'v2-updates-{asset}.png')
  browser.close()
 (OUT/'geometry.json').write_text(json.dumps(geometry,indent=2))
 print('PASS: renderer geometry and themed update logo; native packaged verification separate')
