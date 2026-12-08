"""Everyday interactions at the supported minimum window size, with a Wails fixture."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


BRIDGE = r"""
const hooks={};
window.runtime={EventsOn:(name, fn)=>{hooks[name]=fn}};
const existing = location.search.includes('existing');
const settings={segments:4,concurrency:3,retries:2,downloadDirectory:'/downloads',autoPaste:!existing};
window.fixture={calls:[], clipboard:'https://files.example/single.zip', reject:false, jobs:existing?[
    {id:'older',fileName:'Existing.zip',url:'https://files.example/existing.zip',status:'downloading',downloaded:20,total:100,connections:4},
    {id:'failed',fileName:'Failed.zip',url:'https://files.example/failed.zip',status:'error',error:'Local fixture: connection interrupted',connections:4},
    {id:'complete',fileName:'Complete.zip',url:'https://files.example/complete.zip',status:'completed',connections:4},
]:[]};
const snapshot=()=>({version:'0.5.1',items:fixture.jobs,settings,queues:[]});
fixture.emit=()=>hooks['downloads:changed']?.(snapshot());
const transfer=(id,status,action)=>{
    fixture.calls.push([action,id]);
    const job=fixture.jobs.find(j=>j.id===id);
    job.status=status;job.error='';fixture.emit();
};
window.go={main:{App:{
    State:async()=>snapshot(), WindowIsMaximised:async()=>false,
    Clipboard:async()=>{fixture.calls.push(['clipboard']);return fixture.clipboard},
    ChooseDirectory:async()=>'/selected folder',
    ReviewPastedLinks:async input=>[...input.matchAll(/https?:\/\/[^\s,()]+/g)].map(([url])=>({url,status:'valid'})),
    AddReviewedDownloads:async req=>{
        fixture.calls.push(['batch',req]);
        if(fixture.reject)throw new Error('Local fixture: folder could not be written');
        return ['new'];
    },
    Add:async req=>{fixture.calls.push(['single',req]);return 'new'},
    Pause:async id=>transfer(id,'paused','pause'),
    Resume:async id=>transfer(id,'downloading','resume'),
    ShowFile:async id=>fixture.calls.push(['show file',id])
}}};
"""


def single_and_bulk(page, base):
    page.goto(base)
    dialog=page.get_by_role('dialog', name='Add URLs')
    page.get_by_role('button',name='Add URL',exact=False).first.click()
    expect(dialog.locator('#paste-rows bdi')).to_have_text('https://files.example/single.zip')
    page.keyboard.press('Escape')
    expect(dialog).not_to_be_visible()
    page.evaluate("fixture.clipboard='Project links (https://files.example/one.zip) https://files.example/two.zip'")
    page.keyboard.press('Control+Shift+v')
    expect(dialog.locator('#paste-summary')).to_have_text('2 selected')
    toggle=dialog.get_by_role('checkbox', name='Select all addable')
    toggle.press('Space')
    expect(dialog.locator('#paste-summary')).to_have_text('0 selected')
    expect(dialog.get_by_role('button',name='Start selected now')).to_be_disabled()
    dialog.get_by_role('checkbox',name='Select link 2').press('Space')
    expect(toggle).to_have_js_property('indeterminate',True)
    dialog.get_by_role('button',name='Choose folder').click()
    start=dialog.get_by_role('button',name='Start selected now')
    assert start.evaluate("e=>e.getBoundingClientRect().bottom<=innerHeight"), 'Start clipped at 790×500'
    page.evaluate('fixture.reject=true')
    start.click()
    expect(dialog.get_by_text('Local fixture: folder could not be written')).to_be_visible()
    expect(dialog.get_by_role('checkbox',name='Select link 2')).to_be_checked()
    expect(dialog.get_by_role('textbox', name='Save to')).to_have_value('/selected folder')
    page.evaluate('fixture.reject=false')
    start.click()
    expect(dialog).not_to_be_visible()
    assert page.evaluate("fixture.calls.at(-1)") == [
        'batch',{'urls':['https://files.example/two.zip'],'directory':'/selected folder'}
    ]


def existing_profile(page, base):
    page.goto(base+'?existing')
    listbox=page.get_by_role('listbox',name='Downloads')
    row=listbox.get_by_role('option',name='Existing.zip',exact=False)
    expect(row).to_be_visible()
    row.press('Enter')
    expect(row).to_be_focused(timeout=1000)
    page.evaluate('fixture.jobs[0].downloaded=35;fixture.emit()')
    expect(row.get_by_text('35%')).to_be_visible()
    expect(row).to_be_focused(timeout=1000)
    page.locator('#action-pause').click()
    expect(row.get_by_text('Paused')).to_be_visible()
    page.locator('#action-resume').click()
    expect(row.get_by_text('Downloading')).to_be_visible()
    assert page.evaluate("fixture.calls") == [['pause','older'],['resume','older']]
    page.keyboard.press('Control+n')
    dialog=page.get_by_role('dialog',name='Add URLs')
    text=dialog.get_by_role('textbox',name='Paste links')
    expect(text).to_have_value('')
    assert 'clipboard' not in [call[0] for call in page.evaluate('fixture.calls')]
    text.fill('https://files.example/one.zip')
    dialog.locator('#add-advanced summary').click()
    connections=dialog.get_by_role('combobox',name='Connections per file')
    connections.press('ArrowDown')
    connections.press('ArrowDown')
    connections.press('Enter')
    expect(connections).to_have_text('8 connections')
    connections.press('ArrowDown')
    expect(dialog.get_by_role('option',name='8 connections')).to_have_attribute('aria-selected','true')
    connections.press('Escape')
    expect(dialog).to_be_visible()
    expect(connections).to_have_attribute('aria-expanded','false')


def filtered_actions(page, base):
    page.goto(base+'?existing')
    listbox=page.get_by_role('listbox',name='Downloads')
    failed=listbox.get_by_role('option',name='Failed.zip',exact=False)
    failed.click()
    expect(page.locator('#detail-error')).to_have_text('Local fixture: connection interrupted')
    expect(page.locator('#action-resume')).to_be_enabled()
    page.get_by_role('navigation',name='Main sections').get_by_role('button',name='Completed').click()
    expect(failed).not_to_be_visible()
    expect(page.locator('#action-resume')).to_be_disabled(timeout=1000)
    expect(page.locator('#action-remove')).to_be_disabled(timeout=1000)
    page.get_by_role('navigation',name='Main sections').get_by_role('button',name='All downloads').click()
    expect(page.locator('#action-resume')).to_be_enabled()


def completed_double_click(page, base):
    page.goto(base+'?existing')
    complete=page.get_by_role('listbox',name='Downloads').get_by_role('option',name='Complete.zip',exact=False)
    complete.dblclick()
    page.wait_for_function("() => fixture.calls.some(c=>c[0]==='show file')", timeout=1000)
    assert page.evaluate('fixture.calls') == [['show file','complete']]
    page.reload()
    complete.click()
    expect(page.locator('#details-title')).to_have_text('Complete.zip', timeout=1500)
    assert page.evaluate('fixture.calls') == []


def dst_schedule(page,base):
    page.goto(base+'?existing')
    page.keyboard.press('Control+n')
    dialog=page.get_by_role('dialog',name='Add URLs')
    dialog.get_by_role('textbox',name='Paste links').fill('https://files.example/later.zip')
    dialog.locator('#add-advanced summary').click()
    schedule=dialog.locator('#add-schedule')
    schedule.fill('2030-03-10T02:30') # DST skips 02:00–02:59 in the browser's timezone.
    dialog.get_by_role('button',name='Schedule download').click()
    expect(dialog.get_by_text('That local time does not exist.',exact=False)).to_be_visible(timeout=1000)
    expect(dialog).to_be_visible()
    assert not page.evaluate('fixture.calls.some(x=>x[0]==="single")')
    schedule.fill('2030-03-10T03:30')
    dialog.get_by_role('button',name='Schedule download').click()
    expect(dialog).not_to_be_visible()
    assert page.evaluate("fixture.calls.at(-1)[1].scheduledAt") == '2030-03-10T07:30:00.000Z'


def run(port):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        base=f'http://127.0.0.1:{port}/'
        fails=[]
        for case in [single_and_bulk,existing_profile,filtered_actions,completed_double_click,dst_schedule]:
            page=browser.new_page(viewport={'width':790,'height':500}, timezone_id='America/New_York')
            errors, remote=[],[]
            page.on('pageerror',lambda error: errors.append(str(error)))
            page.on('request',lambda request: remote.append(request.url) if not request.url.startswith(base) else None)
            page.add_init_script(BRIDGE)
            try:
                case(page,base)
                assert not errors,errors
                assert not remote,remote
                print('PASS:',case.__name__)
            except Exception as error:
                fails.append(case.__name__)
                print('FAIL:',case.__name__,error)
            finally:
                page.close()
        browser.close()
        assert not fails, fails


if __name__=='__main__':
    directory=Path(__file__).resolve().parents[1]/'frontend'/'dist'
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=directory)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            run(server.server_port)
        finally:
            server.shutdown()
