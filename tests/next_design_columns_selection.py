"""Original custom column geometry, persistence and scope (both renderer modes)."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
ROOT=Path(__file__).resolve().parents[1]
EVIDENCE=os.getenv('YWD_NEXT_PHASE2_SCREENSHOTS')
def capture(page,name):
    if EVIDENCE:
        target=Path(EVIDENCE)/name;target.parent.mkdir(parents=True,exist_ok=True);page.screenshot(path=target)
SEED='''
fixture.jobs[0].priority='high';fixture.jobs[0].createdAt='2026-01-03T11:30:00Z';fixture.jobs[0].speed=1000;
fixture.jobs[1].downloaded=35;fixture.jobs[1].total=100;
fixture.jobs[2].total=100;fixture.jobs[2].downloaded=100;
fixture.jobs.push({id:'extra',fileName:'Fourth.zip',url:'https://files.example/fourth.zip',status:'paused',downloaded:40,total:100,completedAt:''});
'''
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    url=f'http://127.0.0.1:{server.server_port}/?existing'
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
        page.add_init_script(BRIDGE+SEED+"window.go.main.App.InterfaceDesign=async()=>'original';")
        page.goto(url)
        expect(page.get_by_role('button',name='Customize table columns')).to_be_visible()
        page.get_by_role('button',name='Customize table columns').click();dialog=page.locator('#next-columns-dialog')
        expect(dialog).to_be_visible()
        s=dialog.locator('[data-column=size]');s.get_by_role('checkbox').uncheck()
        assert page.locator('.table-header .col-size').evaluate('e=>e.hasAttribute("data-next-column-hidden")')
        d=dialog.locator('[data-column=downloaded]');d.get_by_role('checkbox').check()
        exp=dialog.locator('[data-column=priority]');exp.get_by_role('checkbox').check()
        p=dialog.locator('[data-column=progress]');p.get_by_role('spinbutton').fill('240');p.get_by_role('spinbutton').press('Tab')
        p.get_by_role('button',name='Move Progress earlier').click()
        capture(page,'original-custom-columns-dialog.png')
        dialog.get_by_role('button',name='Done').click()
        capture(page,'original-custom-columns-wide.png')
        expect(page.locator('.table-header .col-size')).to_be_hidden()
        expect(page.locator('[data-id=older] .column-downloaded')).to_have_text('20 B')
        expect(page.locator('[data-id=older] .column-priority')).to_have_text('High')
        assert page.evaluate('''()=>{
            const h=document.querySelector('.table-header'),row=document.querySelector('[data-id=older]');
            const slots=e=>[...e.children].filter(x=>!x.hasAttribute('data-next-column-hidden')).map(x=>[x.getBoundingClientRect().left,x.getBoundingClientRect().width]);
            const a=slots(h),b=slots(row);return a.length===b.length&&a.every((x,i)=>Math.abs(x[0]-b[i][0])<2&&Math.abs(x[1]-b[i][1])<2)
        }''')
        grip=page.get_by_role('separator',name='Resize Progress column');old=page.locator('.col-progress').bounding_box()['width']; grip.press('ArrowRight');assert page.locator('.col-progress').bounding_box()['width']>old
        # Preferences persist across actual reload, including sorting on added headers.
        page.locator('.col-priority [data-sort]').click();page.reload()
        expect(page.locator('.col-priority')).to_have_attribute('aria-sort','ascending')
        expect(page.locator('.col-size')).to_be_hidden()
        expect(page.locator('[data-id=older] .column-priority')).to_have_text('High')
        def width_snapshot():
            return page.evaluate('''()=>{const l=document.querySelector('#download-list'),h=document.querySelector('.table-header'),row=document.querySelector('[data-id=older]');
                const list=l.getBoundingClientRect(), controls=row.querySelector('.row-controls').getBoundingClientRect();
                const cells=e=>[...e.children].filter(x=>getComputedStyle(x).display!=='none').map(x=>[x.className,x.getBoundingClientRect().width,x.scrollWidth,x.clientWidth]);
                return {scroll:l.scrollWidth,client:l.clientWidth,header:h.clientWidth,layout:getComputedStyle(row).gridTemplateColumns,
                    actionBounds:[controls.left,controls.right],listBounds:[list.left,list.right],columns:cells(row),headerColumns:cells(h)}
            }''')
        def fit(measured):
            assert measured['scroll']<=measured['client']+1 and measured['actionBounds'][0]>=measured['listBounds'][0]-1 and measured['actionBounds'][1]<=measured['listBounds'][1]+1,measured
        # Observe both immediate synchronous geometry (possibly preceding the
        # ResizeObserver callback) and geometry after the responsive update.
        for n in range(10):
            page.set_viewport_size({'width':1440,'height':900});page.evaluate('new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))')
            page.set_viewport_size({'width':800,'height':560});fit(width_snapshot())
            page.evaluate('new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))');fit(width_snapshot())
            expect(page.locator('.table-header .col-priority')).to_be_hidden()
            expect(page.locator('[data-id=older] .column-priority')).to_be_hidden()
        assert page.locator('#download-list').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
        capture(page,'original-custom-columns-compact.png')
        page.get_by_role('button',name='Customize table columns').click()
        expect(dialog.get_by_role('button',name='Done')).to_be_visible()
        dialog.get_by_role('button',name='Reset defaults').click();dialog.get_by_role('button',name='Done').click()
        expect(page.locator('.col-size')).to_be_visible();expect(page.locator('.col-priority')).to_be_hidden()
        assert page.locator('.table-header [aria-sort]').count()==0
        page.close()
        for mode in ('original','v2'):
            page=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
            page.add_init_script(BRIDGE+SEED+f"window.go.main.App.InterfaceDesign=async()=>'{mode}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
            page.goto(url);expect(page.locator('#download-list [data-id=older]')).to_be_visible()
            page.locator('#download-list [data-id=older] .row-select').check()
            page.locator('#download-list [data-id=failed] .row-select').check()
            expect(page.locator('#selection-count')).to_have_text('2 selected')
            page.locator('#search').fill('Existing.zip') if mode=='original' else page.locator('#search').evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}))}",'Existing.zip')
            expect(page.locator('#selection-count')).to_contain_text('1 hidden by filters')
            capture(page,mode+'-hidden-selection.png')
            expect(page.locator('#select-visible')).to_be_checked()
            page.locator('#action-pause').click()
            assert page.evaluate("fixture.calls.filter(c=>c[0]==='pause')")==[['pause','older']]
            page.locator('#search').fill('nonexistent') if mode=='original' else page.locator('#search').evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}))}",'nonexistent')
            expect(page.locator('#selection-count')).to_contain_text('2 hidden by filters')
            assert page.locator('#action-resume').is_disabled()
            if mode=='original':page.locator('#next-clear-selection').click()
            else:page.get_by_role('button',name='Clear selection').click()
            page.locator('#search').evaluate('e=>{e.value="";e.dispatchEvent(new Event("input",{bubbles:true}))}')
            expect(page.locator('#search')).to_have_value('')
            assert page.locator('#download-list input.row-select:checked').count()==0
            # Failed data remains a static retained indicator, not active animation.
            failed=page.locator('#download-list [data-id=failed]');expect(failed).to_have_attribute('data-v2-progress' if mode=='v2' else 'data-original-progress','retained')
            expect(failed.locator('.bar-track')).to_be_visible()
            if mode=='v2':
                page.set_viewport_size({'width':800,'height':560});failed.press('Enter');expect(page.locator('#details')).to_be_visible()
                assert page.locator('.table-wrap').evaluate('e=>e.inert&&getComputedStyle(e).visibility==="hidden"')
                assert page.locator('#details').bounding_box()['width']>600
                assert page.locator('#details').evaluate('e=>Math.abs(e.getBoundingClientRect().top-e.parentElement.getBoundingClientRect().top)<=1')
                capture(page,'v2-compact-inspector.png')
                page.keyboard.press('Escape');expect(page.locator('#details')).to_be_hidden()
                expect(failed).to_be_focused();assert page.locator('.table-wrap').evaluate('e=>!e.inert')
            page.close()
        browser.close()
    print('PASS: Original column visibility/order/width/reset/reload/sort; scope-visible selection, hidden disclosure and safe bulk; retained failed data; V2 compact inspector close/focus')
