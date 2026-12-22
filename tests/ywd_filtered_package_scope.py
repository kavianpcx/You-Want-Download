"""Preserve filtered selection but show full archive truth in the packaged UI renderer."""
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
            fixture.jobs=Array.from({length:13},(_,i)=>({id:'part-'+i,fileName:'Library.part'+String(i+1).padStart(2,'0')+'.rar',
                url:'https://files.test/library/'+i,directory:'/downloads',total:100,downloaded:i<5?100:0,status:i<5?'completed':'paused'}));
            fixture.emit();
        }""")
        group=page.locator('.v2-package-row')
        expect(group.locator('.v2-package-scope')).to_have_text('13 parts')
        expect(group.locator('.v2-package-completion')).to_have_text('5 completed')
        expect(group.locator('.status-cell')).to_have_text('Paused')
        page.locator('[data-view=completed]').click()
        expect(page.locator('.v2-download-summary')).to_have_text('5 files')
        expect(group.locator('.v2-package-scope')).to_have_text('5 of 13 parts shown')
        expect(group.locator('.v2-package-completion')).to_have_text('5 completed overall')
        expect(group.locator('.status-cell')).to_have_text('Paused')
        assert group.locator('.v2-package-parts progress').count()==13
        group.get_by_role('checkbox',name='Select Library · 5 parts').check()
        assert page.evaluate('selectedItems().map(j=>j.id).sort()')==[f'part-{i}' for i in range(5)]
        assert page.evaluate('selectedIds.size')==5
        group.get_by_role('checkbox',name='Select Library · 5 parts').uncheck()
        page.evaluate("window.originalGroup=document.querySelector('.v2-package-row');fixture.jobs[6].status='error';fixture.emit()")
        expect(group.locator('.status-cell')).to_have_text('Failed')
        assert page.evaluate('window.originalGroup===document.querySelector(".v2-package-row")')
        group.get_by_role('button',name='Library',exact=True).click()
        expect(page.locator('.v2-package-child')).to_have_count(5)
        page.locator('[data-id=part-0]').click()
        page.locator('.v2-details-tabs').get_by_role('button',name='Parts').click()
        expect(page.locator('.v2-details-parts .v2-details-note')).to_contain_text('5 of 13 parts shown')
        page.locator('[data-view=all]').click()
        expect(page.locator('.v2-download-summary')).to_have_text('13 files')
        expect(group.locator('.v2-package-scope')).to_have_text('13 parts')
        expect(group.locator('.status-cell')).to_have_text('Failed')
        page.evaluate("fixture.jobs.forEach(j=>{j.status='completed';j.downloaded=j.total});fixture.emit()")
        expect(group.locator('.v2-package-completion')).to_have_text('13 completed')
        expect(group.locator('.status-cell')).to_have_text('Completed')
        browser.close()
        print('PASS: 5 of 13 filtered parts; full count and actual aggregate state; only five selected; hidden error updates stable row; inspector filtered disclosure; actual full completion.')
