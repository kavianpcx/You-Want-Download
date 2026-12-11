"""Run the actual companion assets over loopback with an isolated Wails fixture."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright

ROOT=Path(__file__).resolve().parents[1]
class ReviewHandler(SimpleHTTPRequestHandler):
    def translate_path(self,path):
        if path in ('/theme-tokens.css','/pink-brand.svg','/pink-pointer.svg'):
            return str(ROOT/'frontend'/'dist'/path.lstrip('/'))
        return super().translate_path(path)

BRIDGE = """

window.calls=[];
window.go={main:{NativeReviewWindow:{
Review: async()=>({theme:new URLSearchParams(location.search).get('theme')||'cute',links:['https://origin.test/path/','https://origin.test/index.html','https://origin.test/view#anchor','https://origin.test/files.rar?token=abc','https://origin.test/fetch/?id=7','https://origin.test/a.png'],previewNames:['path','index.html','view','files.rar','fetch','a.png'],directory:'C:/Downloads',queues:location.search.includes('empty')?[]:[{id:'work',name:'Work'}]}),
ChooseFolder: async()=> 'C:/Videos',
FileTypeIcon: async()=> '',
Confirm: async x=>{calls.push(x);if(calls.length===1)throw Error('Folder is not writable')},
Close:async()=>calls.push('closed')
}}};
"""
with ThreadingHTTPServer(('127.0.0.1',0),partial(ReviewHandler,directory=ROOT/'native-review')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':500,'height':400})
        page.add_init_script(BRIDGE)
        requested=[]
        page.on('request',lambda r: requested.append(r.url))
        page.goto(f'http://127.0.0.1:{server.server_port}')
        expect(page.locator('#hidden-count')).to_have_text('3 links hidden')
        assert page.locator('header').evaluate("e=>getComputedStyle(e).getPropertyValue('--wails-draggable').trim()")=='drag'
        assert 'pink-pointer.svg' in page.locator('#cancel').evaluate('e=>getComputedStyle(e).cursor')
        assert not page.get_by_role('checkbox', name='files.rar', exact=False).is_checked()
        expect(page.locator("tbody tr").filter(has_text="files.rar").locator('.type[data-kind="archive"] svg')).to_be_visible()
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
        assert page.locator('#queue-picker option').all_text_contents() == ['Work']
        assert page.locator('#queue-picker').is_disabled()
        footer_before = page.locator('footer').bounding_box()
        list_before = page.locator('section[aria-label="Browser links"]').bounding_box()
        page.get_by_role('checkbox',name='Add to queue').check()
        assert footer_before == page.locator('footer').bounding_box()
        assert list_before == page.locator('section[aria-label="Browser links"]').bounding_box()
        assert page.locator('section[aria-label="Browser links"]').evaluate('e=>e.scrollWidth>e.clientWidth')
        assert page.locator('#queue-picker').evaluate("e=>getComputedStyle(e).appearance") in ('none','base-select')
        assert page.locator('#hide-nav').is_checked()
        assert not page.locator('#queue-picker').is_disabled()
        page.get_by_role('button',name='Add selected to queue').click()
        expect(page.locator('#feedback')).to_have_text('Folder is not writable')
        assert page.evaluate('calls[0]')==dict(action='queue',picked=[3,4],directory='C:/Videos',queueId='work')
        page.get_by_role('button',name='Add selected to queue').click()
        page.wait_for_function("calls[2] === 'closed'")
        assert all('127.0.0.1' in x for x in requested), requested
        palettes={}
        for theme in ['classic','cinema','light','cute','matrix','black']:
            page.goto(f'http://127.0.0.1:{server.server_port}/?theme={theme}')
            expect(page.locator('#hidden-count')).to_have_text('3 links hidden')
            bg=page.locator('html').evaluate('el=>getComputedStyle(el).backgroundColor')
            action=page.locator('#primary').evaluate('el=>getComputedStyle(el).backgroundColor')
            palettes[theme]=(bg,action)
        assert len(set(palettes.values()))==6,palettes
        assert palettes['cute'][0]=='rgb(43, 20, 37)',palettes
        page.goto(f'http://127.0.0.1:{server.server_port}/?empty')
        expect(page.locator('#queue-hint')).to_have_text('Create a queue in Queues first.')
        expect(page.get_by_role('checkbox',name='Add to queue')).to_be_disabled()
    server.shutdown()
print('PASS: native review assets filter, no fetch, explicit selection, folder and named queue, correction and close')
