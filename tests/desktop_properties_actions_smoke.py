"""Property availability and safe single-id dispatch in both desktop designs."""
import os
from functools import partial
from pathlib import Path
from http.server import ThreadingHTTPServer
from threading import Thread

from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import QuietHandler, BRIDGE

ROOT=Path(__file__).resolve().parents[1]/'frontend'/'dist'
MORE=r"""
const completed=fixture.jobs.find(j=>j.id==='complete');
const folder=['C:', 'Downloads'].join(String.fromCharCode(92));
const target=name=>[folder,name].join(String.fromCharCode(92));
Object.assign(completed,{directory:folder,target:target('Complete.zip'),total:42,downloaded:42,queueId:'type-queue',sha256:'a'.repeat(64),createdAt:'2026-01-02T10:00:00Z'});
fixture.jobs.push({...completed,id:'missing',fileName:'Missing.zip',target:target('Missing.zip')});
const app=window.go.main.App;
const initialState=app.State;
app.State=async(...args)=>({...await initialState(...args),queues:[{id:'type-queue',name:'Fixture queue گزارش'}]});
app.InterfaceDesign=async()=>location.search.includes('native-v2')?'v2':'original';
app.CompletedFileActions=async id=>{fixture.calls.push(['can-show',id]);return {fileExists:id==='complete',windowsProperties:id==='complete'}};
app.OpenFile=async id=>{fixture.calls.push(['open-file',id]);return null};
app.ShowWindowsProperties=async id=>{fixture.calls.push(['show-win',id]);return null};
window.runtime.ClipboardSetText=async path=>{fixture.calls.push(['copied',path]);return true};
"""

def run(browser, url, v2):
    page=browser.new_page(viewport={'width':1440,'height':900})
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.add_init_script(BRIDGE+MORE)
    page.goto(url+'?existing'+('&native-v2' if v2 else ''))
    row=lambda name:page.locator('.download-row').filter(has_text=name)
    prop=page.locator('#download-properties')
    menu=page.locator('#download-context')
    shell=lambda where:where.get_by_role('menuitem' if where==menu else 'button',name='Windows Properties…',exact=True)
    row('Complete.zip').click(button='right')
    expect(shell(menu)).to_be_visible()
    expect(menu.get_by_role('menuitem',name='Open file',exact=True)).to_be_visible()
    shell(menu).click()
    expect(menu).to_be_hidden()
    assert page.evaluate("fixture.calls.filter(x=>x[0]==='show-win')")==[['show-win','complete']]
    row('Complete.zip').click(button='right')
    menu.get_by_role('menuitem',name='Copy destination path').click()
    assert page.evaluate("fixture.calls.find(x=>x[0]==='copied')[1]")==r'C:\Downloads\Complete.zip'
    row('Complete.zip').focus()
    page.keyboard.press('Alt+Enter')
    expect(prop).to_be_visible()
    expect(prop.locator('#properties-identity-name')).to_have_text('Complete.zip')
    expect(prop.locator('#properties-transfer')).to_contain_text('42 B / 42 B')
    facts=prop.locator('#properties-facts' if v2 else '#properties-transfer')
    expect(facts).to_contain_text('Date added')
    expect(facts).to_contain_text('.ZIP')
    expect(facts).to_contain_text('Fixture queue گزارش')
    if v2:
        expect(prop.locator('#properties-progress')).to_have_js_property('value',1)
        expect(prop.locator('#properties-diagnostics')).to_be_hidden()
    prop.get_by_text('Advanced' if v2 else 'File path and checksum',exact=True).click()
    diagnostics=prop.locator('#properties-diagnostics' if v2 else '#properties-transfer')
    expect(diagnostics).to_be_visible()
    expect(diagnostics).to_contain_text('Configured default connections')
    expect(prop.locator('#properties-technical-path')).to_have_text(r'C:\Downloads\Complete.zip')
    expect(prop.locator('#properties-technical-checksum')).to_have_text('a'*64)
    prop.get_by_role('button',name='Copy file name').click()
    assert page.evaluate("fixture.calls.filter(x=>x[0]==='copied').at(-1)[1]")=='Complete.zip'
    expect(shell(prop)).to_be_visible()
    page.keyboard.press('Escape')
    if v2:
        page.set_viewport_size({'width':800,'height':560})
        row('Complete.zip').click()
        inspector=page.locator('#details')
        expect(inspector.get_by_role('heading',name='File information')).to_be_visible()
        # This completed single-file fixture has no archive siblings or recorded
        # byte ranges. Multipart navigation is covered by design_v2_downloads.py.
        expect(inspector.locator('.v2-details-tabs button',has_text='Parts')).to_be_hidden()
        expect(inspector.locator('.v2-details-parts')).to_be_hidden()
        inspector.get_by_role('button',name='Advanced',exact=True).click()
        expect(inspector.get_by_text('Configured default connections',exact=True)).to_be_visible()
        expect(inspector.get_by_text('SHA-256 supplied',exact=True)).to_be_visible()
        inspector.locator('#close-details').click()
        row('Complete.zip').focus()
        page.keyboard.press('Alt+Enter')
        body=prop.locator('.properties-body')
        expect(body).to_be_visible()
        close=prop.locator('#properties-cancel')
        before=close.bounding_box()
        body.evaluate('body=>{body.scrollTop=body.scrollHeight}')
        assert before==close.bounding_box(), 'Properties footer moved with the scrolling body'
        assert before and before['y']+before['height']<=560
        page.keyboard.press('Escape')
        page.set_viewport_size({'width':1440,'height':900})
    else:
        expect(prop.locator('.properties-body')).to_have_count(0)
    for name in ['Missing.zip','Existing.zip']:
        row(name).click(button='right')
        expect(shell(menu)).not_to_be_visible()
        expect(menu.get_by_role('menuitem',name='Open file',exact=True)).not_to_be_visible()
        menu.get_by_role('menuitem',name='Download properties…' if v2 else 'Properties…').click()
        expect(prop).to_be_visible()
        expect(shell(prop)).not_to_be_visible()
        page.keyboard.press('Escape')
    assert all(x[1]!='older' for x in page.evaluate("fixture.calls.filter(x=>x[0]==='can-show')"))
    assert not errors,errors
    page.close()

if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            for mode in [False,True]:
                run(browser,f'http://127.0.0.1:{server.server_port}/',mode)
            browser.close()
    print('PASS: Original and V2 show only the checked existing completed file; transfer properties, copy and dispatch.')
