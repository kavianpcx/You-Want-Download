"""Renderer accessibility regression: compact V2 icon labels survive actual tooltip hover."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
ROOT=Path(__file__).resolve().parents[1]
LABELS={'en':{'collections':'Collections'},'fa':{'collections':'مجموعه‌ها'},'ar':{'collections':'المجموعات'}}
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        for lang,names in LABELS.items():
            page=browser.new_page(viewport={'width':800,'height':560},reduced_motion='reduce')
            page.add_init_script(BRIDGE+NEXT_BRIDGE+"\nwindow.go.main.App.InterfaceDesign=async()=>'v2';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{};")
            page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
            expect(page.locator('[data-id=older]')).to_be_visible()
            page.evaluate('(lang)=>window.ywdSetLanguage(lang)',lang)
            expect(page.locator('[data-view=media]')).to_have_count(0)
            for dest,label in names.items():
                control=page.locator(f'[data-view="{dest}"]')
                expect(control).to_be_visible()
                assert control.locator('span').evaluate("el=>getComputedStyle(el).display==='none'"), 'Not compact icon-only mode'
                expect(control).to_have_accessible_name(label)
                control.hover()
                expect(control).to_have_attribute('data-v2-native-title',label)
                expect(page.locator('#v2-shell-tooltip')).to_be_visible()
                expect(control).to_have_accessible_name(label)
                page.get_by_role('button',name=label,exact=True).click()
                expect(page.locator('#next-heading')).to_have_text(label)
                assert not page.evaluate("fixture.calls.some(c=>['remove','confirmed-media'].includes(c[0]))")
            page.close()
        browser.close()
print('PASS: V2 compact accessible icon names survive native title removal, localized tooltip and navigation in EN/FA/AR')
