"""Renderer accessibility contract for the persistent archive inspector.
Native Win32 resize/traffic recording remains independently required.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
ROOT=Path(__file__).resolve().parents[1]
SEED='''
window.go.main.App.InterfaceDesign=async()=>'v2';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{};
fixture.jobs=[...Array.from({length:2},(_,i)=>({id:'live-'+i,fileName:'Concurrent fixture '+i+'.bin',url:'https://fixture.example/live-'+i,status:'downloading',total:33554432,downloaded:100000,speed:262144})),...Array.from({length:13},(_,i)=>({id:'archive-'+(i+1),fileName:'Native resize archive.part'+String(i+1).padStart(2,'0')+'.rar',url:'https://fixture.example/archive-'+(i+1),directory:'/downloads',status:'paused',total:1024,downloaded:0}))];
'''
name='Native resize archive.part01.rar'
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
        page.add_init_script(BRIDGE+SEED)
        page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
        page.locator('.v2-package-row button[aria-expanded]').click()
        page.locator('[data-id="archive-1"] .file-text strong').click()
        region=page.get_by_role('region',name='Download details '+name,exact=True)
        expect(region).to_be_visible();expect(region.get_by_role('button',name='Close details')).to_be_visible()
        page.evaluate("window.qaInspector=document.getElementById('details')")
        steps=0
        for contract in (True,False):
            for i in range(1,33):
                k=i if contract else 32-i
                page.set_viewport_size({'width':1440-20*k,'height':900-round(340*k/32)})
                page.evaluate("for(const j of fixture.jobs.slice(0,2)){j.downloaded+=32768;j.speed+=1024};fixture.emit()")
                expect(region).to_be_visible();expect(region.get_by_role('button',name='Close details')).to_be_visible()
                assert page.evaluate("document.getElementById('details')===window.qaInspector&&document.getElementById('details-title').textContent==='Native resize archive.part01.rar'")
                steps+=1
        expect(page.locator('[data-id="archive-1"] input.row-select')).to_be_checked()
        for tab in ('Parts','Advanced','Details'):
            region.get_by_role('button',name=tab,exact=True).click();expect(region).to_be_visible()
        region.get_by_role('button',name='Close details').click();expect(region).to_be_hidden()
        browser.close()
    print(f'PASS named inspector identity, visible Close control, 64 responsive/live snapshot steps, selected archive and all tabs retained ({steps} steps).')
