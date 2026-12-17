"""Integrated shell/RTL smoke against the actual shipped frontend, with a stubbed native bridge."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler

BASE=Path(__file__).resolve().parents[1]
LANGS=['en','fa','es','tr','ar','fr','de','ja','ko','zh-Hans']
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
        page.wait_for_function('() => window.designReady===true')
        expect(page.get_by_role('menubar')).to_have_count(0)
        expect(page.locator('.v2-window-identity .window-app-icon')).to_have_count(1)
        page.locator('.v2-window-actions .v2-overflow').hover()
        expect(page.locator('#v2-shell-tooltip')).to_have_text('App menu')
        expect(page.locator('#v2-shell-tooltip')).to_be_visible()
        page.keyboard.press('Escape')
        expect(page.locator('#v2-shell-tooltip')).to_be_hidden()
        page.evaluate("window.ywdSetLanguage('fa')")
        page.locator('.v2-window-actions .v2-overflow').hover()
        expect(page.locator('#v2-shell-tooltip')).to_have_text('منوی برنامه')
        expect(page.locator('#v2-shell-tooltip')).to_be_visible()
        page.mouse.move(400,200)
        page.evaluate("window.ywdSetLanguage('en')")
        page.keyboard.press('Control+k')
        palette=page.locator('#v2-command-palette')
        expect(palette).to_be_visible()
        assert palette.locator('[role=option]').count()>=16
        palette.locator('input').fill('Open downloads folder')
        palette.get_by_role('option',name='Open downloads folder Tasks',exact=True).click()
        expect(palette).not_to_be_visible()
        page.keyboard.press('Control+k')
        palette.locator('input').fill('http://127.0.0.1:8000/archive.part01.rar')
        palette.locator('input').press('Enter')
        expect(page.locator('#add-url')).to_have_value('http://127.0.0.1:8000/archive.part01.rar')
        page.keyboard.press('Escape')
        none=[]
        for lang in LANGS:
            page.evaluate('(lang)=>window.ywdSetLanguage(lang)',lang)
            for w,h in [(800,560),(1024,690),(1440,900)]:
                page.set_viewport_size({'width':w,'height':h})
                assert page.locator('html').get_attribute('dir')==('rtl' if lang in ('fa','ar') else 'ltr'), (lang,w)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'), (lang,w)
                assert page.locator('.window-chrome').evaluate('e=>e.scrollWidth<=e.clientWidth+1'), (lang,w)
                expect(page.locator('.v2-title-search')).to_be_visible()
        for theme in ['classic','cinema','light','cute','matrix','black']:
            page.evaluate('(t)=>{document.documentElement.dataset.theme=t}',theme)
            assert page.locator('html').evaluate("e=>!!getComputedStyle(e).getPropertyValue('--v2-action').trim()")
        print('PASS: V2 commands/link entry, all 10 languages and RTL at 800/1024/1440, six theme tokens')
        browser.close()
