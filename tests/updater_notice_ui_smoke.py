"""Exercise automatic and manual update consent in the real frontend with a Wails fixture."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


BRIDGE = r"""
localStorage.setItem('browser-offer-seen','1');
const flag=new URLSearchParams(location.search).get('mode');
window.fixture={
    checks:0, installs:0, closes:0, version:'v0.5.3', focusedChecks:[],
    installState:'blocked',
};
window.runtime={EventsOn:()=>{}};
const interval=window.setInterval.bind(window);
window.setInterval=(cb, delay, ...args)=>{
    if(delay===3600000){fixture.poll=cb;return 0}
    return interval(cb, delay, ...args)
};
window.go={main:{App:{
    State:async()=>({version:'0.5.2',installedUpdateNotifications:flag!=='portable',
        items:[],settings:{segments:4,concurrency:3,retries:2,downloadDirectory:'/downloads'}}),
    WindowIsMaximised:async()=>false,
    CheckUpdate:async()=>{
        fixture.checks++;
        fixture.focusedChecks.push(document.activeElement.id);
        if(flag==='offline')throw new Error('test network is offline');
        return { status:'available',message:'An update is available.',canInstall:true,version:fixture.version };
    },
    InstallUpdate:async()=>{
        fixture.installs++;
        if(fixture.installState==='blocked')return {status:'blocked',message:'Pause or finish active downloads before installing the update.'};
        return {status:'ready',message:'Verified. Restarting.'};
    },
    WindowClose:async()=>{fixture.closes++},
}}};
"""


def installed(page, base):
    page.goto(base)
    page.locator('#search').focus()
    card = page.get_by_role('region', name='Update v0.5.3 is available')
    expect(card).to_be_visible(timeout=5000)
    expect(page.locator('#search')).to_be_focused()
    assert page.evaluate('fixture.installs') == 0
    bounds = card.bounding_box()
    assert bounds and bounds['x'] + bounds['width'] <= 790 and bounds['y'] + bounds['height'] <= 500
    card.get_by_role('button', name='Not now').press('Enter')
    expect(card).not_to_be_visible()
    expect(page.locator('#search')).to_be_focused()
    assert page.evaluate('fixture.installs') == 0
    page.evaluate('fixture.poll()')
    expect(card).not_to_be_visible()
    assert page.evaluate('fixture.checks') == 2
    page.reload()
    page.wait_for_function('() => fixture.checks === 1')
    expect(card).not_to_be_visible()
    page.evaluate("fixture.version='v0.5.4';fixture.poll()")
    next_card = page.get_by_role('region', name='Update v0.5.4 is available')
    expect(next_card).to_be_visible()
    next_card.get_by_role('button', name='Update now').click()
    expect(next_card.get_by_text('Pause or finish active downloads before installing the update.')).to_be_visible()
    assert page.evaluate('[fixture.installs,fixture.closes]') == [1,0]
    page.evaluate("fixture.installState='ready'")
    next_card.get_by_role('button', name='Update now').click()
    page.wait_for_function('() => fixture.closes===1')
    assert page.evaluate('fixture.installs') == 2


def no_auto_and_manual(page, base):
    page.goto(base+'?mode=portable')
    page.wait_for_timeout(2000)
    assert page.evaluate('[fixture.checks,fixture.installs]') == [0,0]
    page.locator('[data-view="updates"]').click()
    page.get_by_role('button', name='Check for updates').click()
    installed_button=page.locator('#install-update')
    expect(installed_button).to_be_visible()
    assert page.evaluate('[fixture.checks,fixture.installs]') == [1,0]
    expect(page.locator('#update-notice')).not_to_be_visible()
    page.evaluate("fixture.installState='ready'")
    installed_button.click()
    page.wait_for_function('() => fixture.closes===1')


def offline(page, base):
    page.goto(base+'?mode=offline')
    page.wait_for_function('() => fixture.checks===1')
    assert page.evaluate('fixture.installs') == 0
    expect(page.locator('#update-notice')).not_to_be_visible()
    expect(page.locator('#toast')).not_to_be_visible()


def run(port):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get('CHROMIUM_EXECUTABLE'), args=['--no-sandbox'])
        base = f'http://127.0.0.1:{port}/'
        for case in (installed, no_auto_and_manual, offline):
            page = browser.new_page(viewport={'width':790,'height':500})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.add_init_script(BRIDGE)
            case(page, base)
            assert not errors, errors
            print('PASS:', case.__name__)
            page.close()
        browser.close()


if __name__ == '__main__':
    directory = Path(__file__).resolve().parents[1]/'frontend'/'dist'
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=directory)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            run(server.server_port)
        finally:
            server.shutdown()
