"""Non-native bridge contract QA; never deletes files."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def run(browser, url):
    for design in ('original','v2'):
        page=browser.new_page(viewport={'width':800,'height':560})
        page.add_init_script('''
          window.TestConsent = [];
          window.go={main:{App:{
            PreviewTemporaryCleanup: async () => ({token:'from-backend',removableFiles:2,reclaimableBytes:2048,protectedDownloads:3}),
            ConfirmTemporaryCleanup: async token => {
              window.TestConsent.push(token);
              return {removedFiles:1,reclaimedBytes:1024,failedFiles:1};
            }
          }}};
        ''')
        page.goto(url+'/?preview&design='+design)
        # Shared control must not mutate on review or cancellation.
        page.locator('.nav-btn[data-view=settings]').click()
        page.locator('[data-settings-tab=save]').click()
        open_button=page.locator('#temporary-cleanup-preview')
        open_button.click()
        dialog=page.locator('#temporary-cleanup-dialog')
        expect(dialog).to_be_visible()
        expect(dialog.locator('dd')).to_have_text(['2','2 KiB','3'])
        assert page.evaluate('window.TestConsent')==[]
        page.keyboard.press('Escape')
        expect(dialog).not_to_be_visible()
        assert page.evaluate('window.TestConsent')==[]
        open_button.click()
        confirm=dialog.get_by_role('button',name='Clean files')
        expect(confirm).to_be_enabled()
        confirm.click()
        expect(dialog.get_by_role('status')).to_have_text('Some files could not be removed.')
        expect(dialog.locator('dd')).to_have_text(['1','1 KiB','1'])
        assert page.evaluate('window.TestConsent')==['from-backend']
        page.close()


if __name__=='__main__':
    frontend=Path(__file__).resolve().parents[1]/'frontend/dist'
    with ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=frontend)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM') or os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            run(browser,f'http://127.0.0.1:{server.server_port}')
    print('PASS: review/cancel does not remove; exact token yields truthful partial cleanup')
