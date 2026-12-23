"""Renderer-only startup RPC counts and refresh behavior, not native performance."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
import time
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=r'''
fixture.jobs=Array.from({length:10000},(_,i)=>({id:'idle-'+i,fileName:'Idle fixture '+String(i).padStart(5,'0')+'.zip',status:'paused',url:'http://127.0.0.1:1/idle-'+i,total:16*1024*1024,downloaded:0,createdAt:'2026-01-01T10:00:00Z'}));
fixture.collections=[];
fixture.tags=[];
window.auditBridge=[];
const mark=name=>auditBridge.push(name);
Object.assign(window.go.main.App,{
 ListCollections:async()=>{mark('ListCollections');return fixture.collections},
 ListVirtualCollections:async()=>{mark('ListVirtualCollections');return []},
 ListDownloadTags:async()=>{mark('ListDownloadTags');return fixture.tags},
 ListDownloadCategories:async()=>{mark('ListDownloadCategories');return []},
 ListMediaJobs:async()=>{mark('ListMediaJobs');return []},
 ListMediaPresets:async()=>{mark('ListMediaPresets');return {presets:[],defaultId:''}},
 State:async()=>snapshot(),
 OpenHistory:async()=>({...snapshot(),items:fixture.jobs.slice(0,32),token:'idle',total:fixture.jobs.length}),
 HistoryPage:async(token,off,lim)=>({items:fixture.jobs.slice(off,off+lim),total:fixture.jobs.length}),
 CloseHistory:async()=>{},
});
const origTraffic=window.go.main.App.TrafficState;
window.go.main.App.TrafficState=async()=>{mark('TrafficState');return origTraffic()};
'''
COLLECTION_CALLS=('ListCollections','ListVirtualCollections','ListDownloadTags','ListDownloadCategories')
def counts(page):
    return {name:page.evaluate('(n)=>auditBridge.filter(x=>x===n).length',name) for name in (*COLLECTION_CALLS,'TrafficState')}
def wait_ready(page):
    deadline=time.monotonic()+35
    while not page.evaluate("performance.getEntriesByName('ywd-history-ready').length > 0"):
        if time.monotonic()>deadline:raise AssertionError('history not ready')
        page.wait_for_timeout(50)
def run(page,origin,interface,delay):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+FIXTURE+f"\nwindow.go.main.App.InterfaceDesign=async()=>{{if({delay})await new Promise(r=>setTimeout(r,{delay}));return '{interface}'}};window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
    page.goto(origin+'?existing')
    wait_ready(page)
    expect(page.locator('#next-traffic-mode')).to_be_visible()
    deadline=time.monotonic()+5
    while not all(counts(page).values()):
        if time.monotonic()>deadline:raise AssertionError(f'boot initialization missing: {counts(page)}')
        page.wait_for_timeout(50)
    # Both boot triggers have had time to execute.
    page.wait_for_timeout(500)
    expected={name:1 for name in (*COLLECTION_CALLS,'TrafficState')}
    assert counts(page)==expected,(interface,delay,counts(page))
    # Explicit navigation still requests fresh catalogue metadata.
    page.locator('[data-view=collections]').click()
    expect(page.get_by_text('No collections yet. Create one to organize your downloads.')).to_be_visible()
    expect(page.get_by_role('button',name='New collection')).to_be_visible()
    page.wait_for_timeout(200)
    assert all(counts(page)[name]==2 for name in COLLECTION_CALLS)
    page.get_by_role('button',name='New collection').click()
    page.get_by_role('textbox',name='Name',exact=True).fill('My fixture collection')
    page.get_by_role('button',name='Save collection').click()
    expect(page.locator('.next-collection-card').filter(has_text='My fixture collection')).to_be_visible()
    assert all(counts(page)[name]==3 for name in COLLECTION_CALLS)
    # A tag introduced while the user is elsewhere must appear on reopening,
    # even after the one-time boot catalogue guard was set.
    page.locator('[data-view=all]').click()
    page.evaluate("fixture.tags=[{name:'New fixture tag',jobIds:['idle-0']}]")
    page.locator('[data-view=collections]').click()
    card=page.locator('.next-collection-card').filter(has_text='New fixture tag')
    expect(card).to_contain_text('1 file')
    assert all(counts(page)[name]==4 for name in COLLECTION_CALLS)
    card.get_by_role('button',name='View downloads: New fixture tag',exact=True).click()
    expect(page.get_by_role('checkbox',name='Select Idle fixture 00000.zip',exact=True)).to_be_visible()
    expect(page.locator('#download-list .download-row')).to_have_count(1)
    print(f'PASS {interface}, native-bridge delay {delay}ms: one boot catalogue (4 RPCs) and one traffic state; explicit view/mutation refresh still works',flush=True)
if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        origin=f'http://127.0.0.1:{server.server_port}/'
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            for interface in ('original','v2'):
                for delay in (0,500):
                    page=browser.new_page(viewport={'width':1440,'height':900})
                    run(page,origin,interface,delay);page.close()
            browser.close()
