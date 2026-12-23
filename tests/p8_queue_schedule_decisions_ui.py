"""Renderer interaction tests for C3–C4. Production DOM; disposable bridge."""
from functools import partial
from http.server import ThreadingHTTPServer
import os,json
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from design_v2_dialogs import root, fixture, Handler
OUT=os.environ.get('YWD_P8_QUEUE_EVIDENCE')

def snapshot(page,mode,name):
    if OUT:
        out=Path(OUT);out.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=out/f'{mode}-{name}.png')

def run(browser,url,mode):
    page=browser.new_page(viewport={'width':1000,'height':660},reduced_motion='reduce',timezone_id='UTC')
    errors=[]
    page.on('pageerror',lambda error: errors.append(str(error)))
    page.add_init_script(fixture+f"""
      app.InterfaceDesign=async()=>'{mode}';
      test.queues=[{{id:'q',name:'Weekly archive',concurrency:2,weeklySchedule:{{localTime:'08:30',endLocalTime:'14:00',weekdays:[5],timeZone:'UTC'}}}},
        {{id:'second',name:'Second queue',concurrency:1}}];
      test.items=[...Array.from({{length:6}},(_,i)=>({{...test.items[0],id:'file-'+i,fileName:'Queue file '+(i+1)+'.zip',queueId:'q',queuePosition:i+1,status:'held',queueHeld:true}}))];
      test.items[5].status='completed';test.items[5].queueHeld=false;test.items[5].downloaded=512;
      // Model the existing engine's actual membership semantics, never Delete.
      const remove=app.RemoveFromQueue;
      app.RemoveFromQueue=async ids=>{{const completed=test.items.filter(j=>ids.includes(j.id)&&j.status==='completed');await remove(ids);completed.forEach(j=>j.status='completed');}};
      app.ScheduleQueueWindow=async(id,when,stop)=>{{
        test.calls.push(['window',id,when,stop]);let q=test.queues.find(q=>q.id===id);
        q.scheduledAt=when;q.stopAt=stop;delete q.weeklySchedule;
      }};
    """)
    page.goto(url);page.evaluate('window.ywdStartupReady')
    page.locator('#open-named-queues').click();page.locator('.queue-overview-card-open').first.click()
    tabs=page.locator('#queue-tabs');files=page.locator('#queue-tab-files');schedule=page.locator('#queue-tab-schedule')
    expect(files).to_have_attribute('aria-selected','true')
    assert tabs.evaluate("e=>e.firstElementChild.id==='queue-tab-files'")
    if mode=='original':expect(page.locator('.rail > .brand')).to_be_hidden()
    snapshot(page,mode,'files-initial')
    # Remove a completed queue member while retaining the download.
    row=page.locator('#queue-jobs [data-queue-member=file-5]')
    row.scroll_into_view_if_needed()
    if mode=='v2':row.get_by_role('button',name='Queue file actions: Queue file 6.zip').click()
    remove=page.get_by_role('button',name='Remove Queue file 6.zip from queue')
    expect(remove).to_have_attribute('title','Remove from queue (keep the download)')
    assert remove.evaluate("e=>e.querySelector('use').getAttribute('href')==='#i-minus'")
    remove.press('Enter')
    expect(row).to_have_count(0)
    assert page.evaluate("test.calls.at(-1)[0]==='remove-queue'&&test.calls.at(-1)[1][0]==='file-5'&&test.items.length===6&&test.items.find(x=>x.id==='file-5').status==='completed'&&!test.items.find(x=>x.id==='file-5').queueId")
    schedule.click()
    start=page.locator('#queue-time-editor');end=page.locator('#queue-end-time-editor')
    start_toggle=page.locator('#queue-start-enabled');end_toggle=page.locator('#queue-end-enabled')
    save=page.locator('#queue-set');run=page.locator('#queue-start')
    primary_color=run.evaluate('e=>getComputedStyle(e).backgroundColor')
    start.fill('22:00');end.fill('06:00')
    expect(save).to_have_class(__import__('re').compile('primary-btn'))
    expect(run).to_have_text('Start now')
    expect(run).to_have_class(__import__('re').compile('secondary-btn'))
    # P11 introduces a short color transition; require the settled primary transfer, not an intermediate animation frame.
    page.wait_for_function('c=>getComputedStyle(document.querySelector("#queue-set")).backgroundColor===c && getComputedStyle(document.querySelector("#queue-start")).backgroundColor!==c',arg=primary_color,timeout=2500)
    assert save.evaluate('e=>getComputedStyle(e).backgroundColor')==primary_color
    assert run.evaluate('e=>getComputedStyle(e).backgroundColor')!=primary_color
    expect(page.locator('#queue-timeline-next')).to_contain_text('Fri 22:00 → Sat 06:00')
    for marker in page.locator('.queue-timeline-marker').all():
        box=marker.bounding_box();assert box['width']>=24 and box['height']>=24,box
    start.press('Enter')
    assert page.evaluate("!test.calls.some(x=>x[0]==='start'||x[0]==='weekly')")
    page.locator('#queue-timeline').scroll_into_view_if_needed();snapshot(page,mode,'overnight-draft')
    end.fill('22:00')
    expect(save).to_be_visible();expect(save).to_be_disabled()
    expect(page.locator('#queue-draft-status')).to_have_text('Choose a different stop time.')
    end.press('Enter');assert page.evaluate("!test.calls.some(x=>x[0]==='start'||x[0]==='weekly')")
    snapshot(page,mode,'equal-blocked')
    end.fill('06:00')
    # stop only: never starts, committed stop clock remains exact.
    start_toggle.uncheck();expect(start).to_be_disabled();expect(end).to_be_enabled()
    save.click();expect(page.locator('.queue-saved-value')).to_contain_text('stop 06:00')
    assert page.evaluate("test.queues[0].weeklySchedule.localTime===''&&test.queues[0].weeklySchedule.endLocalTime==='06:00'&&!test.calls.some(x=>x[0]==='start')")
    snapshot(page,mode,'stop-only')
    # start only: no stop.
    start_toggle.check();end_toggle.uncheck();start.fill('22:07');save.click()
    assert page.evaluate("test.queues[0].weeklySchedule.localTime==='22:07'&&test.queues[0].weeklySchedule.endLocalTime===''")
    snapshot(page,mode,'start-only')
    # both, then switch away and back using the established controls.
    end_toggle.check();end.fill('06:04');save.click()
    assert page.evaluate("test.queues[0].weeklySchedule.localTime==='22:07'&&test.queues[0].weeklySchedule.endLocalTime==='06:04'")
    if mode=='v2':
        page.locator('#v3-queue-strip [data-queue=second]').click();page.locator('#v3-queue-strip [data-queue=q]').click()
    else:
        page.locator('#original-queue-picker').select_option('second');page.locator('#original-queue-picker').select_option('q')
    if not schedule.evaluate("e=>e.getAttribute('aria-selected')==='true'"):schedule.click()
    expect(start).to_have_value('22:07');expect(end).to_have_value('06:04')
    # neither: manual policy. Clear/apply schedule only; no item deleted or released.
    start_toggle.uncheck();end_toggle.uncheck()
    expect(page.locator('#queue-manual-mode')).to_be_visible()
    save.click();expect(page.locator('.queue-saved-value')).to_have_text('Manual')
    assert page.evaluate("test.items.length===6&&test.items.filter(x=>x.queueId==='q').length===5&&!test.calls.some(x=>x[0]==='start')")
    snapshot(page,mode,'manual')
    # One-time saved start consumed by manual Start now. Draft remains visible
    # and untouched despite the changed persisted baseline. No background save.
    page.evaluate("""() => {test.queues[0].scheduledAt='2035-02-02T18:00:00Z';window.syncNamedQueueState({queues:test.queues,items:test.items})}""")
    expect(start).to_have_value('18:00')
    start.fill('18:17')
    calls=page.evaluate('test.calls.length')
    expect(run).to_have_text('Start now');run.click()
    expect(start).to_have_value('18:17')
    expect(page.locator('#queue-draft-status')).to_have_text('Unsaved schedule changes')
    expect(page.locator('.queue-saved-value')).to_have_text('Manual')
    assert page.evaluate(f"test.calls.length==={calls}+1&&test.calls.at(-1)[0]==='start'&&test.queues[0].scheduledAt===''")
    snapshot(page,mode,'manual-start-unsaved')
    assert not errors,errors
    page.close()
    print(f'PASS {mode}: Files-first, safe removal, overnight + 32px markers, four endpoint modes, exact save/switch, manual start preserves draft',flush=True)

with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=root/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        for mode in ('original','v2'):run(browser,f'http://127.0.0.1:{server.server_port}/',mode)
        browser.close()
