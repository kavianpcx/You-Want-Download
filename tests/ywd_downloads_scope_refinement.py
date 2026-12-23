"""Focused real frontend regression: filtered scope, active/idle summary and details."""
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
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1440,'height':900})
        page.add_init_script(BRIDGE+"\nwindow.go.main.App.InterfaceDesign=async()=>'v2';")
        page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
        expect(page.locator('.v2-download-heading h1')).to_have_text('All downloads')
        page.evaluate("""() => {
            fixture.jobs=[
              {id:'active',fileName:'Active.zip',url:'https://files.test/a',total:100,downloaded:25,status:'downloading',speed:0},
              {id:'finished',fileName:'Finished.zip',url:'https://files.test/b',total:100,downloaded:100,status:'completed'},
              {id:'failed',fileName:'Failed.zip',url:'https://files.test/c',total:100,downloaded:0,status:'error',error:'gone'}];
            fixture.emit();
        }""")
        expect(page.locator('.v2-download-summary')).to_have_text('3 files')
        expect(page.locator('.v2-transfer-percent')).to_have_text('25%')
        active=page.locator('[data-id=active]')
        track=active.locator('.v2-card-transfer')
        stats=active.locator('.v2-row-stats')
        assert abs(track.bounding_box()['x']-stats.bounding_box()['x'])<=1
        page.locator('[data-view=error]').click()
        expect(page.locator('.v2-download-heading h1')).to_have_text('Failed')
        expect(page.locator('.v2-download-summary')).to_have_text('1 file')
        page.locator('#select-visible').check()
        expect(page.locator('#selection-count')).to_have_text('1 selected')
        page.get_by_role('button',name='Clear selection').click()
        expect(page.locator('#select-visible')).not_to_be_checked()
        page.locator('#search').fill('Nothing')
        expect(page.locator('.v2-download-summary')).to_have_text('0 matching files')
        page.get_by_role('button',name='Clear search and file type').click()
        expect(page.locator('.v2-download-summary')).to_have_text('1 file')
        page.evaluate("fixture.jobs[0].status='paused';fixture.emit()")
        expect(page.locator('.v2-transfer-size')).to_have_text('No active downloads')
        expect(page.locator('.v2-progress-heading')).to_be_hidden()
        page.locator('[data-view=completed]').click()
        page.locator('[data-id=finished]').click()
        expect(page.locator('#detail-size')).to_have_text('100 B')
        expect(page.locator('#detail-eta')).to_be_hidden()
        browser.close()
        print('PASS: V2 filtered counts, select-visible clear, search recovery, adjacent progress, real zero-speed progress, idle state and completed inspector')
