"""Renderer interaction regressions for the separately versioned settings refinement."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright
from design_v2_settings_smoke import Handler, shell, select_native_language_control

def run(base):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get('CHROMIUM_EXECUTABLE'), args=['--no-sandbox'])
        original=shell(base,browser,False)
        save=original.locator('#settings-form button[type=submit]')
        expect(save).to_be_disabled()
        original.locator('#settings-autopaste').uncheck()
        expect(save).to_be_enabled()
        original.locator('#settings-autopaste').check()
        expect(save).to_be_disabled()
        original.locator('[data-view="updates"]').first.click()
        expect(original.locator('.v2-update-design')).to_have_count(0)
        original.close()

        page=shell(base,browser,True)
        page.get_by_role('tab',name='Appearance').click()
        keep=page.get_by_role('button',name='Keep',exact=True)
        revert=page.get_by_role('button',name='Revert',exact=True)
        expect(keep).to_be_hidden()
        expect(revert).to_be_hidden()
        page.locator('input[name=app-theme][value=matrix]').check()
        expect(keep).to_be_visible()
        expect(page.locator('.appearance-choice:has([value=matrix]) .theme-preview-marker')).to_be_visible()
        expect(page.locator('.appearance-choice:has([value=classic]) .theme-committed-marker')).to_be_visible()
        expect(page.locator('#settings-saved-hint')).to_have_text('Theme preview not saved.')
        page.get_by_role('tab',name='General').click()
        page.locator('#settings-autopaste').uncheck()
        page.wait_for_function("()=>fixture.calls.some(([op,s])=>op==='save-settings'&&s.autoPaste===false)")
        expect(page.locator('html')).to_have_attribute('data-theme','matrix')
        assert page.evaluate("JSON.parse(localStorage.getItem('ywd.appearance.v1')||'{}').theme||'classic'")=='classic'
        select_native_language_control(page,'fa')
        expect(page.locator('html')).to_have_attribute('lang','fa')
        page.wait_for_function("()=>JSON.parse(localStorage.getItem('ywd.appearance.v1')||'{}').language==='fa'")
        assert page.evaluate("JSON.parse(localStorage.getItem('ywd.appearance.v1')).theme")=='classic'
        page.locator('[data-settings-tab=appearance]').click()
        page.locator('.v2-switch-actions button').first.click()
        expect(page.locator('html[data-theme=matrix]')).to_have_count(0)
        expect(page.locator('html')).to_have_attribute('lang','fa')
        expect(page.locator('.v2-switch-actions')).to_be_hidden()
        page.locator('[data-settings-tab=general]').click()
        select_native_language_control(page,'en')
        page.get_by_role('tab',name='Network').click()
        proxy=page.locator('#v2-proxy-draft')
        apply=page.get_by_role('button',name='Apply proxy',exact=True)
        expect(apply).to_be_disabled()
        proxy.fill('https://localhost:1151')
        expect(apply).to_be_enabled()
        expect(page.locator('#v2-proxy-state')).to_have_text('Proxy changes not applied.')
        proxy.fill('')
        expect(apply).to_be_disabled()
        expect(page.locator('#v2-proxy-state')).to_contain_text('System default')
        search=page.get_by_role('searchbox',name='Search settings')
        search.fill('clipboard')
        expect(page.locator('[data-setting-group=general] .v2-setting-result-label')).to_be_visible()
        expect(page.locator('[data-setting-group=proxy]')).to_be_hidden()
        expect(page.locator('.setting-tabs [aria-selected=true]')).to_have_count(0)
        search.fill('xxxxx no such setting')
        expect(page.get_by_text('No settings found')).to_be_visible()
        page.get_by_role('button',name='Clear search',exact=True).click()
        expect(proxy).to_be_visible()
        expect(proxy).to_have_attribute('placeholder','Example: socks5://127.0.0.1:1080')
        assert proxy.input_value()==''
        expect(page.locator('#v2-proxy-state')).to_contain_text('No custom proxy.')
        for width,height,minimum in ((1440,900,320),(800,560,245)):
            page.set_viewport_size({'width':width,'height':height})
            metrics=page.locator('.v2-network-proxy-row').evaluate("""row=>{
              const a=row.querySelector('#v2-proxy-draft'),b=a.nextElementSibling,
                test=document.getElementById('test-proxy-connection'),r=row.getBoundingClientRect();
              const ap=a.getBoundingClientRect(),bp=b.getBoundingClientRect(),tp=test.getBoundingClientRect();
              return {width:ap.width, fits:ap.left>=r.left-1&&bp.right<=r.right+1&&bp.left>=ap.right-1&&tp.right<=r.right+1, screen:document.getElementById('settings-form').scrollWidth<=document.getElementById('settings-form').clientWidth+1};
            }""")
            print('proxy width',width,metrics)
            assert metrics['width']>=minimum and metrics['fits'] and metrics['screen'],(width,metrics)
        page.close()
        browser.close()

if __name__=='__main__':
    directory=Path(__file__).resolve().parents[1]/'frontend'/'dist'
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(directory)))
    worker=Thread(target=server.serve_forever,daemon=True);worker.start()
    try:
        run(f'http://127.0.0.1:{server.server_port}/')
        print('PASS: no-op save, update promotion removal, independent appearance preview, proxy draft and settings search')
    finally:
        server.shutdown();server.server_close()
