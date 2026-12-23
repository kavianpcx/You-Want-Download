"""Renderer fixture: persisted media groups have stable ownership in both designs."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler

BASE=Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        for mode in ('original','v2'):
            page=browser.new_page(viewport={'width':1024,'height':690})
            page.add_init_script(BRIDGE+f"""
                go.main.App.InterfaceDesign=async()=>'{mode}';
                go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};
                window.pausedItems=[];
                go.main.App.Pause=async(id)=>{{pausedItems.push(id);return true}};
            """)
            page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
            expect(page.locator('#download-list')).to_be_visible(timeout=15000)
            page.evaluate("""() => {
              const common={publicMedia:true,mediaGroupId:'0123456789abcdef0123456789abcdef',mediaGroupName:'Test playlist',mediaGroupTotal:3,directory:'/downloads'};
              fixture.jobs.push(
                {...common,id:'track-9',fileName:'Last.mp4',url:'https://fixture.example/last',mediaGroupIndex:9,status:'completed',total:300,downloaded:300,speed:0},
                {...common,id:'track-2',fileName:'First.mp4',url:'https://fixture.example/first',mediaGroupIndex:2,status:'downloading',total:100,downloaded:50,speed:5},
                {...common,id:'track-5',fileName:'Middle.mp4',url:'https://fixture.example/middle',mediaGroupIndex:5,status:'paused',total:200,downloaded:0,speed:0});
              fixture.emit();
            }""")
            group=page.locator('.media-group-row')
            expect(group).to_have_count(1)
            expect(group.locator('.media-group-percent')).to_have_text('58%')
            expect(group.locator('.media-group-meta')).to_contain_text('1 completed')
            expect(group.locator('.media-group-meta')).to_contain_text('1 active')
            group.get_by_role('button',name='Media collection: Test playlist').click()
            rows=page.locator('.media-group-child')
            expect(rows).to_have_count(3)
            assert rows.evaluate_all("rows=>rows.map(r=>r.dataset.mediaPosition)")==['2','5','9']
            first=page.locator('[data-id="track-2"]')
            first.locator('.row-select').check()
            assert group.locator('.row-select').evaluate('(m)=>m.indeterminate')
            page.evaluate("""() => {window.keepGroup=document.querySelector('.media-group-progress');fixture.jobs.find(j=>j.id==='track-2').downloaded=70;fixture.emit()}""")
            expect(group.locator('.media-group-percent')).to_have_text('61%')
            assert page.evaluate("window.keepGroup===document.querySelector('.media-group-progress')")
            page.evaluate("""() => {fixture.jobs.find(j=>j.id==='track-5').total=null;fixture.emit()}""")
            expect(group.locator('.media-group-percent')).to_have_text('Unknown')
            assert not group.locator('.media-group-progress').get_attribute('value')
            if mode=='v2':
                # V2 intentionally has one command/search entry, not a second toolbar input.
                expect(page.locator('#search')).not_to_be_visible()
                page.keyboard.press('Control+k')
                palette=page.locator('#v2-command-palette[open]')
                expect(palette).to_be_visible()
                palette.get_by_role('combobox').fill('First.mp4')
                palette.get_by_role('option',name='Match downloads First.mp4').click()
            else:
                page.locator('#search').fill('First.mp4')
            expect(group.locator('.media-group-meta')).to_contain_text('1 of 3 shown')
            expect(rows).to_have_count(1)
            group.get_by_role('button',name='More actions for visible collection items').click()
            page.locator('#download-context').get_by_role('menuitem',name='Pause',exact=True).click()
            page.wait_for_function('pausedItems.length===1')
            assert page.evaluate('pausedItems')==['track-2']
            page.close()
        browser.close()
    server.shutdown()
print('PASS: Original and Premium V2 persisted group scope, stable progress, ordered child positions, indeterminate selection, unknown totals, filtered Pause.')
