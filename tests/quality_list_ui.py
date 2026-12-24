"""Targeted renderer test: quality list expands, scrolls and preserves admitted exact formats."""
from followup_single_media_ui import BRIDGE,NEXT_BRIDGE,PHASE2,JOBS,EXTRA,VIDEO,ART,QuietHandler
from playwright.sync_api import sync_playwright,expect
from http.server import ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
import os
root=Path(__file__).resolve().parents[1]
out=Path(os.environ.get('SHOTS','shots'));out.mkdir(parents=True,exist_ok=True)
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=root/'frontend/dist')) as server,sync_playwright() as pw:
 Thread(target=server.serve_forever,daemon=True).start()
 browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
 for design,w,h,lang,theme in [('v2',1440,900,'en','classic'),('original',1440,900,'en','classic'),('v2',800,560,'fa','pink'),('original',800,560,'fa','light')]:
  p=browser.new_page(viewport=dict(width=w,height=h),reduced_motion='reduce')
  p.set_default_timeout(6000); errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
  p.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+EXTRA+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
  p.goto(f'http://127.0.0.1:{server.server_port}/?existing')
  expect(p.locator('[data-id=older]')).to_be_visible()
  p.evaluate("([l,t])=>{document.documentElement.dataset.theme=t;window.ywdSetLanguage(l)}",[lang,theme])
  p.evaluate('art=>fixture.art=art',ART)
  p.locator('#new-download').click();p.locator('#add-url').fill(VIDEO);p.locator('#paste-start').click()
  expect(p.locator('#next-media-results')).to_be_visible()
  q=p.locator('#next-media-quality-choices'); more=p.locator('#next-media-more-qualities'); dl=p.locator('#next-media-download')
  expect(more).to_be_visible();expect(more).to_have_attribute('aria-expanded','false')
  assert q.locator('input').count()>=8
  assert q.evaluate('e=>e.scrollHeight>e.clientHeight')
  assert q.locator('input').first.evaluate('e=>getComputedStyle(e).appearance')=='none'
  label=f'{design}-{lang}-{w}'
  p.screenshot(path=out/(label+'-collapsed.png'))
  original_height=q.evaluate('e=>e.clientHeight')
  original_format=p.locator('#next-media-format').input_value()
  more.click();expect(more).to_have_attribute('aria-expanded','true');assert q.evaluate('e=>e.clientHeight')>original_height
  assert p.locator('#next-media-format').input_value()==original_format
  p.screenshot(path=out/(label+'-expanded.png'))
  q.locator('input[value="144p"]').check();expect(p.locator('#next-media-format')).to_have_value('v144');expect(q.locator('input[value="144p"]')).to_be_checked()
  expect(more).to_have_attribute('aria-expanded','true')
  assert q.evaluate('e=>{let b=e.querySelector("input:checked").closest("label").getBoundingClientRect(),r=e.getBoundingClientRect();return b.top>=r.top-1&&b.bottom<=r.bottom+1}')
  p.screenshot(path=out/(label+'-low-quality.png'))
  # A keyboard focus remains on the selected real native radio after a rerender.
  expect(q.locator('input:checked')).to_be_focused()
  more.click();expect(more).to_have_attribute('aria-expanded','false');expect(q.locator('input[value="144p"]')).to_be_checked()
  assert q.evaluate('e=>e.scrollWidth<=e.clientWidth+1')
  expect(dl).to_be_in_viewport();expect(dl).to_be_enabled();dl.click()
  expect(p.locator('#add-dialog')).not_to_be_visible()
  assert p.evaluate("fixture.calls.filter(c=>c[0]==='confirmed-phase2-media').map(c=>c[2])")==['v144']
  assert not errors,errors
  print('PASS',label,'all options and low-quality admission',flush=True);p.close()
 browser.close()
