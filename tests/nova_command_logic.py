"""Actual integrated shell renderer, disposable local native-bridge fixture."""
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
            window.go.main.App.PauseAll=async()=>fixture.calls.push(['bulk-pause']);
            window.go.main.App.ResumeAll=async()=>fixture.calls.push(['bulk-resume']);
        ''')
        page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
        page.wait_for_function('window.designReady===true')
        palette=page.locator('#v2-command-palette')
        page.evaluate("window.originalCommandsFixture=fixture.jobs;fixture.jobs=[{id:'held',status:'held',queueHeld:true,fileName:'Held.zip'}];fixture.emit()")
        page.keyboard.press('Control+k')
        expect(palette).to_be_visible()
        expect(palette.get_by_role('option',name='Pause all Downloads',exact=True)).to_have_count(0)
        expect(palette.get_by_role('option',name='Resume paused Downloads',exact=True)).to_have_count(0)
        page.evaluate("fixture.jobs.push({id:'paused',status:'paused',fileName:'Paused.zip'});fixture.emit()")
        expect(palette.get_by_role('option',name='Resume paused Downloads',exact=True)).to_be_visible()
        palette.get_by_role('option',name='Resume paused Downloads',exact=True).click()
        expect(palette).not_to_be_visible()
        page.wait_for_function("fixture.calls.some(c=>c[0]==='bulk-resume')")
        page.evaluate("fixture.jobs=window.originalCommandsFixture;fixture.emit()")
        page.keyboard.press('Control+k')
        palette.get_by_role('option',name='Pause all Downloads',exact=True).click()
        page.wait_for_function("fixture.calls.some(c=>c[0]==='bulk-pause')")
        # Direct command access from a non-library destination.
        page.locator('[data-view="settings"]').click()
        expect(page.locator('#settings-screen')).to_be_visible()
        page.keyboard.press('Control+k')
        palette.locator('input').fill('Find downloads')
        palette.get_by_role('option',name='Find downloads View',exact=True).click()
        expect(page.locator('#downloads-screen')).to_be_visible()
        expect(palette).to_be_visible()
        expect(palette.locator('input')).to_be_focused()
        expect(page.locator('#search')).to_be_hidden()
        page.keyboard.press('Escape')
        expect(palette).not_to_be_visible()
        # The v3 unified search intentionally honors current type/status scope; reset is explicit.
        page.locator('#file-type-filter').evaluate("""s=>{s.value='images';s.dispatchEvent(new Event('change',{bubbles:true}))}""")
        expect(page.locator('[data-id="older"]')).to_have_count(0)
        page.keyboard.press('Control+k')
        palette.locator('input').fill('Existing.zip')
        palette.get_by_role('option',name='Match downloads Existing.zip',exact=True).click()
        expect(page.locator('#downloads-screen')).to_be_visible()
        expect(page.locator('#file-type-filter')).to_have_value('images')
        expect(page.locator('#search')).to_have_value('Existing.zip')
        expect(page.locator('[data-id="older"]')).to_have_count(0)
        expect(page.get_by_role('button',name='Clear search and file type')).to_be_visible()
        page.get_by_role('button',name='Filter and sort').click()
        page.get_by_role('button',name='All types',exact=True).click()
        expect(page.locator('#file-type-filter')).to_have_value('all')
        expect(page.locator('[data-id="older"]')).to_be_visible()
        expect(page.locator('[data-id="complete"]')).to_have_count(0)
        page.keyboard.press('Control+k')
        palette.locator('input').fill('https://files.example/new.zip')
        palette.locator('input').press('Enter')
        expect(page.locator('#add-url')).to_have_value('https://files.example/new.zip')
        expect(page.locator('#search')).to_have_value('Existing.zip')
        print('PASS: eligibility updates within open palette, one visible search, scoped matching and explicit filter reset, URL command without local filter mutation')
        browser.close()
