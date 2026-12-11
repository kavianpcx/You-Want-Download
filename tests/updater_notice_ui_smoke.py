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
    installState:'blocked', releaseOpens:0, nativeOffers:0,
};
const handlers = {};
window.runtime={EventsOn:(name, fn)=>{handlers[name]=fn}};
fixture.progress=(phase,downloaded,total)=>handlers['update:progress']?.({phase,downloaded,total});
const interval=window.setInterval.bind(window);
window.setInterval=(cb, delay, ...args)=>{
    if(delay===3600000){fixture.poll=cb;return 0}
    return interval(cb, delay, ...args)
};
window.go={main:{App:{
    State:async()=>({version:'0.5.2',installedUpdateNotifications:true,
        items:[],settings:{segments:4,concurrency:3,retries:2,downloadDirectory:'/downloads'}}),
    WindowIsMaximised:async()=>false,
    CheckUpdate:async()=>{
        fixture.checks++;
        fixture.focusedChecks.push(document.activeElement.id);
        if(flag==='burst')await new Promise(resolve=>{fixture.finishCheck=resolve});
        if(flag==='offline')throw new Error('test network is offline');
        return { status:'available',message:'An update is available.',canInstall:flag!=='manual',version:fixture.version };
    },
    InstallUpdate:async()=>{
        fixture.installs++;
        if(fixture.installState==='holding')return new Promise(resolve=>{fixture.finish=resolve});
        if(fixture.installState==='blocked')return {status:'blocked',message:'Pause or finish active downloads before installing the update.'};
        return {status:'ready',message:'Verified. Restarting.'};
    },
    NotifyBackgroundUpdate:async()=>{fixture.nativeOffers++; if(flag==='blocked-shell')throw new Error('test shell unavailable')},
    WindowClose:async()=>{fixture.closes++},
    OpenReleases:async()=>{fixture.releaseOpens++},
}}};
"""


def installed(page, base):
    page.goto(base)
    page.locator('#search').focus()
    card = page.get_by_role('region', name='Update v0.5.3 is available')
    expect(card).to_be_visible(timeout=5000)
    expect(page.locator('#search')).to_be_focused()
    assert page.evaluate('[fixture.nativeOffers,fixture.installs]') == [1,0]
    bounds = card.bounding_box()
    assert bounds and bounds['x'] + bounds['width'] <= 790 and bounds['y'] + bounds['height'] <= 500
    card.get_by_role('button', name='Not now').press('Enter')
    expect(card).not_to_be_visible()
    expect(page.locator('#search')).to_be_focused()
    assert page.evaluate('fixture.installs') == 0
    page.evaluate('fixture.poll()')
    expect(card).not_to_be_visible()
    assert page.evaluate('[fixture.checks,fixture.nativeOffers]') == [2,1]
    page.reload()
    page.wait_for_function('() => fixture.checks === 1')
    expect(card).to_be_visible()
    card.get_by_role('button', name='Not now').click()
    page.evaluate("fixture.version='v0.5.4';fixture.poll()")
    next_card = page.get_by_role('region', name='Update v0.5.4 is available')
    expect(next_card).to_be_visible()
    next_card.get_by_role('button', name='Update now').click()
    expect(next_card.get_by_text('Pause or finish active downloads before installing the update.')).to_be_visible()
    assert page.evaluate('[fixture.installs,fixture.closes]') == [1,0]
    page.evaluate("fixture.installState='holding'")
    next_card.get_by_role('button', name='Update now').click()
    meter=next_card.get_by_role('progressbar')
    expect(meter).to_be_visible()
    assert meter.evaluate("e=>e.position") == -1
    page.evaluate("fixture.progress('downloading',31,100)")
    expect(next_card.get_by_text('Downloading update · 31%')).to_be_visible()
    expect(meter).to_have_js_property('value',31)
    page.evaluate("fixture.progress('verifying',100,100)")
    expect(next_card.get_by_text('Download complete. Verifying package…')).to_be_visible()
    assert page.evaluate('fixture.closes') == 0
    page.evaluate("fixture.finish({status:'ready',message:'Verified. Restarting.'})")
    page.wait_for_function('() => fixture.closes===1')
    assert page.evaluate('fixture.installs') == 2


def portable_and_manual_check(page, base):
    page.goto(base+'?mode=portable')
    card=page.get_by_role('region', name='Update v0.5.3 is available')
    expect(card).to_be_visible(timeout=5000)
    assert page.evaluate('[fixture.checks,fixture.installs]') == [1,0]
    card.get_by_role('button', name='Not now').click()
    page.locator('[data-view="updates"]').click()
    page.get_by_role('button', name='Check for updates').click()
    installed_button=page.locator('#install-update')
    expect(installed_button).to_be_visible()
    assert page.evaluate('[fixture.checks,fixture.installs,fixture.nativeOffers]') == [2,0,1]
    expect(page.locator('#update-notice')).not_to_be_visible()
    page.evaluate("fixture.installState='ready'")
    installed_button.click()
    page.wait_for_function('() => fixture.closes===1')


def release_page_only(page, base):
    page.goto(base+'?mode=manual')
    card=page.get_by_role('region',name='Update v0.5.3 is available')
    card.get_by_role('button',name='Open releases').click()
    expect(card).not_to_be_visible()
    assert page.evaluate('[fixture.releaseOpens,fixture.installs]') == [1,0]


def blocked_shell(page, base):
    page.goto(base+'?mode=blocked-shell')
    card=page.get_by_role('region',name='Update v0.5.3 is available')
    expect(card).to_be_visible(timeout=5000)
    assert page.evaluate('[fixture.nativeOffers,fixture.installs,fixture.closes]') == [1,0,0]
    assert page.locator('[data-view="updates"]').get_attribute('aria-current') != 'page'
    card.get_by_role('button',name='Not now').click()
    expect(card).not_to_be_visible()


def fast_clicks(page, base):
    page.goto(base+'?mode=burst')
    page.locator('[data-view="updates"]').click()
    check = page.get_by_role('button', name='Check for updates')
    check.click()
    expect(check).to_be_disabled()
    page.evaluate("""() => {
      const check=document.getElementById('check-update');
      for(let i=0;i<60;i++) check.dispatchEvent(new MouseEvent('click',{bubbles:true}));
      fixture.poll();
    }""")
    assert page.evaluate('[fixture.checks,fixture.installs]') == [1,0]
    page.evaluate('fixture.finishCheck()')
    expect(check).to_be_enabled()
    expect(page.locator('#install-update')).to_be_visible()
    assert page.evaluate('[fixture.checks,fixture.installs]') == [1,0]


def offline(page, base):
    page.goto(base+'?mode=offline')
    page.wait_for_function('() => fixture.checks===1')
    assert page.evaluate('fixture.installs') == 0
    expect(page.locator('#update-notice')).not_to_be_visible()
    expect(page.locator('#toast')).not_to_be_visible()
    page.locator('[data-view="updates"]').click()
    expect(page.locator('#update-status')).to_have_text('Could not check for updates. Try again.')


def themed_notice_stack(page, base):
    page.add_init_script("""localStorage.setItem('ywd.appearance.v1',
        JSON.stringify({theme:'cute',language:'en'}));""")
    page.goto(base)
    page.locator('#search').focus()
    card = page.get_by_role('region', name='Update v0.5.3 is available')
    expect(card).to_be_visible(timeout=5000)
    # The update prompt cannot steal focus, even when a short notice also shows.
    page.evaluate("report('Settings saved.', 'success')")
    toast = page.locator('#toast')
    expect(toast).to_be_visible()
    expect(toast.locator('#toast-icon')).to_have_attribute('href','#i-check')
    expect(page.locator('#toast-status')).to_have_text('Settings saved.')
    assert card.bounding_box()['y']+card.bounding_box()['height'] < toast.bounding_box()['y']
    expect(page.locator('#search')).to_be_focused()
    assert card.evaluate("e=>getComputedStyle(e).borderInlineStartColor") == 'rgb(255, 146, 197)'
    assert toast.evaluate("e=>getComputedStyle(e).backgroundColor") == 'rgb(56, 27, 49)'
    assert toast.evaluate("e=>getComputedStyle(e).pointerEvents") == 'none'
    assert card.evaluate("e=>getComputedStyle(e).pointerEvents") == 'auto'
    expect(toast).not_to_be_visible(timeout=3400)
    expect(card).to_be_visible()
    page.locator('[data-view="settings"]').click()
    accents=set()
    for theme in ['classic','cinema','light','cute','matrix','black']:
        page.locator(f'input[name=app-theme][value={theme}]').check()
        accents.add(card.evaluate("e=>getComputedStyle(e).borderInlineStartColor"))
        # Theme settings use the actual preview controller; notifications remain in the viewport.
        assert card.bounding_box()['x'] >= 0
    assert len(accents)==6, accents
    card.get_by_role('button',name='Not now').press('Enter')
    expect(card).not_to_be_visible()


def run(port):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get('CHROMIUM_EXECUTABLE'), args=['--no-sandbox'])
        base = f'http://127.0.0.1:{port}/'
        for case in (installed, portable_and_manual_check, release_page_only, blocked_shell, fast_clicks, offline, themed_notice_stack):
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
