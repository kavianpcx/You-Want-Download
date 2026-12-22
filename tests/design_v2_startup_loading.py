"""Controlled delayed history and Add confirmation tests against the actual frontend."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
import time
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler

BASE=Path(__file__).resolve().parents[1]
MOCK=BRIDGE+"""
const api=go.main.App, liveState=api.State;
window.initialRequests=[];
const items=Array.from({length:500},(_,j)=>({
 id:'history-'+j,fileName:'History item '+j+'.zip',url:'https://example.test/data/'+j,status:j===2?'paused':j===3?'queued':j%5===0?'error':'completed',downloaded:1000,total:1000
}));
const gate={};
const waitFor=name=>new Promise(resolve=>gate[name]=resolve);
api.InterfaceDesign=async()=>'v2';
api.ConfirmInterfaceDesignReady=async()=>{initialRequests.push('confirmed')};
let failNext=location.search.includes('fail');
api.OpenHistory=async()=>{
 initialRequests.push('open');
 if(failNext){failNext=false;throw new Error('test disk error')}
 await waitFor('first');
 const base=await liveState();
 return {...base,items:items.slice(0,32),token:'one',total:items.length};
};
api.HistoryPage=async(token,offset,limit)=>{
 initialRequests.push([offset,limit]);
 if(offset===32)await waitFor('tail');
 if(location.search.includes('identity')&&offset!==32)await waitFor('finish-'+offset);
 return {items:items.slice(offset,offset+limit),total:items.length};
};
api.CloseHistory=async token=>{initialRequests.push(['close',token])};
api.AddReviewedDownloads=async req=>{
 await waitFor('add');
 if(location.search.includes('add-fail'))throw new Error('Test directory not writable');
 const item={id:'known-new',fileName:'new-file.zip',url:req.urls[0],status:'queued',total:null};
 fixture.jobs=[item,...items];fixture.emit();
 return ['known-new'];
};
window.releaseGate=name=>{if(!gate[name])return false;const done=gate[name];delete gate[name];done();return true};
"""
def poll(page,expression):
    deadline=time.monotonic()+9
    while time.monotonic()<deadline:
        if page.evaluate(expression):return
        time.sleep(.035)
    raise AssertionError(expression)

with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    url=f'http://127.0.0.1:{server.server_port}/'
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1440,'height':900})
        page.add_init_script(MOCK)
        page.goto(url)
        expect(page.locator('.v2-history-placeholder')).to_be_visible()
        expect(page.locator('.v2-title-search')).to_be_enabled()
        expect(page.locator('#download-list')).to_have_attribute('aria-busy','true')
        expect(page.locator('#cnt-all')).to_have_text('—')
        for label in ('Pause all','Resume paused'):
            expect(page.locator('.v2-transfer-actions').get_by_role('button',name=label)).to_be_disabled()
        poll(page, "initialRequests.includes('confirmed')")
        page.locator('[data-view=updates]').click()
        expect(page.locator('#updates-screen')).to_be_visible()
        page.locator('[data-view=all]').click()
        page.locator('#search').fill('499.zip')
        expect(page.locator('.v2-history-placeholder')).to_be_visible()
        poll(page, "releaseGate('first')")
        poll(page, "initialRequests.some(r=>Array.isArray(r)&&r[0]===32)")
        expect(page.locator('.v2-history-placeholder')).to_be_visible()
        page.locator('#search').fill('')
        expect(page.locator('[data-id=history-0]')).to_be_visible()
        expect(page.locator('.v2-history-note')).to_have_text('Loading more downloads…')
        for label in ('Pause all','Resume paused'):
            expect(page.locator('.v2-transfer-actions').get_by_role('button',name=label)).to_be_disabled()
        page.locator('#new-download').click()
        page.locator('#add-url').fill('https://example.test/new-file.zip')
        page.locator('#paste-start').click()
        expect(page.locator('#add-dialog')).to_be_hidden()
        request = page.locator('.v2-add-request')
        expect(request).to_contain_text('Waiting for confirmation')
        expect(request.locator('bdi')).to_have_text('new-file.zip')
        expect(page.locator('#downloads-screen .v2-add-draft-row')).to_be_visible()
        expect(page.locator('#cnt-all')).to_have_text('—')
        expect(page.locator('[data-id=known-new]')).to_have_count(0)
        request_id = request.get_attribute('data-request-id')
        page.locator('#search').fill('499.zip')
        expect(page.locator('.main > .v2-add-request')).to_be_visible()
        expect(request).to_have_attribute('data-request-id', request_id)
        page.locator('#search').fill('')
        expect(page.locator('#downloads-screen .v2-add-draft-row')).to_be_visible()
        page.locator('[data-view=updates]').click()
        expect(page.locator('#updates-screen')).to_be_visible()
        poll(page, "releaseGate('add')")
        expect(page.locator('.v2-add-request')).to_be_hidden()
        expect(page.locator('#updates-screen')).to_be_visible()
        page.locator('[data-view=all]').click()
        expect(page.locator('[data-id=known-new]')).to_have_count(1)
        expect(page.locator('#cnt-all')).to_have_text('501')
        poll(page, "initialRequests.some(x=>x[0]==='close')")
        page.evaluate("releaseGate('tail')")
        expect(page.locator('#cnt-all')).to_have_text('501')
        expect(page.locator('#download-list')).to_have_attribute('aria-busy','false')
        for label in ('Pause all','Resume paused'):
            expect(page.locator('.v2-transfer-actions').get_by_role('button',name=label)).to_be_enabled()
        assert page.locator('#download-list .download-row').count()<60

        stable=browser.new_page(viewport={'width':1440,'height':900})
        stable.add_init_script(MOCK)
        stable.goto(url+'?identity')
        poll(stable,"releaseGate('first')")
        expect(stable.locator('[data-id=history-0]')).to_be_visible()
        poll(stable,"releaseGate('tail')")
        poll(stable,"initialRequests.filter(Array.isArray).length>=2")
        stable.evaluate("window.firstHistoryCard=document.querySelector('[data-id=history-0]')")
        until=time.monotonic()+9
        while stable.locator('#download-list').get_attribute('aria-busy')=='true' and time.monotonic()<until:
            stable.evaluate("initialRequests.filter(Array.isArray).forEach(([offset])=>releaseGate('finish-'+offset))")
            time.sleep(.035)
        expect(stable.locator('#cnt-all')).to_have_text('500')
        assert stable.evaluate("firstHistoryCard === document.querySelector('[data-id=history-0]')")

        error=browser.new_page(viewport={'width':800,'height':560})
        error.add_init_script(MOCK)
        error.goto(url+'?fail&add-fail')
        expect(error.locator('.v2-history-error')).to_contain_text('Could not load')
        expect(error.locator('.v2-history-placeholder')).to_have_count(0)
        for label in ('Pause all','Resume paused'):
            expect(error.locator('.v2-transfer-actions').get_by_role('button',name=label)).to_be_disabled()
        error.locator('.v2-history-error button').click()
        poll(error, "releaseGate('first')")
        poll(error, "releaseGate('tail')")
        expect(error.locator('#cnt-all')).to_have_text('500')
        error.locator('#new-download').click()
        error.locator('#add-url').fill('https://example.test/new-file.zip')
        error.locator('#paste-start').click()
        poll(error, "releaseGate('add')")
        expect(error.locator('.v2-add-request')).to_contain_text('Download request failed')
        error.locator('.v2-add-request button').first.click()
        expect(error.locator('#add-url')).to_have_value('https://example.test/new-file.zip')
        expect(error.locator('#paste-feedback')).to_contain_text('Test directory not writable')
        browser.close()
        print('PASS: asynchronous history, navigable shell, search before load, pending Add, authoritative reconciliation and failure retry')
