"""Desktop-resize geometry regression in Chromium, not native/DPI evidence."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler

sizes=[(800,560),(1024,690),(1280,720),(1280,800),(1366,768),(1440,900),(1920,1080),(2560,1440)]
BASE=Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  page=browser.new_page(viewport=dict(width=1440,height=900))
  page.add_init_script(BRIDGE+"""
  go.main.App.InterfaceDesign=async()=>'v2';
  go.main.App.ConfirmInterfaceDesignReady=async()=>{};
  fixture.jobs.push({id:'selected-focus',fileName:'Long Persian نام پروژه — download.part02.rar',
    url:'https://example.test/qa/file',status:'downloading',total:100000,downloaded:25439,speed:6713});
  fixture.jobs.push({id:'held-empty',fileName:'Held image.iso',url:'https://example.test/qa/held',
    status:'paused',queueHeld:true,total:10_000_000_000,downloaded:0});
  for(let i=0;i<8;i++) fixture.jobs.push({id:'compact-row-'+i,fileName:'Current image '+i+'.iso',
    url:'https://example.test/qa/item'+i,status:'paused',total:204800,downloaded:12000});
  """)
  page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
  page.wait_for_function('window.ywdV2Downloads && document.querySelector("[data-id=selected-focus]")')
  identified=page.locator('[data-id="selected-focus"]')
  # A large held file must not affect the time estimate for running transfers.
  expect(page.locator('.v2-transfer-remaining')).to_be_visible()
  expect(page.locator('.v2-transfer-eta')).to_have_text('12 s')
  held=page.locator('[data-id="held-empty"]')
  expect(held.locator('.bar-track')).to_be_hidden()
  page.evaluate("window.heldRowBefore=document.querySelector('[data-id=held-empty]'); fixture.jobs.find(j=>j.id==='held-empty').downloaded=5_000_000_000;fixture.emit()")
  expect(held.locator('.bar-track')).to_be_visible()
  assert page.evaluate("window.heldRowBefore===document.querySelector('[data-id=held-empty]')")
  expect(page.locator('.v2-transfer-eta')).to_have_text('12 s')
  identified.click()
  expect(page.locator('#details')).to_be_visible()
  expect(page.locator('#details .v2-inspector-title')).to_have_text('Download details')
  expect(page.locator('.v2-details-tabs button',has_text='Parts')).to_be_hidden()
  assert page.locator('#details .v2-inspector-progress-row').get_by_text('25%').is_visible()
  page.evaluate("""() => {window.resizeKeepRow=document.querySelector('[data-id=selected-focus]')}""")
  for w,h in sizes+list(reversed(sizes)):
   page.set_viewport_size(dict(width=w,height=h))
   expect(identified).to_have_class(__import__('re').compile('active'))
   expect(page.locator('#details')).to_be_visible()
   expect(page.locator('#new-download')).to_be_visible()
   assert page.locator('#new-download').evaluate("""el => { const r=el.getBoundingClientRect();
     return el.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2)); }"""),(w,h)
   expect(page.locator('#close-details')).to_be_visible()
   assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),(w,h)
   assert page.locator('#download-list').evaluate('el => el.scrollWidth <= el.clientWidth + 2'), (w,h)
   assert page.evaluate("window.resizeKeepRow===document.querySelector('[data-id=selected-focus]')")
   assert page.locator('#details').evaluate('el => getComputedStyle(el).position')==('static' if w>=1280 and h>=740 else 'absolute'),(w,h)
   assert identified.locator('.row-select').evaluate("""el => el.checked && getComputedStyle(el,'::after').content!== 'none'""")
   assert page.locator('.v2-global-status').evaluate('el => el.getBoundingClientRect().bottom<=innerHeight+1')
   assert page.locator('.v2-rail-utilities').evaluate('el => el.getBoundingClientRect().bottom<=innerHeight+1')
  page.set_viewport_size(dict(width=800,height=560))
  page.locator('#close-details').click()
  assert page.locator('#download-list').evaluate('''list => {
    list.scrollTop=0;
    const rect=list.getBoundingClientRect();
    return [...list.querySelectorAll('.download-row')].filter(row=>{
      const r=row.getBoundingClientRect();
      return r.top>=rect.top-1 && r.bottom<=rect.bottom+1;
    }).length;
  }''') >= 5, page.locator('#download-list').bounding_box()
  screenshot_dir=os.getenv('YWD_COMPONENT_UI_CAPTURE_DIR')
  if screenshot_dir:
   page.screenshot(path=str(Path(screenshot_dir)/'downloads-800x560-local-fixture.png'))
  options=page.get_by_role('button',name='Filter and sort')
  options.click()
  expect(page.locator('.v2-secondary-filters')).to_be_visible()
  assert page.locator('.v2-secondary-filters').evaluate('el => { const r=el.getBoundingClientRect();return r.left>=0 && r.right<=innerWidth }')
  sort=page.locator('.v2-sort-tools [data-value=name]');sort.focus();sort.press('Escape')
  expect(options).to_be_focused()
  expect(page.locator('.v2-secondary-filters')).to_be_hidden()
  page.locator('button[data-view=settings]').click()
  for tab in ['general','appearance','downloads','save','proxy']:
   button=page.locator(f'[data-settings-tab="{tab}"]')
   expect(button).to_be_in_viewport()
   button.click()
   assert page.locator('#settings-screen').evaluate('el => el.scrollWidth <= el.clientWidth+1'),tab
  page.locator('button[data-view=all]').click()
  page.locator('#new-download').click()
  expect(page.locator('#add-dialog')).to_be_visible()
  assert page.locator('#add-dialog').evaluate("""el => {const r=el.getBoundingClientRect();return r.top>=0&&r.left>=0&&r.bottom<=innerHeight&&r.right<=innerWidth}""")
  browser.close()
 server.shutdown()
print('PASS: responsive desktop resize geometry; focused filter disclosure, independent Settings scroll, mounted selected card, and accessible dialogs.')
