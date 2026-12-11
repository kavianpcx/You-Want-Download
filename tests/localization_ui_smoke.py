"""Persian desktop text and LTR/data-preservation smoke test in Chromium."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def run(port):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_EXECUTABLE"),
                                     args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 960, "height": 650})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script(r"""
          window.fixtureItems=[
            {id:'one',fileName:'Settings',url:'https://example.net/signed.zip?sig=a+b%2B!',status:'paused',directory:'Downloads'},
            {id:'two',fileName:'Completed',url:'https://example.net/two.zip',status:'completed'}
          ];
          window.go={main:{App:{
            State:async()=>({version:'test',settings:{segments:4,downloadDirectory:'/downloads'},items:fixtureItems,
              queues:[{id:'one', name:'Downloads', concurrency:2}]}),
            WindowIsMaximised:async()=>false,
            TakeBrowserLinks:async()=>[],
            ParsePastedLinks:async()=>[],
            Clipboard:async()=>'',
          }}};
        """)
        page.goto(f"http://127.0.0.1:{port}/")
        original = page.locator('.rail').bounding_box()['x']
        expect(page.locator('#page-title')).to_have_text('All downloads')
        expect(page.locator('.file-text strong').first).to_have_text('Settings')
        page.evaluate("window.ywdSetLanguage('fa')")
        expect(page.locator('html')).to_have_attribute('lang','fa')
        expect(page.locator('#page-title')).to_have_text('همهٔ دانلودها')
        expect(page.locator('.download-row .status-chip').first).to_have_text('متوقف‌شده')
        expect(page.locator('.file-text strong').first).to_have_text('Settings')
        expect(page.locator('#summary')).to_contain_text('۲ دانلود')
        assert page.locator('.rail').bounding_box()['x']==original
        assert page.evaluate("getComputedStyle(document.documentElement).direction")=='ltr'
        # Source select values and URLs stay stable, even while displayed choices are translated.
        filter_control=page.locator('#file-type-control .select-trigger')
        expect(filter_control).to_have_attribute('aria-label','نوع فایل')
        expect(filter_control).to_contain_text('همهٔ نوع‌ها')
        filter_control.click()
        page.get_by_role('option', name='فایل‌های فشرده').click()
        assert page.locator('#file-type-filter').input_value()=='archives'
        filter_control.click()
        page.get_by_role('option', name='همهٔ نوع‌ها').click()
        page.locator('.file-text strong').first.click()
        expect(page.locator('#details-title')).to_have_text('Settings')
        expect(page.locator('#detail-url')).to_have_text('https://example.net/signed.zip?sig=a+b%2B!')
        expect(page.locator('#detail-path')).to_have_text('Downloads')
        page.locator('#detail-properties').click()
        expect(page.locator('#properties-title')).to_have_text('مشخصات دانلود')
        assert page.locator('#properties-name').input_value()=='Settings'
        page.locator('#properties-close').click()
        # A late-created queue dialog and queue with a name matching an English label.
        page.locator('#open-named-queues').click()
        expect(page.locator('#queues-heading')).to_have_text('صف‌ها')
        expect(page.locator('.scheduler-queue-name')).to_have_text('Downloads')
        expect(page.locator('#queue-selected-name')).to_have_text('Downloads')
        expect(page.locator('#queue-tab-schedule')).to_have_text('زمان‌بندی')
        page.locator('[data-queue-dismiss]').click()
        # A route change creates new text, without reverting the active language.
        page.locator('.nav-btn[data-view=settings]').click()
        expect(page.locator('h1:visible')).to_have_text('تنظیمات')
        expect(page.locator('#appearance-heading')).to_have_text('ظاهر')
        expect(page.locator('#appearance-language legend')).to_have_text('زبان برنامه')
        expect(page.locator('#appearance-language span[lang=en]')).to_have_text('English')
        page.evaluate("window.ywdSetLanguage('en')")
        expect(page.locator('html')).to_have_attribute('lang','en')
        expect(page.locator('h1:visible')).to_have_text('Settings')
        expect(page.locator('#appearance-heading')).to_have_text('Appearance')
        page.locator('.nav-btn[data-view=all]').click()
        expect(filter_control).to_contain_text('All types')
        expect(page.locator('.download-row .status-chip').first).to_have_text('Paused')
        expect(page.locator('.file-text strong').first).to_have_text('Settings')
        assert not errors, errors
        print("PASS: Persian interface, late-render content, unchanged LTR, custom options, raw names, paths, exact URL, reversible English.")


if __name__ == "__main__":
    directory = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=directory)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(server.server_port)
        finally:
            server.shutdown()
