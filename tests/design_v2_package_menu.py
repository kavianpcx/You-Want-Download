"""Packaged frontend: package commands target actual parts, not the current selection."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler

BASE=Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=BASE/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':800,'height':560})
        page.add_init_script(BRIDGE+"""
            go.main.App.InterfaceDesign=async()=>'v2';
            go.main.App.ConfirmInterfaceDesignReady=async()=>{};
            window.pausedParts=[];
            go.main.App.Pause=async(id)=>{pausedParts.push(id);return true};
        """)
        page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
        expect(page.locator('.v2-rail-shell')).to_be_visible()
        page.evaluate("""() => {
            for(let i=1;i<=3;i++)fixture.jobs.push({id:'group-file-'+i,fileName:'Library.part0'+i+'.rar',
                url:'https://fixture.example/series/image'+i,directory:'/downloads',
                status:i===3?'completed':'downloading',total:200000,downloaded:i===3?200000:100000,speed:5000});
            fixture.emit();
        }""")
        pack=page.locator('.v2-package-row')
        menu=page.locator('#download-context')
        other=page.locator('[data-id="older"] .row-select')
        # Opening package actions must not affect an unrelated file choice.
        other.check()
        keyboard=pack.get_by_role('button', name='Library',exact=True)
        keyboard.focus()
        keyboard.press('Shift+F10')
        expect(menu).to_be_visible()
        expect(menu.get_by_role('menuitem',name='Download properties…')).to_have_count(0)
        expect(menu.get_by_role('menuitem',name='Open folder')).to_have_count(0)
        expect(menu.get_by_role('menuitem',name='Add to queue…')).to_be_disabled()
        expect(menu.get_by_role('menuitem',name='Pause selected')).to_be_focused()
        menu.get_by_role('menuitem',name='Pause selected').press('Escape')
        expect(pack.get_by_role('button',name='More actions for Library')).to_be_focused()
        expect(other).to_be_checked()
        pack.dispatch_event('contextmenu', {'clientX':799,'clientY':557,'button':2})
        area=menu.bounding_box()
        assert area and area['x']>=0 and area['y']>=0 and area['x']+area['width']<=800 and area['y']+area['height']<=560,area
        menu.get_by_role('menuitem',name='Pause selected').click()
        page.wait_for_function("() => pausedParts.length === 2")
        assert page.evaluate('pausedParts') == ['group-file-1','group-file-2']
        expect(other).to_be_checked()
        keyboard.click()
        child=page.locator('[data-id="group-file-1"]')
        child.click(button='right')
        expect(menu.get_by_role('menuitem',name='Download properties…')).to_be_visible()
        browser.close()
    server.shutdown()
print('PASS: V2 package menu pointer and keyboard, viewport fit, focus restoration, and eligible part-only actions.')
