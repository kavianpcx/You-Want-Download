"""Measure shipped V2 control geometry with the real JS UI and a local bridge.
This is Chromium component preflight, not a packaged Windows result.
"""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from everyday_ui_smoke import BRIDGE, QuietHandler

BASE=Path(__file__).resolve().parents[1]
EDGE=8

def viewport_contains(box,width,height):
    assert box, "No element box"
    eps=1
    assert box['x']>=EDGE-eps and box['x']+box['width']<=width-EDGE+eps, box
    assert box['y']>=EDGE-eps and box['y']+box['height']<=height-EDGE+eps, box

with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),
            ignore_default_args=['--hide-scrollbars'],args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':800,'height':560},reduced_motion='reduce')
        page.add_init_script(BRIDGE+"""
        go.main.App.InterfaceDesign=async()=>'v2';
        go.main.App.ConfirmInterfaceDesignReady=async()=>{};
        const read=go.main.App.State;
        go.main.App.State=async(...args)=>({...await read(...args),
          queues:Array.from({length:20},(_,i)=>({id:'review-'+i,name:'Queue with a long title '+i}))});
        """)
        page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
        rail=page.locator('.v2-rail-shell')
        expect(rail).to_be_visible()
        assert page.locator('.v2-window-bar').bounding_box()['height']==48
        assert page.locator('.v2-global-status').bounding_box()['height']<=32
        assert rail.bounding_box()['width']==60

        filter_button=page.get_by_role('button',name='Filter and sort')
        filter_button.click()
        trigger=page.locator('#file-type-control .select-trigger')
        trigger.press('ArrowDown')
        popup=page.locator('#'+trigger.get_attribute('aria-controls'))
        expect(popup).to_be_visible()
        viewport_contains(popup.bounding_box(),800,560)
        assert 32<=popup.get_by_role('option').first.bounding_box()['height']<=36
        assert popup.evaluate("(p)=>getComputedStyle(p,'::-webkit-scrollbar').width")=='8px'
        assert popup.evaluate("(p)=>getComputedStyle(p).right") != '0px'

        page.locator('html').evaluate("(html)=>html.dir='rtl'")
        page.set_viewport_size({'width':1024,'height':690})
        expect(popup).to_be_visible()
        viewport_contains(popup.bounding_box(),1024,690)
        assert abs((popup.bounding_box()['x']+popup.bounding_box()['width'])
                 -(trigger.bounding_box()['x']+trigger.bounding_box()['width']))<=1
        trigger.press('Escape')
        expect(trigger).to_be_focused()
        page.locator('html').evaluate("(html)=>html.dir='ltr'")

        for theme in ['classic','cinema','light','cute','matrix','black']:
            page.locator('html').evaluate("(html,theme)=>html.dataset.theme=theme",theme)
            trigger.press('ArrowDown')
            expect(popup).to_be_visible()
            assert popup.evaluate("""p=>{
                    const reference=document.createElement('span');
                    reference.style.backgroundColor='var(--v2-floating,var(--v2-elevated))';
                    p.append(reference);
                    const same=getComputedStyle(p).backgroundColor===getComputedStyle(reference).backgroundColor;
                    reference.remove();
                    return same;
                }"""),theme
            trigger.press('Escape')
        page.locator('html').evaluate("(html)=>html.dataset.theme='classic'")
        filter_button.click()

        row=page.locator('#download-list [data-id]').first
        row.dispatch_event('contextmenu',{'clientX':1021,'clientY':687,'button':2})
        menu=page.locator('#download-context')
        expect(menu).to_be_visible()
        viewport_contains(menu.bounding_box(),1024,690)
        properties=menu.get_by_role('menuitem',name='Download properties…',exact=True)
        expect(properties).to_have_attribute('aria-keyshortcuts','Alt+Enter')
        assert properties.locator('kbd').text_content()=='Alt+Enter'
        page.set_viewport_size({'width':800,'height':560})
        expect(menu).to_be_visible()
        viewport_contains(menu.bounding_box(),800,560)
        properties.press('Escape')
        expect(row).to_be_focused()
        expect(menu).to_be_hidden()

        page.set_viewport_size({'width':1440,'height':900})
        queue_region=page.locator('.v2-sidebar-queues')
        expect(queue_region).to_be_visible()
        assert queue_region.evaluate('(q)=>q.scrollHeight>q.clientHeight')
        queue_region.evaluate('(q)=>q.scrollTop=q.scrollHeight')
        q=queue_region.get_by_role('button',name='Queue with a long title 19',exact=True)
        expect(q).to_be_in_viewport()
        expect(rail.get_by_role('button',name='Settings')).to_be_in_viewport()
        q.focus()
        page.evaluate("""() => {
            const job=state.items[0];
            job.queueId='review-19';
            window.ywdDesignV2UpdateShell();
        }""")
        expect(q).to_be_focused()
        expect(q.locator('.nav-number')).to_have_text('1')
        browser.close()
    server.shutdown()
print('PASS: V2 48/30px compact chrome, scrollbar width, six themed dropdowns, RTL anchoring, context resize/focus and queue rail stability.')
