"""Owner follow-up §§27–28: exact frontend with deterministic Wails fixture.

No real connection is implied by these browser states; Windows lifecycle and
native setup must be validated on the exact packaged candidate separately.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
from next_traffic_schedule_ui import SCHEDULE

ROOT = Path(os.environ.get('YWD_NEXT_TEST_ROOT', Path(__file__).resolve().parents[1]))
CAP=Path(os.environ['YWD_NEXT_SCREENSHOTS']) if 'YWD_NEXT_SCREENSHOTS' in os.environ else ROOT/'followup-settings-evidence'
BEFORE=os.environ.get('YWD_CAPTURE_BASELINE')=='1'
LONG='/user/Fixture نصب Browser Profile/Very long prepared extension folder/Another meaningful component/extension'
EXTRA=f"""
fixture.browserConnected=false;fixture.browserPrepared=false;
fixture.browserBroken=false;
Object.assign(window.go.main.App,{{
 BrowserSetupChoices:async()=>[{{id:'edge',name:'Microsoft Edge',installed:true,preferred:true,installMode:'guided-local'}},{{id:'arc',name:'Arc',installed:false}}],
 PrepareBrowserExtension:async id=>{{fixture.browserPrepared=true;return {{directory:{json.dumps(LONG)},page:'edge://extensions/',nativeHandoff:true,opened:false,state:'manual-required'}}}},
 BrowserSetupStatus:async id=>{{if(fixture.browserBroken)throw Error('Host unavailable');return {{registered:fixture.browserPrepared,connected:fixture.browserConnected,state:fixture.browserConnected?'connected':fixture.browserPrepared?'native-ready':'setup-required'}}}}
}});
"""

def snapshot(page,design,theme,width,height,part):
    page.screenshot(path=CAP/f'{design}-{theme}-{width}x{height}-{part}.png')

def inspect_manual(page,design,theme,width,height):
    d=page.locator('#browser-setup-dialog')
    body=d.locator('.browser-setup-body')
    status=d.locator('#browser-setup-status')
    expect(status).to_contain_text('not yet verified')
    expect(d.locator('#browser-setup-directory')).to_have_value(LONG)
    # Keep header/footer still with exactly one scrolling region when Manual is long.
    measurements=d.evaluate("""d=>{const frame=d.getBoundingClientRect(),body=d.querySelector('.browser-setup-body'),
      steps=d.querySelector('#browser-setup-instructions'),footer=d.querySelector('.browser-setup-footer'),head=d.querySelector('.browser-setup-head');
      const report=e=>{const r=e.getBoundingClientRect();return {top:r.top,bottom:r.bottom,scroll:e.scrollHeight,client:e.clientHeight,overflow:getComputedStyle(e).overflowY}};
      return {frame:report(d),body:report(body),steps:report(steps),footer:report(footer),head:report(head)}}""")
    if not BEFORE:
        assert measurements['frame']['overflow']=='hidden',measurements
        assert measurements['steps']['overflow']=='visible',measurements
        assert measurements['body']['overflow']=='auto',measurements
        assert measurements['footer']['bottom']<=height+1 and measurements['head']['top']>=0,measurements
        expect(d.get_by_role('button',name='Reopen browser')).to_be_hidden()
        assert d.locator('#browser-setup-local-steps li').count()==3
        assert d.locator('.primary-btn:visible').count()==1
    snapshot(page,design,theme,width,height,'browser-manual')
    return measurements

results=[]
CAP.mkdir(parents=True,exist_ok=True)
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for design in ('original','v2'):
   page=browser.new_page(viewport={'width':1440,'height':900})
   page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+SCHEDULE+EXTRA+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
   page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
   expect(page.locator('[data-id=older]')).to_be_visible()
   page.locator('[data-view=settings]').click();page.get_by_role('button',name='Set up in browser').click()
   d=page.locator('#browser-setup-dialog')
   d.get_by_role('button',name='Set up extension').click()
   expect(d.get_by_role('button',name='Check connection')).to_be_visible()
   for theme in ['classic','cinema','light','cute','matrix','black']:
    for w,h in [(1440,900),(1010,660),(800,560)]:
     page.set_viewport_size({'width':w,'height':h})
     page.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
     d.locator('.browser-setup-body').evaluate('e=>e.scrollTop=0')
     page.wait_for_timeout(50)
     results.append({'design':design,'theme':theme,'viewport':[w,h],'manual':inspect_manual(page,design,theme,w,h)})
   if not BEFORE:
    d.get_by_role('button',name='Copy folder path').click()
    expect(d.locator('#browser-setup-feedback')).to_have_text('Folder path copied.')
    assert page.evaluate('fixture.calls.some(c=>c[0]==="copy-browser-path"&&c[1].length>70)')
    d.get_by_text('Troubleshooting',exact=True).click()
    expect(d.get_by_role('button',name='Reopen browser')).to_be_visible()
    d.get_by_role('button',name='Reopen browser').click()
    expect(d.locator('#browser-setup-feedback')).to_contain_text('Address copied.')
    page.evaluate('fixture.browserConnected=true')
    d.get_by_role('button',name='Check connection').click()
    expect(d.locator('#browser-setup-status')).to_have_text('Browser connection verified.')
    d.locator('.browser-setup-stage-details summary').click()
    expect(d.get_by_text('Not tested in this dialog',exact=True)).to_be_visible()
    page.evaluate('fixture.browserBroken=true;window.dispatchEvent(new Event("focus"))')
    expect(d.locator('#browser-setup-status')).to_contain_text('Could not verify')
    expect(d.get_by_role('button',name='Check connection')).to_be_visible()
   d.get_by_role('button',name='Close browser setup').click()
   expect(d).not_to_be_visible()
   page.get_by_role('tab',name='Network' if design=='v2' else 'Connection',exact=True).click()
   traffic=page.locator('#next-traffic-profiles')
   expect(traffic).to_be_visible()
   custom=traffic.get_by_role('group',name='Custom limits')
   save=traffic.locator('#next-traffic-apply')
   speed=custom.get_by_role('spinbutton',name='Per-file ceiling (KiB/s; 0 = unlimited)')
   if not BEFORE:
    expect(traffic.get_by_role('group',name='Background limits')).to_be_hidden()
    expect(save).to_be_disabled()
    expect(traffic.locator('#next-traffic-active-profile')).to_have_text('Current traffic mode: Balanced')
    speed.fill('128')
    editor=traffic.locator('#next-traffic-profile-edit')
    editor.evaluate("e=>{e.value='background';e.dispatchEvent(new Event('change',{bubbles:true}))}")
    expect(custom).to_be_hidden()
    back=traffic.get_by_role('group',name='Background limits')
    expect(back).to_be_visible()
    back.get_by_role('spinbutton',name='Per-file ceiling (KiB/s; 0 = unlimited)').fill('256')
    save.click();expect(save).to_be_disabled()
    assert page.evaluate('fixture.profile.background.speedLimitKiB===256&&fixture.profile.custom.speedLimitKiB===0')
    editor.evaluate("e=>{e.value='custom';e.dispatchEvent(new Event('change',{bubbles:true}))}")
    expect(speed).to_have_value('128');expect(save).to_be_enabled()
    save.click();expect(save).to_be_disabled()
    assert page.evaluate('fixture.profile.background.speedLimitKiB===256&&fixture.profile.custom.speedLimitKiB===128')
   else:
    speed.fill('128');save.click()
   for w,h in [(1440,900),(1010,660),(800,560)]:
    page.set_viewport_size({'width':w,'height':h});page.evaluate("document.documentElement.dataset.theme='classic'")
    traffic.locator('h2').scroll_into_view_if_needed();snapshot(page,design,'classic',w,h,'traffic-establish-saved')
   panel=page.locator('#next-traffic-schedule')
   enable=panel.locator('#next-traffic-schedule-enabled')
   enable.check()
   start=panel.locator('#next-traffic-schedule-start')
   if not BEFORE:
    start.fill('22:00');start.press('Shift+ArrowUp');expect(start).to_have_value('22:15')
    start.press('ArrowDown');expect(start).to_have_value('22:14')
    start.fill('22:00')
   for w,h in [(1440,900),(1010,660),(800,560)]:
    page.set_viewport_size({'width':w,'height':h});panel.locator('h3').scroll_into_view_if_needed();snapshot(page,design,'classic',w,h,'traffic-timed')
   page.close()
  browser.close()
(CAP/'results.json').write_text(json.dumps(results,indent=2))
print(f'PASS {len(results)} manual browser geometry cases; profile draft + weekly clock tests, renderer only, before={BEFORE}.')
