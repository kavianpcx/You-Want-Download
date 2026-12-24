from design_v2_dialogs import fixture,src
from everyday_ui_smoke import QuietHandler,BRIDGE
from playwright.sync_api import sync_playwright,expect
from http.server import ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
import os
d=Path(os.environ['SHOTS']);before=d.name=='before'
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=src)) as server,sync_playwright() as pw:
 Thread(target=server.serve_forever,daemon=True).start()
 b=pw.chromium.launch(executable_path=os.environ['CHROMIUM_EXECUTABLE'],args=['--no-sandbox'])
 def setup(script,w,h):
  p=b.new_page(viewport=dict(width=w,height=h),reduced_motion='reduce');p.set_default_timeout(3400)
  p.add_init_script(script);p.goto(f'http://127.0.0.1:{server.server_port}/?existing');p.evaluate('window.ywdStartupReady');return p
 def shot(label):
  p.wait_for_timeout(300);p.screenshot(path=d/(label+'.png'));print(label,flush=True)
 for mode in ['original','v2']:
  p=setup(BRIDGE+f"go.main.App.InterfaceDesign=async()=>'{mode}';go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};",800,560)
  p.locator('[data-view=settings]').first.click()
  if p.locator('[data-settings-tab=connection]').first.is_visible():p.locator('[data-settings-tab=connection]').first.click()
  combo=p.locator('#settings-screen .select-trigger:visible').first
  for lang in ['en','fa']:
   p.evaluate('lang=>window.ywdSetLanguage(lang)',lang)
   for theme in ['classic','cinema','light','cute','matrix','black']:
    p.evaluate("t=>{if(t==='classic')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=t}",theme)
    combo.press('Enter');expect(combo).to_have_attribute('aria-expanded','true')
    popup=p.locator('#'+combo.get_attribute('aria-controls'));box=popup.bounding_box()
    assert box['x']>=0 and box['y']>=0 and box['x']+box['width']<=801 and box['y']+box['height']<=561,box
    p.keyboard.press('ArrowDown')
    if lang=='en' or theme=='light':shot(mode+'-settings-'+lang+'-'+theme)
    p.keyboard.press('Escape');expect(combo).to_have_attribute('aria-expanded','false');expect(combo).to_be_focused()
   print('PASS',mode,lang,'6 themes')
  p.close()
 b.close()
