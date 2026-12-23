"""Actual renderer proof: notices remain visible without covering Save/Clear."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,json
from playwright.sync_api import sync_playwright,expect
from design_v2_dialogs import fixture,Handler
ROOT=Path(__file__).resolve().parents[1]
OUT=os.getenv('YWD_NOTICE_EVIDENCE')
def box(page,selector):
 return page.locator(selector).bounding_box()
def no_overlap(a,b):
 return a['x']+a['width']<=b['x'] or b['x']+b['width']<=a['x'] or a['y']+a['height']<=b['y'] or b['y']+b['height']<=a['y']
def verify_visible_actions(page,selectors):
 toast=box(page,'#toast')
 assert toast and toast['y']>=0 and toast['y']+toast['height']<=page.viewport_size['height'],toast
 for selector in selectors:
  action=page.locator(selector)
  if action.is_visible():
   assert no_overlap(toast,action.bounding_box()),(selector,toast,action.bounding_box())
def capture(page,name):
 if OUT:
  folder=Path(OUT);folder.mkdir(parents=True,exist_ok=True)
  page.screenshot(path=folder/(name+'.png'))
with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=ROOT/'frontend'/'dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for design in ('original','v2'):
   page=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
   page.add_init_script(fixture+f"\napp.InterfaceDesign=async()=>'{design}';")
   page.goto(f'http://127.0.0.1:{server.server_port}/')
   page.locator('#open-named-queues').click();page.locator('.queue-overview-card-open').first.click()
   expect(page.locator('#queues-dialog[open]')).to_be_visible()
   for w,h in ((1440,900),(1024,690),(800,560)):
    page.set_viewport_size({'width':w,'height':h})
    tab=page.locator('#queue-tab-schedule')
    # At split-to-compact breakpoints the matchMedia listener updates
    # the tabs asynchronously. Wait for the real tab before selecting it.
    if w < (1280 if design=='original' else 1100):
     expect(tab).to_be_visible();tab.click()
    elif tab.is_visible():tab.click()
    expect(page.locator('#queue-schedule-panel')).to_be_visible()
    page.locator('#queue-mode-repeat').check()
    page.locator('#queue-start-enabled').check();page.locator('#queue-end-enabled').check()
    actions=page.locator('#queue-schedule-actions');actions.scroll_into_view_if_needed()
    # Long error notice should remain present and readable; actual Save/Clear
    # geometries must not intersect even though pointer-events is none.
    page.evaluate("report('Fixture error: saving the schedule failed. Please review these settings and try again.','error')")
    expect(page.locator('#toast')).to_be_visible()
    expect(page.locator('#toast-status')).to_contain_text('saving the schedule failed')
    page.wait_for_timeout(120)
    verify_visible_actions(page,('#queue-set','#queue-clear'))
    if design=='v2' and w==1440:assert no_overlap(box(page,'#toast'),box(page,'#queue-schedule-panel'))
    capture(page,f'{design}-queue-{w}')
   # Use actual Add URL modal. The body notice must not intercept modal
   # actions; it remains present and readable once the modal closes.
   page.reload();page.locator('#new-download').click()
   expect(page.locator('#add-dialog[open]')).to_be_visible()
   page.evaluate("report('Fixture error reported while a modal is open.','error')")
   expect(page.locator('#toast-status')).to_contain_text('Fixture error')
   assert page.locator('#add-dialog').evaluate("e=>e.matches(':modal')")
   cancel=page.locator('#add-dialog button').filter(has_text='Cancel').last
   expect(cancel).to_be_visible()
   assert cancel.evaluate("e=>{let r=e.getBoundingClientRect();let hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return hit===e||e.contains(hit)}")
   cancel.click();expect(page.locator('#add-dialog')).not_to_be_visible()
   expect(page.locator('#toast')).to_be_visible()
   expect(page.locator('#toast-copy')).to_contain_text('Fixture error')
   page.close()
  browser.close()
 print('PASS: Original and V2 notices clear real schedule actions at 1440/1024/800; modal buttons remain actual hit targets and errors are retained.')
