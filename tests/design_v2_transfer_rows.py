"""Controlled Chromium UI regression. Not native Windows evidence or a network benchmark."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright
from everyday_ui_smoke import BRIDGE, QuietHandler

BASE=Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1440,'height':900})
        page.add_init_script(BRIDGE+"""
window.go.main.App.InterfaceDesign=async()=>'v2';
window.go.main.App.ConfirmInterfaceDesignReady=async()=>{};
""")
        page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
        page.wait_for_function('window.ywdV2Downloads')
        page.evaluate("""() => {
            const job=(id,status,downloaded,total,extra={})=>({
                id,fileName:id+'.bin',url:'https://example.test/'+id,status,downloaded,total,speed:360000,...extra});
            fixture.jobs=[
                job('steady','downloading',2097152,16000000,{parts:[{start:0,end:5242879},{start:5242880,end:15999999}]}),
                job('unknown','downloading',10000,null),
                job('paused-empty','paused',0,16000000),
                job('paused-kept','paused',1700000,16000000),
                job('queue-empty','queued',0,16000000),
                job('queue-kept','queued',700000,16000000),
                job('held-kept','queued',1000000,16000000,{queueHeld:true}),
                job('done','completed',16000000,16000000),
                job('failed','error',1000000,16000000,{error:'network timeout'}),
                job('archive-a','downloading',1500,null,{fileName:'Sample.part01.rar'}),
                job('archive-b','queued',0,10000,{fileName:'Sample.part02.rar'})
            ];
            fixture.emit();
        }""")
        row=lambda id: page.locator(f'#download-list [data-id="{id}"]')
        for id,kind in {'steady':'active','unknown':'indeterminate','paused-empty':'none',
                        'paused-kept':'retained','queue-empty':'none','queue-kept':'retained',
                        'held-kept':'retained','done':'none','failed':'none'}.items():
            expect(row(id)).to_have_attribute('data-v2-progress',kind)
            bar=row(id).locator('.bar-track')
            assert (bar.evaluate("e=>getComputedStyle(e).visibility")==('hidden' if kind=='none' else 'visible')), id
        assert row('unknown').locator('.bar-track').get_attribute('aria-valuenow') is None
        expect(row('unknown').locator('.v2-row-stats strong')).to_have_text('—')
        package=page.locator('.v2-package-row')
        expect(package).to_have_attribute('data-v2-progress','package')
        assert package.locator('progress').first.get_attribute('value') is None
        expect(package.locator('progress').nth(1)).to_have_attribute('data-kind','none')
        header=page.locator('#select-visible')
        expect(header).not_to_be_checked()
        steady_mark=row('steady').locator('.row-select')
        steady_mark.click()
        assert header.evaluate('el=>el.indeterminate')
        assert header.evaluate("el=>getComputedStyle(el,'::before').content==='none'")
        assert steady_mark.evaluate("el=>getComputedStyle(el,'::before').content==='none'")
        assert header.evaluate("el=>getComputedStyle(el,'::after').maskImage")!=steady_mark.evaluate("el=>getComputedStyle(el,'::after').maskImage")
        header.click()
        expect(header).to_be_checked()
        expect(header).to_have_attribute('title','Deselect all visible downloads')
        header.focus()
        page.keyboard.press('Space')
        expect(header).not_to_be_checked()
        expect(header).to_have_attribute('title','Select all visible downloads')
        page.locator('#search').fill('steady')
        expect(row('unknown')).to_have_count(0)
        header.click()
        expect(steady_mark).to_be_checked()
        page.locator('#search').fill('')
        expect(row('unknown').locator('.row-select')).not_to_be_checked()
        page.locator('#search').fill('no-match-for-any-download')
        expect(header).to_be_disabled()
        page.locator('#search').fill('')
        steady_mark.focus()
        result=page.evaluate("""() => {
            const selector=id=>document.querySelector('[data-id="'+id+'"]');
            const steady=selector('steady'), track=steady.querySelector('.bar-track');
            const before=track.firstChild.style.width, selected=steady.getAttribute('aria-selected');
            const original=fixture.jobs.find(j=>j.id==='steady'), neighbor=fixture.jobs.find(j=>j.id==='paused-empty');
            original.downloaded+=500000;original.speed=1;
            neighbor.status='completed';neighbor.downloaded=neighbor.total;
            fixture.emit();
            return [steady===selector('steady'),track===selector('steady').querySelector('.bar-track'),
              selected,steady.getAttribute('aria-selected'),document.activeElement===steady.querySelector('.row-select'),
              parseFloat(track.firstChild.style.width)>parseFloat(before)];
        }""")
        assert result==[True,True,'true','true',True,True], result
        # Speed sorting must retain the actual progress nodes and focus.
        page.locator('.v2-secondary-trigger').click()
        page.locator('[data-filter-section=sort] [data-value=speed]').click()
        page.keyboard.press('Escape')
        steady_mark.focus()
        assert page.evaluate("""() => {
            const rail=id=>document.querySelector('[data-id="'+id+'"] .bar-track');
            const steady=rail('steady'), unknown=rail('unknown');
            const before=steady.closest('.download-row').previousElementSibling;
            fixture.jobs.find(j=>j.id==='steady').speed=1000000;
            fixture.jobs.find(j=>j.id==='unknown').total=500000;
            fixture.emit();
            return steady===rail('steady') && unknown===rail('unknown') &&
              unknown.hasAttribute('aria-valuenow') &&
              steady.closest('.download-row').previousElementSibling!==before &&
              document.activeElement===steady.closest('.download-row').querySelector('.row-select');
        }""")
        row('steady').click()
        segments=page.locator('.v2-details-tabs button',has_text='Segments')
        expect(segments).to_be_visible()
        segments.click()
        first=page.locator('.v2-transfer-segments > li').first
        expect(first.locator('.v2-segment-id')).to_have_text('Segment 1')
        expect(first.locator('.v2-segment-offset').first).to_have_attribute('title','0 B')
        expect(first.locator('.v2-segment-offset').last).to_have_attribute('title','5,242,879 B')
        expect(first.locator('.v2-segment-size')).to_have_attribute('title','5,242,880 B')
        for width,height in [(800,560),(1024,690),(1280,720),(1280,800),(1366,768),(1440,900),(1920,1080)]:
            page.set_viewport_size({'width':width,'height':height})
            assert first.evaluate("el=>el.scrollWidth===el.clientWidth"), (width, height)
        details=page.locator('#details')
        page.locator('#close-details').click()
        package.locator('.v2-package-title button').click()
        row('archive-a').click()
        expect(details).to_be_visible()
        page.locator('.v2-details-tabs button',has_text='Parts').click()
        expect(page.locator('.v2-details-parts button')).to_have_count(2)
        print('PASS: V2 checkbox appearance/keyboard/filter scope, 9 transfer states, per-identity row update, package/segment distinction and 7 client widths (Chromium).')
        browser.close()
