"""Capture the real renderer at controlled states, including the release for comparison."""
import os
from pathlib import Path
from functools import partial
from threading import Thread
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
from design_v2_dialogs import fixture
out=Path(os.environ['SHOTS']);before=out.name=='audit-before'
src=Path(os.getenv('DIST','frontend/dist'))
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=src)) as server,sync_playwright() as pw:
 Thread(target=server.serve_forever,daemon=True).start()
 b=pw.chromium.launch(executable_path=os.environ['CHROMIUM_EXECUTABLE'],args=['--no-sandbox'])
 def resize(w,h):p.set_viewport_size(dict(width=w,height=h));p.wait_for_timeout(240)
 def start(js,w=800,h=560):
  p=b.new_page(viewport=dict(width=w,height=h),reduced_motion='reduce');p.set_default_timeout(3100)
  p.add_init_script(js);p.goto(f'http://127.0.0.1:{server.server_port}/?existing');p.evaluate('window.ywdStartupReady');return p
 def shot(label):
  p.wait_for_timeout(210);p.screenshot(path=out/(label+'.png'));print(label,flush=True)
 for mode in ['original','v2']:
  p=start(BRIDGE+NEXT_BRIDGE+PHASE2+f"""go.main.App.InterfaceDesign=async()=>'{mode}';go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};fixture.jobs[0].status='paused';""")
  row=p.locator('[data-id=older]').first;row.click();shot(mode+'-compact')
  if not before:expect(p.locator('#details')).to_be_hidden()
  if not before:
   mark=row.locator('.row-select');expect(mark).not_to_be_checked()
   expect(p.locator('#selection-count')).to_have_text('Current file')
   mark.click();expect(mark).to_be_checked()
   expect(p.locator('#selection-count')).to_have_text('1 selected')
   other=p.locator('[data-id=failed]').first.locator('.row-select');other.click();expect(p.locator('#selection-count')).to_have_text('2 selected');shot(mode+'-checked')
   for w,h in [(1024,768),(1280,720),(1920,1080),(800,560)]:
    resize(w,h);expect(p.locator('#details')).to_be_hidden();expect(mark).to_be_checked();expect(other).to_be_checked()
   row.click()
  resize(1440,900);row.click();shot(mode+'-wide')
  if not before:
   expect(p.locator('#details')).to_be_visible();resize(800,560);expect(p.locator('#details')).to_be_hidden()
   resize(1440,900);expect(p.locator('#details')).to_be_visible()
  row.press('Alt+Enter');shot(mode+'-properties')
  if not before:expect(p.locator('#details')).to_be_hidden()
  if not before:
   p.locator('#properties-name').fill('Draft.zip');p.keyboard.press('Escape');p.locator('.property-discard .secondary-btn').click()
   expect(p.locator('#properties-name')).to_have_value('Draft.zip');p.locator('#properties-name').fill('Existing.zip')
  p.keyboard.press('Escape');resize(800,560)
  if mode=='v2':
   p.keyboard.press('Control+k');shot('palette');p.keyboard.press('Escape')
  p.locator('[data-view=collections]').first.click()
  p.get_by_role('button',name='Smart rules',exact=True).click();shot(mode+'-manager')
  p.get_by_role('button',name='New rule').click()
  d=p.locator('dialog.next-rule-editor[open]');name=d.get_by_role('textbox',name='Name',exact=True)
  name.fill('Example');name.press('Escape');shot(mode+'-dirty')
  if not before:
   expect(d.get_by_role('button',name='Save rule')).to_have_count(0)
   d.get_by_role('button',name='Continue editing').click();expect(name).to_be_focused();expect(name).to_have_value('Example')
   name.press('Escape');d.get_by_role('button',name='Discard changes').click()
   p.locator('#next-rules-panel .rule-close').click()
   expect(p.locator('#next-rules-panel')).to_be_hidden()
  p.close()
 p=start(fixture+"test.queues=Array.from({length:6},(_,i)=>({id:i?'q'+i:'q',name:'Queue '+(i+1),concurrency:2}));",1440,900)
 p.locator('#open-named-queues').click();shot('queues-6');p.locator('.queue-overview-card-open').first.click()
 resize(800,560);p.locator('#queue-tab-schedule').click()
 p.locator('#queue-start-enabled').check();p.locator('#queue-end-enabled').check();shot('once')
 p.locator('#queue-calendar-toggle').click();p.locator('#queue-prev-month').click()
 p.locator('#queue-calendar-days button').nth(3).click()
 if p.locator('#queue-calendar').is_visible():p.keyboard.press('Escape')
 for part in ['both','stop']:
  if part=='stop':p.locator('#queue-start-enabled').uncheck()
  p.locator('#queue-next-occurrence').scroll_into_view_if_needed()
  shot('past-'+part)
  expect(p.locator('#queue-set')).to_be_disabled()
  if not before:
   assert p.locator('#queue-next-occurrence').bounding_box()['width']>210
   assert p.locator('#queue-next-occurrence').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
 p.close();b.close()
