"""Renderer only: schedule draft and honest save; backend pacing has Go tests."""
from functools import partial
from http.server import ThreadingHTTPServer
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE,wait_js
from next_phase2_features_ui import BASE,PHASE2

SCHEDULE=r'''
fixture.timed={enabled:false,startMinute:0,endMinute:0,weekdays:[],speedLimitKiB:0};
const trafficPrior=window.go.main.App.TrafficState;
window.go.main.App.TrafficState=async()=>({...await trafficPrior(),schedule:fixture.timed,scheduledSpeedLimitKiB:fixture.timed.enabled?fixture.timed.speedLimitKiB:0});
window.go.main.App.SetTrafficSchedule=async s=>{fixture.calls.push(['timed',s]);if(fixture.rejectTimed)throw Error('fixture write failed');fixture.timed=s};
'''

def test(page,url,interface,width,height):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+SCHEDULE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{interface}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};")
    page.goto(url+'?existing')
    expect(page.locator('[data-id=older]')).to_be_visible()
    wait_js(page,"(document.documentElement.dataset.interfaceDesign==='v2')==="+('true' if interface=='v2' else 'false'))
    page.locator('[data-view=settings]').click()
    page.get_by_role('tab',name='Network' if interface=='v2' else 'Connection',exact=True).click()
    panel=page.locator('#next-traffic-schedule')
    expect(panel).to_be_visible()
    enable=panel.locator('#next-traffic-schedule-enabled'); save=panel.locator('#next-traffic-schedule-apply')
    start=panel.locator('#next-traffic-schedule-start');stop=panel.locator('#next-traffic-schedule-end')
    limit=panel.locator('#next-traffic-schedule-limit');feedback=panel.locator('#next-traffic-schedule-feedback')
    expect(save).to_be_disabled();expect(start).to_be_disabled()
    enable.check();expect(save).to_be_enabled();start.fill('22:00');stop.fill('22:00');expect(save).to_be_disabled()
    stop.fill('06:00');limit.fill('32');expect(save).to_be_disabled();limit.fill('128')
    for day in range(7):panel.locator('#next-traffic-weekday-'+str(day)).uncheck()
    expect(save).to_be_disabled()
    panel.locator('#next-traffic-weekday-4').check();expect(save).to_be_enabled()
    page.evaluate("fixture.rejectTimed=true");save.click();expect(feedback).to_contain_text('fixture write failed');expect(save).to_be_enabled()
    page.evaluate("fixture.rejectTimed=false");save.click();expect(feedback).to_have_text('Timed ceiling saved.');expect(save).to_be_disabled()
    assert page.evaluate("fixture.timed.enabled&&fixture.timed.startMinute===1320&&fixture.timed.endMinute===360&&fixture.timed.speedLimitKiB===128&&fixture.timed.weekdays.join(',')==='4'")
    assert page.evaluate("document.querySelector('#next-traffic-schedule').scrollWidth<=document.querySelector('#next-traffic-schedule').clientWidth+1")
    enable.uncheck();expect(save).to_be_enabled();save.click();expect(save).to_be_disabled();assert page.evaluate("!fixture.timed.enabled")
    print(f'PASS {interface} {width}x{height}: timed ceiling conditional controls, invalid interval/limit/weekdays, failed-save retry, exact draft, disable and no horizontal overflow')

if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            try:
                for interface in ['original','v2']:
                    for width,height in [(1440,900),(800,560)]:
                        page=browser.new_page(viewport={'width':width,'height':height});test(page,url,interface,width,height);page.close()
            finally:browser.close()
