"""Focused behavioral checks for the grouped Settings and V2 queue workspace."""
from functools import partial
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer
import os

from playwright.sync_api import sync_playwright, expect
from design_v2_dialogs import fixture
from design_v2_settings_smoke import Handler, shell


def run(base):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get('CHROMIUM_EXECUTABLE'), args=['--no-sandbox'])
        settings = shell(base, browser, True)
        for width, height in ((800, 560), (1024, 690), (1280, 800), (1440, 900)):
            settings.set_viewport_size(dict(width=width, height=height))
            for section in ('General', 'Appearance', 'Downloads', 'Files', 'Network'):
                settings.get_by_role('tab', name=section, exact=True).click()
                expect(settings.locator('.v2-settings-section-title')).to_have_text(section)
                scroll = settings.locator('#settings-scroll')
                assert scroll.evaluate('el=>el.scrollWidth<=el.clientWidth+1'), (section, width)
                if section == 'Appearance':
                    scroll.evaluate('el=>el.scrollTop=el.scrollHeight')
                    expect(settings.get_by_role('button', name='Keep', exact=True)).to_be_in_viewport()
        settings.get_by_role('tab', name='General', exact=True).click()
        expect(settings.get_by_role('region', name='Startup & behavior')).to_be_visible()
        settings.get_by_role('searchbox', name='Search settings').fill('proxy connection')
        expect(settings.get_by_role('region', name='Proxy connection')).to_be_visible()
        expect(settings.get_by_role('region', name='Startup & behavior')).to_be_hidden()
        settings.get_by_role('searchbox', name='Search settings').fill('')
        expect(settings.get_by_role('region', name='Startup & behavior')).to_be_visible()
        settings.close()
        queue = browser.new_page(viewport=dict(width=800, height=560))
        queue.add_init_script(fixture)
        queue.goto(base)
        queue.locator('#open-named-queues').click()
        expect(queue.locator('#queues-dialog[open]')).to_be_visible()
        assert queue.locator('#queue-list').bounding_box()['height']<=70
        expect(queue.locator('#queue-schedule-panel #queue-schedule-actions')).to_have_count(1)
        assert queue.locator('#queue-footer').bounding_box()['height']<=52
        queue.locator('#queue-list li').first.locator('summary').press('ArrowDown')
        expect(queue.locator('#queue-list li').first.get_by_role('button', name='Rename queue: Night transfers')).to_be_focused()
        menu = queue.locator('.v2-queue-overflow[open] .v2-queue-overflow-pop')
        assert menu.evaluate('el=>{const r=el.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight}')
        queue.keyboard.press('Escape')
        expect(queue.locator('.v2-queue-overflow[open]')).to_have_count(0)
        expect(queue.locator('#queue-list li').first.locator('summary')).to_be_focused()
        queue.locator('#queue-tab-files').click()
        expect(queue.locator('#queue-files-panel')).to_be_visible()
        expect(queue.locator('#queue-files-panel .queue-limit-control')).to_have_count(0)
        expect(queue.locator('#queue-schedule-panel .queue-limit-control')).to_have_count(1)
        assert queue.locator('.queue-table-scroll').evaluate('el=>el.scrollWidth<=el.clientWidth+1')
        for index in (0,1,2):
            expect(queue.locator('#queue-jobs tr').nth(index)).to_be_in_viewport(ratio=.9)

        queue.locator('#queue-tab-schedule').click()
        expect(queue.locator('#queue-schedule-panel')).to_be_visible()
        for width, height in ((1024,690),(1280,720),(1440,900),(800,560)):
            queue.set_viewport_size(dict(width=width,height=height))
            expect(queue.locator('#queue-schedule-panel #queue-schedule-actions')).to_have_count(1)
            expect(queue.locator('#queue-tab-schedule')).to_have_attribute('aria-selected','true')
        browser.close()


if __name__ == '__main__':
    source = Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=source)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(f'http://127.0.0.1:{server.server_port}/')
            print('PASS: focused Settings and Queue component checks')
        finally:
            server.shutdown()
