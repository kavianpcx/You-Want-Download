"""Renderer-only checks for shell refinements against the shipped frontend."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler

BASE=Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    url=f'http://127.0.0.1:{server.server_port}/?existing'
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1440,'height':900})
        page.add_init_script(BRIDGE+'''
window.go.main.App.InterfaceDesign=async()=>'v2';
window.go.main.App.ConfirmInterfaceDesignReady=async()=>{window.designReady=true};
''')
        page.goto(url)
        page.wait_for_function('window.designReady===true')
        for theme in ['classic','cinema','light','cute','matrix','black']:
            page.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
            for lang in ['en','fa']:
                page.evaluate('(lang)=>window.ywdSetLanguage(lang)',lang)
                for w,h in [(800,560),(1024,690),(1280,720),(1440,900),(1920,1080)]:
                    page.set_viewport_size({'width':w,'height':h})
                    assert page.evaluate('''() => {
                        const bounds = selector => document.querySelector(selector).getBoundingClientRect();
                        const title = bounds('.v2-window-identity'), search = bounds('.v2-search-trigger'), actions = bounds('.v2-window-actions');
                        const touches = (a,b) => Math.min(a.right,b.right)-Math.max(a.left,b.left) > 1;
                        return !touches(title,search) && !touches(search,actions) && [title,search,actions].every(r=>r.left>=-1 && r.right<=innerWidth+1);
                    }'''),(theme,lang,w)
                    assert page.locator('.window-app-icon.app-brand img').count()==1
                    assert page.locator('.window-app-icon.app-brand').evaluate("e => getComputedStyle(e,'::before').content==='none' && getComputedStyle(e,'::after').content==='none'")
                    assert page.locator('.v2-title-version').is_visible()==(w>=1280)
                    assert page.locator('.v2-rail-shell .nav-btn[aria-current=page]').count()==1
        page.set_viewport_size({'width':1440,'height':900})
        page.evaluate("window.ywdSetLanguage('en')")
        selected=page.locator('.v2-rail-shell .nav-btn[aria-current=page]')
        assert selected.evaluate("e=>getComputedStyle(e,'::before').content")=='""'
        other=page.locator('[data-view=updates]')
        other.hover()
        assert other.evaluate("e=>getComputedStyle(e,'::before').content")=='none'
        other.click()
        expect(other).to_have_attribute('aria-current','page')
        assert page.locator('.v2-rail-shell .nav-btn[aria-current=page]').count()==1
        page.keyboard.press('Control+k')
        expect(page.locator('#v2-command-palette')).to_be_visible()
        page.keyboard.press('Escape')
        expect(page.locator('#v2-command-palette')).to_be_hidden()
        page.close()
        browser.close()
        print('PASS: V2 shell geometry, icon layers, current navigation, keyboard: 60 language/theme/viewport combinations')
