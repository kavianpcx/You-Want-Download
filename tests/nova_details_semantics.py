"""Actual V2 inspector semantics and hidden-state regression with a local fixture."""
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
        page.add_init_script(BRIDGE+'''
            window.go.main.App.InterfaceDesign=async()=>'v2';
            window.go.main.App.ConfirmInterfaceDesignReady=async()=>{window.designReady=true};
            window.runtime.ClipboardSetText=async value=>{fixture.copy=value;return true};
        ''')
        page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
        page.wait_for_function('window.designReady===true')
        page.evaluate("""() => {
            const item=fixture.jobs.find(j=>j.id==='older');
            Object.assign(item,{directory:'C:/downloads',target:'C:/downloads/Existing.zip',speed:2048,
                downloaded:1024,total:16384,transferDiagnostics:{configuredMax:8,activeHttpRequests:2,
                peakHttpRequests:4,bodyBytesRead:1536,retryBodyBytesRead:512}});
            fixture.emit();
        }""")
        page.locator('[data-id="older"]').click()
        expect(page.locator('#details')).to_be_visible()
        # Copying the displayed location must use exactly the displayed path.
        expect(page.locator('#detail-path')).to_have_text('C:/downloads/Existing.zip')
        page.locator('#details').get_by_role('button',name='Copy destination path').click()
        page.wait_for_function("fixture.copy==='C:/downloads/Existing.zip'")
        page.wait_for_timeout(1050)
        page.evaluate("fixture.emit()")
        graph=page.locator('.v2-details-live svg')
        expect(graph).to_be_visible()
        expect(graph).to_have_attribute('role','img')
        expect(graph).to_have_attribute('aria-label',__import__('re').compile(r'Live speed.*B/s.*s'))
        assert graph.locator('title').text_content()==graph.get_attribute('aria-label')
        page.locator('.v2-details-tabs').get_by_role('button',name='Advanced').click()
        advanced=page.locator('.v2-inspector-group').filter(has_text='Configured maximum')
        for label,value in [('Configured maximum','8'),('Active HTTP requests','2'),('Peak HTTP requests','4'),('HTTP body read (this attempt)','1.50 KB'),('Retry body read (this attempt)','512 B')]:
            expect(advanced.locator('label').filter(has_text=label).locator('..')).to_contain_text(value)
        page.locator('.v2-details-tabs').get_by_role('button',name='Details').click()
        page.evaluate("Object.assign(fixture.jobs.find(j=>j.id==='older'),{status:'paused',speed:0});fixture.emit()")
        expect(graph).to_be_hidden()
        page.evaluate("Object.assign(fixture.jobs.find(j=>j.id==='older'),{status:'downloading',speed:0});fixture.emit()")
        expect(graph).to_be_hidden() # Do not fake a history of activity.
        print('PASS: displayed and copied exact path; real graph scale/title; configured, active and peak requests distinguished; idle / no measured traffic has no fake plot')
        browser.close()
