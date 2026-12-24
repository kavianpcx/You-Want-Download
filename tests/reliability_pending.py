"""Delayed admission against a real empty history renderer."""
from everyday_ui_smoke import BRIDGE, QuietHandler
from http.server import ThreadingHTTPServer
from threading import Thread
from functools import partial
from playwright.sync_api import sync_playwright,expect
from pathlib import Path
import os
BASE=Path(__file__).resolve().parents[1]
MOCK=BRIDGE+'''
go.main.App.InterfaceDesign=async()=>'v2';
go.main.App.ConfirmInterfaceDesignReady=async()=>{};
go.main.App.AddReviewedDownloads=async req=>{
 await new Promise(ok=>window.admit=ok);
 fixture.jobs=[{id:'known-new',fileName:'new-file.zip',url:req.urls[0],status:'queued',total:null}];fixture.emit();return ['known-new'];
};
'''
if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
  thread=Thread(target=server.serve_forever);thread.start()
  try:
   with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':800,'height':560})
    page.add_init_script(MOCK)
    page.goto(f'http://127.0.0.1:{server.server_port}/')
    empty=page.locator('#download-list .empty')
    expect(empty).to_be_visible()
    page.locator('#new-download').click()
    page.locator('#add-url').fill('https://example.test/new-file.zip')
    page.locator('#paste-start').click()
    expect(page.locator('.v2-add-draft-row')).to_be_visible()
    expect(empty).to_have_count(0)
    page.screenshot(path='../rel-proof/pending.png')
    page.evaluate('window.admit()')
    expect(page.locator('[data-id=known-new]')).to_be_visible()
    expect(empty).to_have_count(0)
    expect(page.locator('.v2-add-draft-row')).to_be_hidden()
    print('PASS empty, pending only, confirmed row only')
  finally:server.shutdown();thread.join()
