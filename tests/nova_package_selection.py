"""Actual integrated renderer: tri-state package selection uses filtered real jobs."""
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
        ''')
        page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
        page.wait_for_function('window.designReady===true')
        page.evaluate("""()=>{
            for(let i=1;i<=3;i++)fixture.jobs.push({id:'group-file-'+i,fileName:'Library.part0'+i+'.rar',
                url:'https://fixture.example/series/image'+i,directory:'/downloads',
                status:i===3?'completed':'downloading',total:200000,downloaded:i===3?200000:100000,speed:5000});
            fixture.emit();
        }""")
        other=page.locator('[data-id="older"] .row-select')
        other.check()
        package=page.locator('.v2-package-row')
        parent=package.get_by_role('checkbox',name='Select Library · 3 parts')
        expect(parent).to_be_visible()
        expect(parent).not_to_be_checked()
        package.get_by_role('button',name='Library',exact=True).click()
        first=page.locator('[data-id="group-file-1"] .row-select')
        first.check()
        assert parent.evaluate('el=>el.indeterminate'), 'parent does not represent partial child selection'
        parent.focus();parent.press('Space')
        expect(parent).to_be_checked()
        assert not parent.evaluate('el=>el.indeterminate')
        assert page.evaluate("selectedItems().map(j=>j.id).sort()") == ['group-file-1','group-file-2','group-file-3','older']
        # A progress update preserves the selected package's actual mark.
        page.evaluate("""()=>{
            window.groupCheck=document.querySelector('.v2-package-row .row-select');
            fixture.jobs.find(j=>j.id==='group-file-1').downloaded+=1000;fixture.emit();
        }""")
        expect(parent).to_be_checked()
        assert page.evaluate("window.groupCheck===document.querySelector('.v2-package-row .row-select')")
        parent.uncheck()
        expect(other).to_be_checked()
        assert page.evaluate("selectedItems().map(j=>j.id)") == ['older']
        # A status filter excludes the completed part from the group scope.
        page.locator('[data-view="downloading"]').click()
        scoped=package.get_by_role('checkbox',name='Select Library · 2 parts')
        expect(scoped).to_be_visible()
        scoped.check()
        assert page.evaluate("selectedItems().map(j=>j.id).sort()") == ['group-file-1','group-file-2','older']
        assert page.evaluate("!selectedIds.has('group-file-3')")
        for width,height in [(800,560),(1024,690),(1440,900)]:
            page.set_viewport_size({'width':width,'height':height})
            expect(scoped).to_be_visible()
            assert package.evaluate("el=>el.scrollWidth<=el.clientWidth+1"),width
        print('PASS: parent unchecked/mixed/checked, keyboard toggle, stable progress update, unrelated row preserved, filtered hidden part excluded, compact geometry')
        browser.close()
