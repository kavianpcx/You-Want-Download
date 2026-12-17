"""Desktop overlay interaction checks using shipped page + controlled bridge (not native DPI)."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler

BASE=Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  page=browser.new_page(viewport={'width':800,'height':560})
  page.add_init_script(BRIDGE+"""
  go.main.App.InterfaceDesign=async()=>'v2';
  go.main.App.ConfirmInterfaceDesignReady=async()=>{};
  """)
  page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
  expect(page.locator('.v2-rail-shell')).to_be_visible()
  page.get_by_role('button',name='Filter and sort').click()
  trigger=page.locator('#file-type-control .select-trigger')
  trigger.focus()
  trigger.press('ArrowDown')
  popup=page.locator('#'+trigger.get_attribute('aria-controls'))
  expect(popup).to_be_visible()
  expect(trigger).to_have_attribute('aria-expanded','true')
  box=popup.bounding_box()
  assert box['x']>=0 and box['x']+box['width']<=800
  assert box['y']>=0 and box['y']+box['height']<=560
  trigger.press('End')
  option=page.locator('#'+trigger.get_attribute('aria-activedescendant'))
  assert option.get_attribute('role')=='option'
  trigger.press('Escape')
  expect(popup).to_be_hidden()
  expect(trigger).to_be_focused()
  trigger.press('ArrowDown')
  expect(popup).to_be_visible()
  trigger.press('Tab')
  expect(popup).to_be_hidden()
  trigger.click()
  popup.get_by_role('option',name='Documents').click()
  expect(page.locator('#file-type-filter')).to_have_value('documents')
  expect(trigger).to_be_focused()
  expect(popup).to_be_hidden()
  trigger.click()
  popup.get_by_role('option',name='All types').click()
  expect(page.locator('#file-type-filter')).to_have_value('all')
  page.get_by_role('button',name='Filter and sort').click()
  row=page.locator('#download-list [data-id]').first
  row.click(button='right')
  menu=page.locator('#download-context')
  expect(menu).to_be_visible()
  assert menu.get_by_role('separator').count()==2
  menu.locator('button:focus').press('End')
  expect(menu.locator('button').last).to_be_focused()
  menu.locator('button:focus').press('Escape')
  expect(menu).to_be_hidden()
  browser.close()
 server.shutdown()
print('PASS: V2 listbox clamping, keyboard end/escape/tab, context grouping and keyboard navigation.')
