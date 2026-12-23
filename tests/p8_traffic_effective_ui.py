"""Both production settings interfaces, deterministic bridge; Go tests verify policy."""
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer
from threading import Thread
import json
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
from next_traffic_schedule_ui import SCHEDULE

BASE=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('YWD_TRAFFIC_EVIDENCE',BASE/'p8-traffic-evidence'))
OUT.mkdir(parents=True,exist_ok=True)
STATE=r"""
fixture.configuredCap=512;
window.go.main.App.TrafficState=async()=>{
 const p=fixture.profile;
 const schedule=fixture.timed.enabled? fixture.timed.speedLimitKiB:0;
 const candidates={manual:fixture.configuredCap,...(['custom','background'].includes(fixture.mode)?{[fixture.mode]:p[fixture.mode].speedLimitKiB}:{}),timed:schedule};
 const cap=Math.min(Infinity,...Object.values(candidates).filter(v=>v>0));
 return {mode:fixture.mode,configuredConcurrency:3,effectiveConcurrency:3,configuredConnections:4,effectiveConnections:4,configuredSpeedLimitKiB:fixture.configuredCap,
 effectiveSpeedLimitKiB:isFinite(cap)?cap:0,effectiveSpeedLimitSources:Object.keys(candidates).filter(k=>candidates[k]===cap),
 profiles:p,schedule:fixture.timed,scheduledSpeedLimitKiB:schedule};
 };
"""
def run(page, url, design):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+SCHEDULE+STATE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(url+'?existing')
 expect(page.locator('[data-id=older]')).to_be_visible()
 page.locator('[data-view=settings]').click();page.get_by_role('tab',name='Network' if design=='v2' else 'Connection',exact=True).click()
 profile=page.locator('#next-traffic-profiles')
 cap=profile.locator('#next-traffic-effective')
 current=profile.locator('#next-traffic-active-profile')
 save=profile.locator('#next-traffic-apply')
 speed=profile.get_by_role('group',name='Custom limits').get_by_role('spinbutton',name='Per-file ceiling (KiB/s; 0 = unlimited)')
 expect(save).to_have_text('Save custom limits');expect(save).to_be_disabled()
 expect(current).to_have_text('Current traffic mode: Balanced')
 expect(cap).to_contain_text('512 KiB/s')
 expect(cap).to_contain_text('Configured limit')
 speed.fill('128')
 expect(cap).to_contain_text('512 KiB/s') # draft cannot masquerade as effective
 save.click();expect(save).to_be_disabled()
 expect(current).to_have_text('Current traffic mode: Balanced');expect(cap).to_contain_text('512 KiB/s')
 assert page.evaluate('fixture.mode==="balanced" && fixture.profile.custom.speedLimitKiB===128 && !fixture.calls.some(c=>c[0]==="traffic")')
 for width,height in [(1440,900),(1010,660),(800,560)]:
  page.set_viewport_size({'width':width,'height':height})
  profile.locator('h2').scroll_into_view_if_needed()
  page.screenshot(path=OUT/f'{design}-{width}x{height}-balanced-edit-custom.png')
 # Explicit mode change through the status selector only.
 page.locator('#next-traffic-mode').evaluate("e=>{e.value='custom';e.dispatchEvent(new Event('change',{bubbles:true}))}")
 expect(current).to_have_text('Current traffic mode: Custom')
 expect(cap).to_contain_text('128 KiB/s');expect(cap).to_contain_text('Custom limits')
 panel=page.locator('#next-traffic-schedule')
 enable=panel.locator('#next-traffic-schedule-enabled');limit=panel.locator('#next-traffic-schedule-limit');apply=panel.locator('#next-traffic-schedule-apply')
 enable.check();limit.fill('256');apply.click();expect(apply).to_be_disabled()
 expect(cap).to_contain_text('128 KiB/s');expect(cap).to_contain_text('Custom limits');expect(cap).not_to_contain_text('Timed ceiling')
 limit.fill('128');apply.click();expect(apply).to_be_disabled()
 expect(cap).to_contain_text('Custom limits + Timed ceiling')
 limit.fill('64');apply.click();expect(apply).to_be_disabled()
 expect(cap).to_contain_text('64 KiB/s');expect(cap).to_contain_text('Timed ceiling');expect(cap).not_to_contain_text('Custom limits')
 for width,height in [(1440,900),(1010,660),(800,560)]:
  page.set_viewport_size({'width':width,'height':height})
  profile.locator('h2').scroll_into_view_if_needed()
  page.screenshot(path=OUT/f'{design}-{width}x{height}-custom-timed-restricts.png')
 enable.uncheck();apply.click();expect(apply).to_be_disabled()
 expect(cap).to_contain_text('128 KiB/s');expect(cap).to_contain_text('Custom limits')
 profile.locator('#next-traffic-profile-edit').evaluate("e=>{e.value='background';e.dispatchEvent(new Event('change',{bubbles:true}))}")
 expect(save).to_have_text('Save background limits')
 # Localized labels and numeric units are distinct; update locale after
 # rendering to catch stale labels in each dynamic section.
 page.set_viewport_size({'width':800,'height':560})
 page.evaluate("window.ywdSetLanguage('fa');document.documentElement.dataset.theme='light'")
 expect(save).to_have_text('ذخیرهٔ محدودیت‌های پس‌زمینه')
 expect(cap).to_contain_text('سقف مؤثر در آخرین بررسی')
 expect(cap).to_contain_text('128 KiB/s')
 expect(cap.locator('strong')).to_have_attribute('dir','ltr')
 if design=='v2':expect(page.locator('html')).to_have_attribute('dir','rtl')
 assert profile.evaluate('el=>el.scrollWidth<=el.clientWidth+1')
 profile.locator('h2').scroll_into_view_if_needed()
 page.screenshot(path=OUT/f'{design}-800x560-fa-light.png')
 page.evaluate("window.ywdSetLanguage('en')")
 expect(save).to_have_text('Save background limits')
 print('PASS',design,'inactive save keeps mode, active cap reason, weaker/equal/stronger timed ceiling and removing schedule, scoped caption, FA/light compact labels')

if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start()
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   for design in ('original','v2'):
    page=browser.new_page(viewport={'width':1440,'height':900})
    run(page,f'http://127.0.0.1:{server.server_port}/',design);page.close()
   browser.close()
