"""Renderer-only forced-colors emulation. Not Windows DPI or native HC proof."""
from functools import partial
from http.server import ThreadingHTTPServer
import os,json
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE,VIDEO,fill_value
from next_phase2_features_ui import PHASE2
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('P8_FORCED_COLORS_OUT','/tmp/ywd-p8-forced-colors'))
OUT.mkdir(parents=True,exist_ok=True)
def run(page,url,design,lang,width,height):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
 page.evaluate("(lang)=>window.ywdSetLanguage(lang)",lang)
 page.keyboard.press('Control+n')
 field=page.locator('#add-url');expect(field).to_be_focused();expect(field).to_have_attribute('dir','ltr')
 opts=page.evaluate("""()=>{const t=document.activeElement,s=getComputedStyle(t),d=document.querySelector('#add-dialog'),r=d.getBoundingClientRect();return {forced:matchMedia('(forced-colors: active)').matches,outline:s.outlineStyle,width:s.outlineWidth,outlineColor:s.outlineColor,borderColor:s.borderColor,lang:document.documentElement.lang,dir:document.documentElement.dir,dialog:[r.left,r.top,r.right,r.bottom],viewport:[innerWidth,innerHeight],focus:t.id,cssDpr:devicePixelRatio}}""")
 assert opts['forced'] and opts['outline']!='none' and float(opts['width'].rstrip('px'))>=1,opts
 assert opts['dialog'][0]>=-1 and opts['dialog'][2]<=opts['viewport'][0]+1,opts
 page.screenshot(path=OUT/f'{design}-{lang}-{width}x{height}-entry.png')
 fill_value(field,VIDEO)
 page.locator('#paste-start').click()
 expect(page.locator('#next-media-download')).to_be_visible(timeout=12000)
 opt=page.locator('#next-media-contents-choices [data-value="audio-only"]')
 opt.focus();page.keyboard.press('Space');expect(opt).to_have_attribute('aria-checked','true')
 assert page.locator('#next-media-download').bounding_box()['y']+page.locator('#next-media-download').bounding_box()['height']<=height+1
 page.screenshot(path=OUT/f'{design}-{lang}-{width}x{height}-media.png')
 page.keyboard.press('Escape');expect(page.locator('#add-dialog')).not_to_be_visible()
 return dict(design=design,language=lang,size=[width,height],entry=opts)
if __name__=='__main__':
 results=[]
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start()
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   for design in ('original','v2'):
    for lang in ('en','fa'):
     for width,height in ((800,560),(1440,900)):
      p=browser.new_page(viewport={'width':width,'height':height},forced_colors='active')
      results.append(run(p,f'http://127.0.0.1:{server.server_port}/',design,lang,width,height));p.close()
   browser.close()
 (OUT/'report.json').write_text(json.dumps({'method':'Chromium forced-colors renderer emulation; not native Windows scaling or physical accessibility testing','cases':results},indent=2))
 print('PASS',len(results),'forced-colors emulated UI cases')
