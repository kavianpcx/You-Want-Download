"""Renderer regression for shared Collections/Media scroll at compact size."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
ROOT=Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        for design in ('original','v2'):
            page=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
            page.add_init_script(BRIDGE+NEXT_BRIDGE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};window.go.main.App.ListVirtualCollections=async()=>Array.from({{length:16}},(_,i)=>({{id:'large'+i,name:'Fixture collection '+i,kind:'virtual',jobIds:[],count:0,description:'Fixture only'}}));")
            page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
            expect(page.locator('[data-id=older]')).to_be_visible()
            page.locator('[data-view=media]').click()
            expect(page.get_by_role('textbox',name='Media URL',exact=True)).to_be_visible()
            # Preserve the open Media sections while navigating elsewhere.
            for title in ('Media source setup','Source compatibility','Optional media components','Media presets'):
                page.locator('#next-media-panel summary').filter(has_text=title).click()
            page.locator('[data-view=collections]').click()
            expect(page.get_by_role('button',name='View downloads: Fixture collection 15')).to_be_visible()
            page.set_viewport_size({'width':800,'height':560})
            panel=page.locator('#next-screen')
            panel.hover();page.mouse.wheel(0,800)
            # Pass an actual function, not an expression string requiring eval.
            # The packaged renderer deliberately forbids unsafe-eval.
            page.wait_for_function("() => document.querySelector('#next-screen').scrollTop > 100")
            print('before',design,panel.evaluate('(el)=>el.scrollTop'))
            page.locator('[data-view=media]').click()
            url=page.get_by_role('textbox',name='Media URL',exact=True)
            expect(url).to_be_in_viewport(ratio=1)
            print('after',design,panel.evaluate('(el)=>el.scrollTop'))
            assert panel.evaluate('(el)=>el.scrollTop')==0, 'Media inherited collection scroll offset'
            page.close()
        browser.close()
print('PASS: compact navigation exposes the Media URL immediately after scrolled collections')
