"""Renderer verification of Browser Integration diagnostic disclosure and targeted theme polish.
Native Windows screenshots/real handshake still require exact packaged CI.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
import tempfile
import json
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2

ROOT = Path(os.environ.get('YWD_NEXT_TEST_ROOT', Path(__file__).resolve().parents[1]))
CAP = Path(os.environ.get('YWD_NEXT_SCREENSHOTS') or tempfile.mkdtemp(prefix='v061-browser-polish-'))
CAP.mkdir(parents=True, exist_ok=True)
BASELINE = os.environ.get('YWD_CAPTURE_BASELINE') == '1'

def check_browser(page, design, theme, width, height):
    dialog = page.locator('.browser-setup-dialog')
    page.set_viewport_size({'width': width, 'height': height})
    page.evaluate('(theme)=>document.documentElement.dataset.theme=theme', theme)
    page.wait_for_timeout(200)
    status = dialog.locator('#browser-setup-status')
    expect(status).to_have_text('Setup required.')
    trigger = dialog.locator('.select-trigger[data-browser-brand=edge]')
    expect(trigger).to_be_visible()
    assert 'edge.png' in trigger.evaluate("e=>getComputedStyle(e,'::before').backgroundImage")
    refresh = dialog.locator('#browser-setup-refresh')
    setup = dialog.get_by_role('button', name='Set up extension', exact=True)
    expect(setup).to_be_enabled()
    a, b = trigger.bounding_box(), refresh.bounding_box()
    primary = setup.bounding_box()
    dialog_box = dialog.bounding_box()
    assert primary['y'] + primary['height'] <= height + 1 and dialog_box['y'] >= -1
    assert abs((a['y'] + a['height']) - (b['y'] + b['height'])) < 2, (design, theme, a, b)
    if not BASELINE:
        if design == 'v2':
            assert abs(a['height'] - b['height']) < 1 and 39 <= a['height'] <= 41, (a, b)
        details = dialog.locator('.browser-setup-stage-details')
        expect(details).not_to_have_attribute('open', '')
        expect(dialog.locator('#browser-stage-connection')).to_be_hidden()
        assert dialog.locator('.primary-btn:visible').count() == 1
    shadow = dialog.evaluate("d=>({s:getComputedStyle(d).boxShadow,b:getComputedStyle(d,'::backdrop').backgroundColor})")
    if not BASELINE and theme == 'light':
        assert '0px 8px 24px' in shadow['s'] and '0px 2px 6px' in shadow['s'], shadow
        assert shadow['b'] == 'rgba(24, 37, 60, 0.16)', shadow
    page.screenshot(path=CAP/f'{design}-{theme}-{width}-default.png')
    if not BASELINE:
        summary=details.locator('summary')
        summary.focus();page.keyboard.press('Enter')
        expect(dialog.locator('#browser-stage-connection')).to_be_visible()
        expect(dialog.locator('#browser-stage-recognition')).to_have_text('Recognized')
        expect(dialog.locator('#browser-stage-installation')).to_have_text('Detected')
        expect(dialog.locator('#browser-stage-extension')).to_have_text('Guided setup available')
        expect(dialog.locator('#browser-stage-connection')).to_have_text('Not verified')
        expect(status).to_have_text('Setup required.')
        page.screenshot(path=CAP/f'{design}-{theme}-{width}-details.png')
        page.keyboard.press('Enter');expect(dialog.locator('#browser-stage-connection')).to_be_hidden()
    return {'design':design,'theme':theme,'viewport':[width,height],'selectorHeight':a['height'],'refreshHeight':b['height'],'shadow':shadow}

results=[]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        for design in ['original','v2']:
            page=browser.new_page(viewport={'width':1440,'height':900})
            page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};window.go.main.App.BrowserSetupChoices=async()=>[{{id:'edge',name:'Microsoft Edge',installed:true,installMode:'guided-local'}}];")
            page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
            expect(page.locator('[data-id=older]')).to_be_visible()
            page.locator('[data-view=settings]').click();page.get_by_role('button',name='Set up in browser').click()
            expect(page.locator('#browser-setup-status')).to_have_text('Setup required.')
            for theme in ['classic','cinema','light','cute','matrix','black']:
                for width,height in [(1440,900),(800,560)]:
                    results.append(check_browser(page,design,theme,width,height))
            # Language choice uses existing translation dictionary. Verify the
            # disclosure stays keyboard reachable in actual translated UI.
            if not BASELINE:
                for language,text in [('fa','جزئیات'),('ar','التفاصيل')]:
                    page.evaluate('(l)=>window.ywdSetLanguage(l)',language)
                    expect(page.locator('.browser-setup-stage-details>summary')).to_have_text(text)
                page.evaluate("window.ywdSetLanguage('en')")
            page.close()
        browser.close()
(CAP/'results.json').write_text(json.dumps(results,indent=2))
print('PASS',len(results),'interface/theme/viewport browser dialog cases (renderer fixture only).')
