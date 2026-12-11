"""Run the actual companion assets over loopback with an isolated Wails fixture."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright

BRIDGE = """
window.calls=[];
window.go={main:{NativeReviewWindow:{
Review: async()=>({links:['https://origin.test/path/','https://origin.test/index.html','https://origin.test/view#anchor','https://origin.test/files.zip?token=abc','https://origin.test/fetch/?id=7','https://origin.test/a.png'],previewNames:['path','index.html','view','files.zip','fetch','a.png'],directory:'C:/Downloads',queues:[{id:'work',name:'Work'}]}),
ChooseFolder: async()=> 'C:/Videos',
FileTypeIcon: async()=> '',
Confirm: async x=>{calls.push(x);if(calls.length===1)throw Error('Folder is not writable')},
Close:async()=>calls.push('closed')
}}};
"""
with ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=Path(__file__).resolve().parents[1]/'native-review')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':500,'height':400})
        page.add_init_script(BRIDGE)
        requested=[]
        page.on('request',lambda r: requested.append(r.url))
        page.goto(f'http://127.0.0.1:{server.server_port}')
        expect(page.locator('#hidden-count')).to_have_text('3 links hidden')
        assert not page.get_by_role('checkbox', name='files.zip', exact=False).is_checked()
        page.get_by_role('checkbox',name='Hide HTML and web pages').uncheck()
        assert not page.get_by_role('checkbox',name='index.html',exact=False).is_checked()
        page.get_by_role('checkbox',name='index.html',exact=False).check()
        page.get_by_role('checkbox',name='Hide HTML and web pages').check()
        assert not page.locator('#files input').nth(1).is_checked()
        expect(page.get_by_role('button',name='Start selected now')).to_be_visible()
        page.get_by_role('checkbox',name='Hide images').check()
        page.get_by_role('checkbox',name='Select all visible').check()
        assert not page.locator('#files input').nth(5).is_checked()
        assert page.evaluate('calls.length')==0
        page.get_by_role('button',name='Choose folder').click()
        expect(page.locator('#directory')).to_have_text('C:/Videos')
        page.get_by_role('checkbox',name='Add to queue').check()
        page.get_by_role('button',name='Add selected to queue').click()
        expect(page.locator('#feedback')).to_have_text('Folder is not writable')
        assert page.evaluate('calls[0]')==dict(action='queue',picked=[3,4],directory='C:/Videos',queueId='work',queueName='')
        page.get_by_role('button',name='Add selected to queue').click()
        page.wait_for_function("calls[2] === 'closed'")
        assert all('127.0.0.1' in x for x in requested), requested
    server.shutdown()
print('PASS: native review assets filter, no fetch, explicit selection, folder and named queue, correction and close')
