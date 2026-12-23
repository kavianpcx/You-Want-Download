"""Renderer checks shared pasted-link routing and admission. No real network/provider claims."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler
from next_generation_ui import NEXT_BRIDGE

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = r"""
window.routeCalls=[];
window.directCalls=[];
window.pendingClasses=[];
window.go.main.App.ReviewPastedLinks = async text=>text.trim().split(/\s+/).map(url=>({url,status:'valid'}));
window.go.main.App.ClassifyLinks = async links=>{
 const result=links.map(url=>({url,kind:url.includes('media.example')?'video':'direct-file',source:url.includes('media.example')?'fixture':'direct'}));
 if(links.some(link=>link.includes('stale')))return new Promise(resolve=>pendingClasses.push(()=>resolve(result)));
 return result;
};
window.go.main.App.AddReviewedDownloads = async data=>{directCalls.push(data.urls);return data.urls.map((_,i)=>'id-'+i)};
window.go.main.App.Clipboard=async()=>'';
"""
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        for design in ('original','v2'):
            page=browser.new_page(viewport={'width':1024,'height':768})
            page.add_init_script(BRIDGE+NEXT_BRIDGE+FIXTURE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
            page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
            expect(page.locator('[data-id=older]')).to_be_visible()
            # Exercise the shared routing boundary independently of configuration UI.
            page.evaluate("() => {window.ywdNextInspectAdd=async(raw,valid,context)=>{if(!valid())return false;routeCalls.push(raw);context?.onAccepted?.('media-id');return true}}")
            page.evaluate("() => window.openPastedDownloads(false)")
            field=page.locator('#add-url');dialog=page.locator('#add-dialog')
            field.fill('https://media.example/stale')
            page.wait_for_function('() => pendingClasses.length === 1')
            field.fill('https://files.example/archive.zip?x=a%2Cb&sig=Case')
            expect(page.locator('#paste-start')).to_be_enabled()
            page.evaluate("() => pendingClasses.shift()()")
            assert page.evaluate('() => routeCalls.length===0')
            page.locator('#paste-start').click()
            expect(dialog).not_to_be_visible()
            page.wait_for_function('() => directCalls.length===1')
            assert page.evaluate('() => directCalls[0][0]') == 'https://files.example/archive.zip?x=a%2Cb&sig=Case'
            # Mixed direct/media URLs never silently enter one another's path.
            page.evaluate("() => window.openPastedDownloads(false)")
            field.fill('https://files.example/direct.zip\nhttps://media.example/video')
            expect(page.locator('#paste-start')).to_contain_text('Start download (direct files only)')
            expect(page.locator('#paste-rows li').nth(1)).to_contain_text('Media link')
            page.locator('#paste-start').click()
            expect(dialog).to_be_visible()
            expect(page.locator('#paste-rows li').nth(0)).to_contain_text('Added')
            expect(page.locator('#paste-start')).to_contain_text('Configure selected media')
            assert page.evaluate('() => directCalls[1]') == ['https://files.example/direct.zip']
            page.locator('#paste-start').click()
            expect(page.locator('#paste-rows li').nth(1)).to_contain_text('Added')
            expect(page.locator('#paste-start')).to_be_disabled()
            assert page.evaluate('() => routeCalls') == ['https://media.example/video']
            page.keyboard.press('Escape')
            expect(dialog).not_to_be_visible()
            print('PASS',design)
            page.close()
        browser.close()
