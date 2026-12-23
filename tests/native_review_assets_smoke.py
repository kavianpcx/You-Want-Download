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
        if path.startswith('/application-brand-') and path.endswith('.svg') or path in ('/theme-tokens.css','/application-brand.css','/application-brand.png','/pink-brand.svg','/pink-pointer.svg','/design-v2.css','/design-v2-system.css','/design-v2-scrollbars.css',
                    '/locale-copy.js','/design-v2-locales.js','/next-locales.js','/localization.js','/file-icons.js','/folder-organization.js'):
            return str(ROOT/'frontend'/'dist'/path.lstrip('/'))
        return super().translate_path(path)

BRIDGE = """

window.calls=[];
window.iconCalls=[];
const png='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGPQyfv/HwAE/AKZA3hCDgAAAABJRU5ErkJggg==';
const mixed=new URLSearchParams(location.search).has('mixed'), mixedNames=[
 ...Array.from({length:45},(_,i)=>'part-'+i+'.RAR'),'archive.zip','notes.txt','index.html','other.ywdunknown'
];
const releaseIcons={};
window.resolvers=releaseIcons;
window.go={main:{NativeReviewWindow:{
Review: async()=> location.search.includes('group') ? ({links:['https://origin.test/archive.part1.rar','https://origin.test/archive.part2.rar','https://origin.test/file.zip'],previewNames:['archive.part1.rar','archive.part2.rar','file.zip'],theme:'classic',queues:[]}) : mixed ? await new Promise(resolve=>window.releaseReview=()=>resolve({links:mixedNames.map(n=>'https://origin.test/'+n),previewNames:mixedNames,theme:'light',queues:[]})) : ({theme:new URLSearchParams(location.search).get('theme')||'cute',links:location.search.includes('many')?Array.from({length:20},(_,i)=>'https://origin.test/part'+(i+1)+'.rar'):['https://origin.test/path/','https://origin.test/index.html','https://origin.test/view#anchor','https://origin.test/files.rar?token=abc','https://origin.test/fetch/?id=7','https://origin.test/a.png','https://origin.test/installer.exe'],previewNames:location.search.includes('many')?Array.from({length:20},(_,i)=>'part'+(i+1)+'.rar'):['path','index.html','view','files.rar','fetch','a.png','installer.exe'],directory:'C:/Downloads',queues:location.search.includes('empty')?[]:[{id:'work',name:'Work'},...(location.search.includes('choices')?[{id:'later',name:'Later files'}]:[])]}),
ChooseFolder: async()=> 'C:/Videos',
FileTypeIcon: async ext=>{
 iconCalls.push(ext);
 if(mixed)return await new Promise(resolve=>releaseIcons[ext]=()=>resolve(ext==='ywdunknown'?'':png));
 return ext==='exe'&&location.search.includes('choices')?png:'';
},
Confirm: async x=>{calls.push(x);if(calls.length===1)throw Error(location.search.includes('duplicates')?'YWD_DUPLICATE:-':'Folder is not writable')},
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
        expect(page.locator("tbody tr").filter(has_text="installer.exe").locator('.type[data-kind="program"] svg')).to_be_visible()
        page.get_by_role('checkbox',name='Hide HTML and web pages').uncheck()
        assert not page.get_by_role('checkbox',name='index.html',exact=False).is_checked()
        page.get_by_role('checkbox',name='index.html',exact=False).check()
        page.get_by_role('checkbox',name='Hide HTML and web pages').check()
        assert page.locator('#files input').nth(1).is_checked()
        expect(page.locator('#selection-count')).to_have_text('1 selected · 1 hidden selected')
        expect(page.get_by_role('button',name='Download now')).to_be_visible()
        for name in ('Cancel', 'Download now'):
            button = page.get_by_role('button', name=name)
            expect(button).to_have_attribute('title', name)
            expect(button).to_have_text(name)
            expect(button.locator('svg:visible')).to_be_visible()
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
        page.get_by_role('button',name='Choose download timing').click();page.get_by_role('menuitemradio',name='Add to queue').click()
        assert page.locator('footer').evaluate('el=>el.getBoundingClientRect().bottom<=innerHeight+1')
        expect(page.locator('#queue-picker')).to_be_visible()
        assert page.locator('section[aria-label="Browser links"]').evaluate('e=>e.scrollWidth>e.clientWidth')
        assert page.locator('#queue-picker').evaluate("e=>getComputedStyle(e).appearance") in ('none','base-select')
        assert page.locator('#hide-nav').is_checked()
        assert not page.locator('#queue-picker').is_disabled()
        queued_action = page.get_by_role('button', name='Add 4 to Work')
        expect(queued_action).to_have_attribute('title', 'Add 4 to Work')
        expect(queued_action.locator('#queue-icon')).to_be_visible()
        expect(queued_action.locator('#start-icon')).to_be_hidden()
        page.get_by_role('button', name='Cancel').focus()
        page.keyboard.press('Tab')
        expect(queued_action).to_be_focused()
        assert queued_action.evaluate("el => getComputedStyle(el, '::after').content") == '"Add 4 to Work"'
        page.get_by_role('button',name='Add 4 to Work').click()
        expect(page.locator('#feedback')).to_have_text('Folder is not writable')
        assert page.evaluate('(({operationId,...r})=>r)(calls[0])')==dict(action='queue',picked=[1,3,4,6],directory='C:/Videos',queueId='work')
        page.get_by_role('button',name='Add 4 to Work').click()
        page.wait_for_function("calls[2] === 'closed'")
        assert all('127.0.0.1' in x for x in requested), requested
        page.goto(f'http://127.0.0.1:{server.server_port}/?group')
        group=page.locator('.v2-review-group input')
        expect(group).to_have_count(1)
        group.check()
        expect(page.locator('.v2-review-member input:checked')).to_have_count(2)
        search=page.get_by_role('searchbox',name='Search in links')
        search.fill('part2')
        expect(page.locator('.v2-review-member:visible')).to_have_count(1)
        page.get_by_role('checkbox', name='Select all visible').uncheck()
        expect(page.locator('.v2-review-member input:checked')).to_have_count(1)
        expect(page.locator('#selection-count')).to_have_text('1 selected · 1 hidden selected')
        search.fill('')
        assert group.evaluate('el=>el.indeterminate')
        page.goto(f'http://127.0.0.1:{server.server_port}/?duplicates')
        page.get_by_role('checkbox', name='files.rar', exact=False).check()
        page.get_by_role('button', name='Download now').click()
        expect(page.locator('#duplicate-cancel')).to_be_focused()
        page.locator('#duplicate-keep').click()
        page.wait_for_function("calls[2] === 'closed'")
        assert page.evaluate('calls[1].duplicateAction') == 'keep'
        palettes={}
        for theme in ['classic','cinema','light','cute','matrix','black']:
            page.goto(f'http://127.0.0.1:{server.server_port}/?theme={theme}&choices')
            page.get_by_role('button',name='Choose download timing').click();page.get_by_role('menuitemradio',name='Add to queue').click()
            queue = page.get_by_role('combobox', name='Queue')
            queue.select_option('later')
            assert queue.input_value() == 'later'
            if queue.evaluate("el => getComputedStyle(el).appearance") == 'base-select':
                expect(queue.locator('selectedcontent')).to_have_text('Later files')
                for width, height in ((500, 400), (860, 535)):
                    page.set_viewport_size({"width": width, "height": height})
                    assert queue.evaluate("""el => {
                        const content = el.querySelector('selectedcontent');
                        const range = document.createRange();
                        range.selectNodeContents(content);
                        const text = range.getBoundingClientRect(), field = el.getBoundingClientRect();
                        return text.width > 0 && Math.abs(
                            (text.left + text.width / 2) - (field.left + field.width / 2)) <= 1;
                    }"""), (theme, width, 'selected queue text is not centered')
                page.set_viewport_size({"width": 500, "height": 400})
            for selector, size in (('header .review-mark img:visible', 40),
                                   ('#files .type[data-kind="archive"] svg', 22),
                                   ('#files .type[data-kind="program"] img', 25)):
                art = page.locator(selector).first.bounding_box()
                assert art and art['width'] == art['height'] == size, (theme, selector, art)
            expect(page.locator('#hidden-count')).to_have_text('3 links hidden')
            bg=page.locator('html').evaluate('el=>getComputedStyle(el).backgroundColor')
            action=page.locator('#primary').evaluate('el=>getComputedStyle(el).backgroundColor')
            palettes[theme]=(bg,action)
        assert len(set(palettes.values()))==6,palettes
        assert palettes['cute'][0]=='rgb(33, 27, 34)',palettes
        page.goto(f'http://127.0.0.1:{server.server_port}/?empty')
        expect(page.locator('#queue-hint')).to_have_text('Create a queue in Queues first.')
        expect(page.locator('#queue-hint')).to_be_hidden()
        page.get_by_role('button',name='Choose download timing').click();page.get_by_role('menuitemradio',name='Add to queue').click()
        expect(page.locator('#queue-hint')).to_be_visible()
        expect(page.locator('#primary')).to_be_disabled()
        page.goto(f'http://127.0.0.1:{server.server_port}/?many')
        rows=page.locator('#files tr')
        expect(rows).to_have_count(20)
        viewport=page.locator('section[aria-label="Browser links"]')
        assert viewport.evaluate('e=>e.scrollHeight>e.clientHeight')
        assert viewport.evaluate("""el => {
            const css = getComputedStyle(el);
            return css.scrollbarWidth === 'thin' && css.scrollbarColor !== 'auto';
        }""")
        footer=page.locator('footer')
        bottom=footer.bounding_box()
        primary_before=page.locator('#primary').bounding_box()
        line_height=page.locator('#primary .review-action-caption').evaluate('el=>parseFloat(getComputedStyle(el).lineHeight)')
        assert bottom['y']+bottom['height']<=400
        def assert_footer_reachable():
            # The queue caption can wrap differently with platform fonts; its
            # footer height may change. The bottom and horizontal anchors must
            # remain stable, the list/options must not overlap it, and every
            # footer control must remain entirely visible and hit-testable.
            geometry=footer.bounding_box()
            assert abs(geometry['y']+geometry['height']-bottom['y']-bottom['height'])<=1, (bottom,geometry)
            assert abs(geometry['x']-bottom['x'])<=1 and abs(geometry['width']-bottom['width'])<=1, (bottom,geometry)
            assert abs(geometry['height']-bottom['height'])<=line_height+2, (bottom,geometry)
            assert abs(page.locator('#primary').bounding_box()['height']-primary_before['height'])<=line_height+2, primary_before
            assert footer.evaluate("""el => {
                const f=el.getBoundingClientRect(), within=(r,p)=>r.top>=p.top-1 && r.left>=p.left-1 && r.right<=p.right+1 && r.bottom<=p.bottom+1;
                const bounds={top:0,left:0,right:innerWidth,bottom:innerHeight};
                const options=document.querySelector('.review-options').getBoundingClientRect();
                const list=document.querySelector('.review-list').getBoundingClientRect();
                const controls=[...el.querySelectorAll('.review-selection,#cancel,#primary,[aria-label="Choose download timing"]')];
                return within(f,bounds) && list.height>=78-1 && list.bottom<=options.top+1 && options.bottom<=f.top+1 &&
                    controls.every(node=>{
                        const r=node.getBoundingClientRect(),hit=document.elementFromPoint((r.left+r.right)/2,(r.top+r.bottom)/2);
                        return within(r,bounds) && r.left>=f.left-1 && r.right<=f.right+1 && r.top>=f.top-1 && r.width>0 && r.height>0 && node.contains(hit) && node.scrollHeight<=node.clientHeight+1 && node.scrollWidth<=node.clientWidth+1;
                    }) && controls.every((node,i)=>i===0||controls[i-1].getBoundingClientRect().right<=node.getBoundingClientRect().left+1);
            }"""), geometry
        assert_footer_reachable()
        page.get_by_role('button',name='Choose download timing').click();page.get_by_role('menuitemradio',name='Add to queue').click()
        assert_footer_reachable()
        expect(page.locator('.queue-field > .inline')).to_be_hidden()
        assert page.locator('#queue-picker').evaluate("e=>getComputedStyle(e).textAlignLast")=='center'
        assert page.locator('#queue-picker').evaluate("e=>[e,e.querySelector('selectedcontent'),...e.options].filter(Boolean).every(x=>getComputedStyle(x).fontWeight==='400')")
        heading_x=page.locator('#queue-options > span').first.bounding_box()
        control_x=page.locator('#queue-picker').bounding_box()
        assert abs((heading_x['x']+heading_x['width']/2)-(control_x['x']+control_x['width']/2))<=1
        # Exercise the actual customizable select on a compact review window.
        picker=page.locator('#queue-picker')
        if picker.evaluate("e=>getComputedStyle(e).appearance === 'base-select'"):
            picker.click()
            assert picker.evaluate("e=>e.matches(':open')")
            dropdown_top=picker.locator('option').first.bounding_box()['y']
            button=picker.bounding_box()
            assert dropdown_top >= button['y']+button['height'], (dropdown_top,button)
            page.keyboard.press('Escape')
            assert not picker.evaluate("e=>e.matches(':open')")
        viewport.evaluate('e=>e.scrollTop=e.scrollHeight')
        assert viewport.evaluate('e=>e.scrollTop>0')
        assert_footer_reachable()

        page.goto(f'http://127.0.0.1:{server.server_port}/?mixed')
        expect(page.get_by_role('heading',name='Review browser downloads')).to_be_visible()
        expect(page.get_by_role('button',name='Cancel')).to_be_enabled()
        expect(page.locator('#review-loading')).to_be_visible()
        expect(viewport).to_have_attribute('aria-busy','true')
        expect(page.locator('#primary')).to_be_disabled()
        assert page.evaluate('iconCalls.length')==0
        page.evaluate('releaseReview()')
        expect(page.locator('#review-loading')).to_have_count(0)
        expect(viewport).to_have_attribute('aria-busy','false')
        expect(page.locator('#files tr')).to_have_count(49)
        page.get_by_role('checkbox',name='Hide HTML and web pages').uncheck()
        page.get_by_role('checkbox',name='Select all visible').check()
        expect(page.get_by_role('button',name='Download 49 now')).to_be_enabled()
        assert page.evaluate('iconCalls')==['rar','zip','txt'], 'Only three concurrent icon requests'
        assert page.locator('#files .type[data-icon-state=pending]').count()==49
        page.evaluate("['rar','zip','txt'].forEach(ext=>resolvers[ext]())")
        page.wait_for_function("() => !!resolvers.html && !!resolvers.ywdunknown")
        page.evaluate("['html','ywdunknown'].forEach(ext=>resolvers[ext]())")
        expect(page.locator('#files .type img')).to_have_count(48)
        expect(page.locator('#files .type svg')).to_have_count(1)
        expect(page.get_by_role('checkbox',name='index.html')).to_be_visible()
        expect(page.locator('#files tr').filter(has_text='index.html').locator('img')).to_be_visible()
        assert page.evaluate('iconCalls')==['rar','zip','txt','html','ywdunknown']
        assert all('127.0.0.1' in x for x in requested), requested

    server.shutdown()
print('PASS: native review assets filter, no fetch, explicit selection, folder and named queue, correction and close')
