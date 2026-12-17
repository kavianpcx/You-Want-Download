"""V2 native browser review using the exact embedded assets and an isolated Wails model."""
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass
    def translate_path(self, path):
        if path in ('/theme-tokens.css','/application-brand.css','/application-brand.png','/pink-brand.svg','/pink-pointer.svg','/design-v2.css','/design-v2-system.css',
                    '/locale-copy.js','/design-v2-locales.js','/localization.js','/file-icons.js'):
            return str(root/'frontend'/'dist'/path.lstrip('/'))
        return super().translate_path(path)

fixture = """
window.calls=[];
window.v2MountSamples=[];
const observeMount=new MutationObserver(records=>{
  for(const entry of records)if(entry.target.id==='files'&&entry.addedNodes.length)
    v2MountSamples.push({added:entry.addedNodes.length,removed:entry.removedNodes.length});
});
observeMount.observe(document,{subtree:true,childList:true});

const args=new URLSearchParams(location.search);
const names=args.has('many')?Array.from({length:200},(_,i)=>'backup.part'+i+'.rar'):['path','a.pdf','large-file-with-a-very-long-title-and-part10.rar'];
window.go={main:{NativeReviewWindow:{
Review:async()=>({design:'v2',language:args.get('language')||'en',theme:args.get('theme')||'classic',
links:names.map(n=>'https://origin.test/'+(n==='path'?'path/':n)),
previewNames:names,directory:'C:/Downloads',queues:[{id:'one',name:'Later'}]}),
ChooseFolder:async()=> 'C:/Saved',
Confirm:async value=>calls.push(value),
Close:async()=>calls.push('closed')
}}};
"""
with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=root/'native-review')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            page = browser.new_page(viewport={'width':500,'height':400})
            page.add_init_script(fixture)
            url = f'http://127.0.0.1:{server.server_port}'
            for theme in ['classic','cinema','light','cute','matrix','black']:
                page.goto(url+'/?theme='+theme)
                expect(page.locator('#primary')).to_have_text('Start selected now')
                expect(page.locator('#cancel')).to_have_text('Cancel')
                expect(page.locator('.v2-review-dock #queue-picker')).to_be_visible()
                expect(page.locator('footer #primary')).to_be_visible()
                assert page.locator('.review-filters').bounding_box()["y"] < page.locator('.review-list').bounding_box()["y"]
                expect(page.locator('.file-size').nth(1)).to_have_text('Unknown')
                expect(page.locator('.source-cell .link').nth(1)).to_have_text('origin.test')
                assert page.locator('.review-list section').evaluate('el=>el.scrollWidth<=el.clientWidth+1'), theme
                assert page.locator('footer').evaluate('el=>el.getBoundingClientRect().bottom<=innerHeight+1'), theme
            page.goto(url)
            page.get_by_role('checkbox',name='Select all visible').check()
            page.get_by_role('checkbox',name='Add to queue').check()
            page.get_by_role('button',name='Choose folder').click()
            page.get_by_role('button',name='Add selected to queue').click()
            assert page.evaluate('calls')==[dict(action='queue',picked=[1,2],directory='C:/Saved',queueId='one'),'closed']
            page.goto(url)
            page.get_by_role('checkbox', name='Select all visible').check()
            page.locator('#review-search').fill('large-file')
            expect(page.locator('#files tr:visible')).to_have_count(1)
            expect(page.locator('.v2-review-subtotal')).to_have_text('2 selected · 2 unknown size')
            page.locator('#review-search').fill('no match')
            expect(page.locator('#review-empty')).to_be_visible()
            page.get_by_role('button',name='Start selected now').click()
            assert page.evaluate('calls')==[dict(action='start',picked=[1,2],directory='',queueId=''),'closed']
            page.goto(url+'/?many')
            expect(page.locator('#files tr:not(.v2-review-group)')).to_have_count(200)
            assert page.evaluate('v2MountSamples.length >= 2 && v2MountSamples[0].added < 200 && v2MountSamples.every(x=>!x.removed)')
            group=page.locator('.v2-review-group input')
            expect(group).to_have_count(1)
            expect(page.locator('.v2-review-package svg')).to_be_visible()
            expect(page.locator('#directory')).to_have_attribute('title','C:/Downloads')
            group.check()
            expect(page.locator('#files tr:not(.v2-review-group) input:checked')).to_have_count(200)
            page.get_by_role('button',name='Collapse multipart group').click()
            expect(page.locator('#files tr:not(.v2-review-group):visible')).to_have_count(0)
            expect(page.locator('.v2-review-subtotal')).to_have_text('200 selected · 200 unknown size')
            page.get_by_role('button',name='Expand multipart group').click()
            expect(page.get_by_role('button',name='Check selected sizes')).to_have_count(0)
            group.press('Space')
            expect(page.locator('#files tr:not(.v2-review-group) input:checked')).to_have_count(0)
            first=page.locator('#files tr:not(.v2-review-group) input').first
            first.check()
            assert group.evaluate('el=>el.indeterminate')
            page.locator('#files tr:not(.v2-review-group) input').nth(1).check()
            expect(page.locator('.v2-review-subtotal')).to_have_text('2 selected · 2 unknown size')
            expect(page.locator('.file-size').first).to_have_text('Unknown')
            expect(page.locator('.file-size').nth(1)).to_have_text('Unknown')
            page.goto(url+'/?language=fa&theme=light')
            expect(page.locator('html')).to_have_attribute('dir','rtl')
            expect(page.locator('.source-cell .link').nth(1)).to_have_attribute('dir','ltr')
            page.set_viewport_size({'width':800,'height':560})
            if out:=os.environ.get('YWD_V2_CAPTURE_DIR'):
                path=Path(out);path.mkdir(parents=True,exist_ok=True)
                page.goto(url)
                expect(page.locator('#primary')).to_have_text('Start selected now')
                page.screenshot(path=str(path/'v2-native-browser-review-assets-800.png'))
            browser.close()
    finally:
        server.shutdown()
