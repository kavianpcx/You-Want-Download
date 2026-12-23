"""Renderer only: independent traffic profile validation, preferences, and timed ceiling."""
from functools import partial
from http.server import ThreadingHTTPServer
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import BASE,PHASE2
from next_traffic_schedule_ui import SCHEDULE
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for design in ('original','v2'):
   page=browser.new_page(viewport={'width':1024,'height':690})
   page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+SCHEDULE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
   page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
   expect(page.locator('[data-id=older]')).to_be_visible()
   page.locator('[data-view=settings]').click();network='Network' if design=='v2' else 'Connection'
   page.get_by_role('tab',name=network,exact=True).click()
   profile=page.locator('#next-traffic-profiles');expect(profile).to_be_visible()
   expect(page.locator('#next-traffic-save-scope')).to_have_text('Saving limits does not switch the active traffic mode or save general preferences.')
   speed=profile.get_by_role('group',name='Custom limits').get_by_role('spinbutton',name='Per-file ceiling (KiB/s; 0 = unlimited)')
   speed.fill('32')
   assert speed.evaluate('e=>!e.checkValidity()')
   assert page.evaluate('!hasSettingsDraft()'),'invalid profile draft leaked into general preferences'
   expect(page.locator('#next-traffic-apply')).to_be_disabled();expect(page.locator('#next-traffic-apply')).to_have_text('Save custom limits')
   assert page.evaluate("!fixture.calls.some(c=>c[0]==='traffic-profiles')")
   # Navigate to general settings without silently discarding/applying draft.
   page.get_by_role('tab',name='General',exact=True).click()
   cb=page.locator('#settings-autopaste')
   value=not cb.is_checked()
   cb.set_checked(value)
   if design=='original':page.locator('#settings-form button[type=submit]').click()
   page.wait_for_function("(value)=>fixture.calls.some(c=>c[0]==='save-settings'&&c[1].autoPaste===value)",arg=value)
   assert page.evaluate("!fixture.calls.some(c=>c[0]==='traffic-profiles'||c[0]==='timed')")
   page.get_by_role('tab',name=network,exact=True).click()
   expect(speed).to_have_value('32')
   speed.fill('128');speed.press('Enter')
   page.wait_for_function("fixture.calls.filter(c=>c[0]==='traffic-profiles').length===1")
   assert page.evaluate("fixture.profile.custom.speedLimitKiB===128&&fixture.calls.filter(c=>c[0]==='save-settings').length===1&&!fixture.calls.some(c=>c[0]==='timed')")
   # The other Apply is not part of the traffic-profile Apply or preferences save.
   panel=page.locator('#next-traffic-schedule')
   panel.locator('#next-traffic-schedule-enabled').check()
   panel.locator('#next-traffic-schedule-start').fill('22:00');panel.locator('#next-traffic-schedule-end').fill('06:00')
   panel.locator('#next-traffic-schedule-limit').fill('128')
   panel.locator('#next-traffic-weekday-4').check()
   panel.locator('#next-traffic-schedule-limit').press('Enter')
   page.wait_for_function("fixture.calls.filter(c=>c[0]==='timed').length===1")
   assert page.evaluate("fixture.calls.filter(c=>c[0]==='traffic-profiles').length===1&&fixture.calls.filter(c=>c[0]==='save-settings').length===1&&!fixture.calls.some(c=>c[0]==='switch')")
   page.close()
  browser.close()
 print('PASS: Original/V2 invalid independent traffic draft cannot lock general preferences; explicit/keyboard Apply routes to correct APIs only.')
