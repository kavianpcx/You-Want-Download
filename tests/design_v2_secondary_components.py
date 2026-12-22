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
                    keep=settings.get_by_role('button', name='Keep', exact=True)
                    revert=settings.get_by_role('button', name='Revert', exact=True)
                    expect(keep).to_be_hidden()
                    expect(revert).to_be_hidden()
                    settings.locator('input[name="app-theme"][value="light"]').check()
                    scroll.evaluate('el=>el.scrollTop=el.scrollHeight')
                    expect(keep).to_be_in_viewport()
                    expect(revert).to_be_in_viewport()
                    revert.click()
                    expect(keep).to_be_hidden()
        settings.get_by_role('tab', name='General', exact=True).click()
        expect(settings.get_by_role('region', name='Startup & behavior')).to_be_visible()
        settings.get_by_role('searchbox', name='Search settings').fill('proxy connection')
        expect(settings.get_by_role('region', name='Proxy connection')).to_be_visible()
        expect(settings.get_by_role('region', name='Startup & behavior')).to_be_hidden()
        settings.get_by_role('searchbox', name='Search settings').fill('')
        expect(settings.get_by_role('region', name='Startup & behavior')).to_be_visible()
        settings.close()
        for v2 in (False, True):
            page = shell(base, browser, v2)
            page.evaluate("""() => {
                window.proxyCalls = [];
                window.go.main.App.TestProxyConnection = async address => {
                    window.proxyCalls.push(address);
                    return address.endsWith('1080') ? 'success' : 'timeout';
                };
            }""")
            page.get_by_role('tab', name='Network', exact=True).click() if v2 else page.locator('[data-settings-tab=proxy]').click()
            ip = page.locator('#v2-proxy-draft' if v2 else '#settings-proxy')
            result = page.locator('#proxy-test-result')
            for port, message in ((1080, 'This proxy reached github.com. Nothing was saved.'), (1081, 'The test timed out. Check the proxy address and try again.')):
                ip.fill(f'socks5://127.0.0.1:{port}')
                page.get_by_role('button', name='Test connection', exact=True).click()
                expect(result).to_have_text(message)
            assert page.evaluate('window.proxyCalls') == ['socks5://127.0.0.1:1080', 'socks5://127.0.0.1:1081']
            page.close()
        queue = browser.new_page(viewport=dict(width=800, height=560))
        queue.add_init_script(fixture + '''
          test.items.push(...Array.from({length:3},(_,index)=>({...test.items[0],
            id:'queue-fixture-'+index,
            fileName:index===0?'Very long localized release name — نسخهٔ فارسی و English — 週次バックアップ distribution package.part05.zip':'Additional package part '+(index+4)+'.zip',
            queueId:'q',queuePosition:index+4,queueHeld:true,status:'held'
          })));
        ''')
        queue.goto(base)
        queue.locator('#open-named-queues').click()
        queue.locator(".queue-overview-card-open").first.click()
        expect(queue.locator('#queues-dialog[open]')).to_be_visible()
        expect(queue.locator('#queue-list')).to_be_hidden()
        expect(queue.locator('#queue-schedule-panel #queue-schedule-actions')).to_have_count(1)
        expect(queue.locator('#queue-footer')).to_be_hidden()
        queue.locator('#v2-selected-queue-menu summary').press('ArrowDown')
        expect(queue.get_by_role('button', name='Rename queue: Night transfers')).to_be_focused()
        menu = queue.locator('.v2-queue-overflow[open] .v2-queue-overflow-pop')
        assert menu.evaluate('el=>{const r=el.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight}')
        queue.keyboard.press('Escape')
        expect(queue.locator('.v2-queue-overflow[open]')).to_have_count(0)
        expect(queue.locator('#v2-selected-queue-menu summary')).to_be_focused()
        queue.locator('#queue-tab-files').click()
        expect(queue.locator('#queue-files-panel')).to_be_visible()
        expect(queue.locator('#queue-files-panel .queue-limit-control')).to_have_count(0)
        expect(queue.locator('#queue-schedule-panel .queue-limit-control')).to_have_count(1)
        assert queue.locator('.queue-table-scroll').evaluate('el=>el.scrollWidth<=el.clientWidth+1')
        scroll = queue.locator('.queue-table-scroll')
        assert scroll.evaluate('''clip => {
          const a=clip.getBoundingClientRect(), footer=document.querySelector('.v2-global-status').getBoundingClientRect();
          return [...clip.querySelectorAll('#queue-jobs tr')].filter(row=>{
           const r=row.getBoundingClientRect();
           return r.height>=52&&r.height<=60&&r.top>=a.top&&r.bottom<=Math.min(a.bottom,footer.top);
          }).length>=5;
        }'''), 'Expected five full queue rows before scrolling at 800×560'
        long_name = queue.locator('[data-queue-member="queue-fixture-0"] .v2-queue-member-label > span')
        full_name = 'Very long localized release name — نسخهٔ فارسی و English — 週次バックアップ distribution package.part05.zip'
        expect(long_name).to_have_attribute('title', full_name)
        expect(long_name).to_have_text(full_name)
        row_actions = queue.locator('[data-queue-member="queue-fixture-0"] .queue-member-actions')
        expect(row_actions.get_by_role('button')).to_have_count(3)
        table = queue.get_by_role('table', name='Downloads in selected queue')
        for width, height in ((1100,680),(1280,720),(1440,900),(800,560)):
            queue.set_viewport_size(dict(width=width,height=height))
            expect(table.get_by_role('columnheader')).to_have_count(4)
            expect(table.get_by_role('columnheader', name='Time left')).not_to_be_visible()
            assert scroll.evaluate('el=>el.scrollWidth<=el.clientWidth+1'), width
            expect(queue.locator('#queue-tab-files')).to_have_attribute('aria-selected','true')
            schedule = queue.locator('#queue-schedule-panel')
            if width >= 1100:
                expect(schedule).to_be_visible()
                assert queue.locator('#queue-files-panel').evaluate('''files => {
                    const table = files.getBoundingClientRect();
                    const side = document.querySelector('#queue-schedule-panel').getBoundingClientRect();
                    const toolbar = document.querySelector('.v2-queue-files-toolbar').getBoundingClientRect();
                    return table.right <= side.left && toolbar.bottom <= table.top + 1;
                }'''), width
            else:
                expect(schedule).to_be_hidden()
                expect(queue.locator('#queue-tab-files')).to_be_visible()
        scroll.evaluate('el=>el.scrollTop=el.scrollHeight')
        expect(queue.locator('#queue-jobs tr').last).to_be_in_viewport(ratio=.95)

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
