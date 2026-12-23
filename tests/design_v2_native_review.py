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
        if path.startswith('/application-brand-') and path.endswith('.svg') or path in ('/theme-tokens.css','/application-brand.css','/application-brand.png','/pink-brand.svg','/pink-pointer.svg','/design-v2.css','/design-v2-system.css','/design-v2-scrollbars.css',
                    '/locale-copy.js','/design-v2-locales.js','/localization.js','/file-icons.js','/folder-organization.js'):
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
const names=args.has('quantity')?Array.from({length:Number(args.get('quantity'))},(_,i)=>'library-'+i+'.pdf'):args.has('many')?Array.from({length:200},(_,i)=>'backup.part'+i+'.rar'):
args.has('mixed')?['Studio footage.mkv','Desktop assets.zip','Release notes.pdf','preview.png','Windows workstation.iso',
                  ...Array.from({length:13},(_,i)=>'course-assets.part'+String(i+1).padStart(2,'0')+'.rar')]:
['path','a.pdf','large-file-with-a-very-long-title-and-part10.rar'];
window.go={main:{NativeReviewWindow:{
Review:async()=>({design:'v2',language:args.get('language')||'en',theme:args.get('theme')||'classic',
links:names.map(n=>'https://origin.test/'+(n==='path'?'path/':n)),
previewNames:names,directory:'C:/Downloads',queues:[{id:'one',name:'Later'},{id:'two',name:'Long multilingual queue — صف دانلود آرشیو و پرونده‌های تیم'}]}),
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
                expect(page.locator('#primary')).to_have_text('Download now')
                expect(page.locator('#cancel')).to_have_text('Cancel')
                settings=page.get_by_role('button',name='Import settings')
                expect(page.locator('.v2-review-dock #queue-picker')).to_be_hidden()
                files_box=page.locator('.review-list').bounding_box()
                settings.click()
                assert page.locator('.review-list').bounding_box()==files_box, theme
                expect(page.locator('.v2-review-dock #queue-picker')).to_be_hidden()
                expect(page.locator('#queue-hint')).to_be_hidden()
                page.get_by_role('button',name='Choose download timing').click();page.get_by_role('menuitemradio',name='Add to queue').click()
                expect(page.locator('.v2-review-dock #queue-picker')).to_be_visible()
                assert page.locator('.v2-review-dock').evaluate('el=>el.getBoundingClientRect().bottom<=document.querySelector("footer").getBoundingClientRect().top+1'), theme
                page.keyboard.press('Escape')
                expect(settings).to_be_focused()
                expect(page.locator('.v2-review-dock')).to_be_hidden()
                expect(page.locator('footer')).to_be_visible()
                expect(page.locator('footer #primary')).to_be_visible()
                assert page.locator('.v2-review-toolbar').bounding_box()['y'] < page.locator('.review-list').bounding_box()['y']
                expect(page.locator('.file-size').nth(1)).to_have_text('Unknown')
                expect(page.locator('.source-cell .link').nth(1)).to_have_text('origin.test')
                assert page.locator('.review-list section').evaluate('el=>el.scrollWidth<=el.clientWidth+1'), theme
                assert page.locator('footer').evaluate('el=>el.getBoundingClientRect().bottom<=innerHeight+1'), theme
            page.goto(url)
            page.get_by_role('checkbox',name='Select all visible').check()
            page.get_by_role('button',name='Filters').click()
            page.keyboard.press('Escape')
            expect(page.get_by_role('button',name='Filters')).to_be_focused()
            expect(page.locator('.review-filters')).to_be_hidden()
            settings=page.get_by_role('button',name='Import settings')
            if settings.is_visible():
                settings.click()
            page.get_by_role('button',name='Choose download timing').click();page.get_by_role('menuitemradio',name='Add to queue').click()
            page.get_by_role('button',name='Choose folder').click()
            page.get_by_role('button',name='Add 2 to Later').click()
            assert page.evaluate("calls.map(c=>typeof c==='object'?(({operationId,...r})=>r)(c):c)")==[dict(action='queue',picked=[1,2],directory='C:/Saved',queueId='one'),'closed']
            page.goto(url)
            page.get_by_role('checkbox', name='Select all visible').check()
            page.locator('#review-search').fill('large-file')
            expect(page.locator('#files tr:visible')).to_have_count(1)
            expect(page.locator('.v2-review-subtotal')).to_have_text('2 selected · 2 unknown size')
            page.locator('#review-search').fill('no match')
            expect(page.locator('#review-empty')).to_be_visible()
            expect(page.locator('#selection-count')).to_have_text('2 hidden selected')
            page.get_by_role('button',name='Download 2 now').click()
            assert page.evaluate("calls.map(c=>typeof c==='object'?(({operationId,...r})=>r)(c):c)")==[dict(action='start',picked=[1,2],directory='',queueId=''),'closed']
            for n in (1,13,50,180,200):
                page.goto(url+f'/?quantity={n}')
                expect(page.locator('#files tr:not(.v2-review-group)')).to_have_count(n)
                if n==1:
                    expect(page.locator('html')).to_have_attribute('data-review-mode','single')
                    for selector in ('#select-visible','#review-search','.review-filters','.check-col'):
                        expect(page.locator(selector).first).to_be_hidden()
                    expect(page.locator('.file-size')).to_have_text('Size unknown')
                    expect(page.get_by_role('button',name='Download now')).to_be_enabled()
                    expect(page.get_by_role('button',name='Choose folder')).to_be_visible()
                    assert page.locator('footer').evaluate('el=>el.getBoundingClientRect().bottom<=innerHeight+1')
                else:
                    assert page.locator('.review-list section').evaluate('el=>el.clientHeight>=190'), (n,page.locator('.review-list section').bounding_box())
                if n>40:
                    assert page.evaluate('v2MountSamples[0].added<v2MountSamples.reduce((s,x)=>s+x.added,0)'), n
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
            # A hidden Source column must not leave a phantom track when a package header spans the visible columns.
            for width,height in [(500,400),(580,450),(760,480),(800,560),(920,700),(1024,690),(1280,720)]:
                page.set_viewport_size({'width':width,'height':height})
                page.goto(url+'/?mixed')
                group=page.locator('.v2-review-group')
                expect(group).to_have_count(1)
                regular=page.locator('#files tr:not(.v2-review-group):visible').first
                assert regular.evaluate('row=>Math.abs(row.cells[3].getBoundingClientRect().right-row.getBoundingClientRect().right)<3'), (width,height)
                assert group.evaluate('row=>Math.abs(row.cells[0].getBoundingClientRect().right-row.getBoundingClientRect().right)<3'), (width,height)
                assert page.locator('.review-list section').evaluate('el=>el.scrollWidth<=el.clientWidth+1'), (width,height)
                assert page.locator('.review-list section').evaluate('el=>el.clientHeight>110'), (width,height)
                assert page.locator('footer').evaluate('el=>el.getBoundingClientRect().bottom<=innerHeight+1'), (width,height)
                search=page.get_by_role('searchbox',name='Search in links')
                search.fill('course-assets.part13')
                expect(page.locator('.v2-review-member:visible')).to_have_count(1)
                page.locator('.v2-review-member:visible input').check()
                search.fill('')
                assert group.locator('input').evaluate('el=>el.indeterminate')
            page.set_viewport_size({'width':580,'height':450})
            page.goto(url+'/?mixed')
            member=page.locator('.v2-review-member input').first
            member.check()
            current_count=page.locator('.v2-review-subtotal').text_content()
            settings=page.get_by_role('button',name='Import settings')
            settings.press('Enter')
            expect(page.locator('.v2-review-dock')).to_be_visible()
            page.get_by_role('button',name='Choose download timing').click();page.get_by_role('menuitemradio',name='Add to queue').click()
            picker=page.get_by_role('combobox',name='Queue')
            if picker.evaluate("el=>CSS.supports('appearance:base-select')&&CSS.supports('selector(:open)')"):
                picker.press('Space')
                expect(page.locator('#queue-picker:open')).to_have_count(1)
                picker.press('Escape')
                expect(page.locator('#queue-picker:open')).to_have_count(0)
                expect(page.locator('.v2-review-dock')).to_be_visible()
                assert page.evaluate('calls')==[], 'Escape from queue options closed the import'
            page.keyboard.press('Escape')
            expect(settings).to_be_focused()
            expect(page.locator('.v2-review-dock')).to_be_hidden()
            page.set_viewport_size({'width':920,'height':700})
            expect(picker).to_be_visible()
            expect(member).to_be_checked()
            expect(page.locator('.v2-review-subtotal')).to_have_text(current_count)
            expect(page.locator('.v2-review-group input')).to_have_js_property('indeterminate',True)
            page.goto(url+'/?language=fa&theme=light')
            expect(page.locator('html')).to_have_attribute('dir','rtl')
            expect(page.locator('.source-cell .link').nth(1)).to_have_attribute('dir','ltr')
            page.set_viewport_size({'width':800,'height':560})
            if out:=os.environ.get('YWD_V2_CAPTURE_DIR'):
                path=Path(out);path.mkdir(parents=True,exist_ok=True)
                for width,height in [(500,400),(800,560),(920,700)]:
                    page.set_viewport_size({'width':width,'height':height})
                    page.goto(url+'/?mixed')
                    expect(page.locator('#primary')).to_have_text('Download now')
                    page.locator('#files tr:visible input').nth(1).check()
                    page.locator('#files tr:visible input').nth(6).check()
                    expect(page.get_by_role('button',name='Download 2 now')).to_be_enabled()
                    page.mouse.move(3,3)
                    # Compare settled optical states, not the native V2 checkmark transition mid-frame.
                    page.wait_for_function("""() => {
                      const ordinary = document.querySelector('#files tr:not(.v2-review-member):not(.v2-review-group) input:checked');
                      const member = document.querySelector('#files .v2-review-member input:checked');
                      return ordinary && member && !ordinary.disabled && !member.disabled
                        && getComputedStyle(ordinary).backgroundColor===getComputedStyle(member).backgroundColor
                        && getComputedStyle(member,'::after').opacity==='1';
                    }""")
                    page.screenshot(path=str(path/f'v2-native-browser-review-assets-{width}.png'))
                page.get_by_role('button',name='Choose download timing').click();page.get_by_role('menuitemradio',name='Add to queue').click()
                picker=page.get_by_role('combobox',name='Queue')
                picker.press('Space')
                if page.locator('#queue-picker:open').count():
                    page.screenshot(path=str(path/'v2-native-browser-review-queue-open-920.png'))
                picker.press('Escape')
                page.goto(url+'/?mixed&language=fa')
                expect(page.locator('html')).to_have_attribute('dir','rtl')
                page.locator('#files tr:visible input').nth(1).check()
                page.mouse.move(3,3)
                page.evaluate('() => new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
                page.screenshot(path=str(path/'v2-native-browser-review-farsi-920.png'))
            browser.close()
    finally:
        server.shutdown()
