"""Renderer only: reproduce public audit's missing Schedule click on both UIs.

Real pointer/keyboard input into production DOM and a disposable Wails fixture.
Native UIA and actual scheduled network transfers are verified separately.
"""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright
from design_v2_dialogs import root, fixture, Handler

EVIDENCE=os.environ.get('YWD_QUEUE_TAB_EVIDENCE')
NEW_PICKER=os.environ.get('YWD_QUEUE_EXPECT_SELECTOR','1')=='1'

def run(page, url, mode, width, height):
    page.add_init_script(fixture+f"""
      app.InterfaceDesign=async()=>'{mode}';
      test.queues[0].name='Weekly archive';
      test.queues[0].weeklySchedule={{localTime:'08:30',endLocalTime:'14:00',weekdays:[5],timeZone:'UTC'}};
      // Force one fresh outstanding State call after opening the queue, as a
      // native UIA scan could observe the existing disabled controls before it ends.
      const prior=app.State;
      app.State=async(...args)=>{{await new Promise(r=>setTimeout(r,140));return prior(...args)}};
    """)
    page.goto(url)
    page.set_default_timeout(7000)
    page.evaluate('window.ywdStartupReady')
    page.locator('#open-named-queues').click()
    page.locator('.queue-overview-card-open').first.click()
    tabs=page.locator('#queue-tabs')
    files=page.get_by_role('tab',name='Files in the queue')
    schedule=page.get_by_role('tab',name='Schedule')
    files_panel=page.locator('#queue-files-panel')
    schedule_panel=page.locator('#queue-schedule-panel')
    start=page.locator('#queue-start-clock .queue-clock-field')
    end=page.locator('#queue-end-clock .queue-clock-field')
    save=page.locator('#queue-set')
    expected=[510,840]
    timeline=page.locator('#queue-timeline')
    a=timeline.locator('[data-event=start]');b=timeline.locator('[data-event=stop]')
    def capture(name):
        if EVIDENCE:
            out=Path(EVIDENCE);out.mkdir(parents=True,exist_ok=True)
            page.screenshot(path=out/f'{mode}-{width}x{height}-{name}.png')
    expect(tabs).to_be_visible()
    expect(files).to_be_enabled()
    expect(files).to_have_attribute('aria-selected','true')
    expect(files_panel).to_be_visible()
    expect(schedule_panel).to_be_hidden()
    assert files.get_attribute('tabindex')=='0' and schedule.get_attribute('tabindex')=='-1'
    if mode=='original':
        if NEW_PICKER:
            picker=page.get_by_role('combobox',name='Select queue',exact=True)
            expect(picker).to_be_visible()
            expect(picker).to_have_value('q')
            expect(picker).to_have_attribute('title','Weekly archive')
            expect(page.locator('#queue-list')).to_be_hidden()
            expect(page.get_by_role('button',name='Rename queue: Weekly archive')).to_be_enabled()
            # Existing underlying queue selection works from the compact selector.
            picker.select_option('office'); expect(page.locator('#queue-selected-name')).to_contain_text('Office assets')
            picker.select_option('q');expect(page.locator('#queue-selected-name')).to_have_text('Weekly archive')
            page.get_by_role('button',name='Rename queue: Weekly archive').click()
            expect(page.locator('#queue-create-name')).to_have_value('Weekly archive')
            page.locator('#queue-create-cancel').click()
            expect(page.get_by_role('button',name='Rename queue: Weekly archive')).to_be_focused()
        else:
            expect(page.locator('#queue-list')).to_be_visible()
        # First/last controls remain disabled; no unscoped disk deletion.
        expect(page.get_by_role('button',name='Move One.zip up')).to_be_disabled()
        expect(page.get_by_role('button',name='Move Active.zip down')).to_be_disabled()
    capture('files')
    # Pointer click must activate the tab (not via direct script or arbitrary DOM mutations).
    schedule.click()
    expect(schedule).to_have_attribute('aria-selected','true')
    expect(files).to_have_attribute('aria-selected','false')
    expect(schedule_panel).to_be_visible();expect(files_panel).to_be_hidden()
    expect(schedule).to_be_focused()
    assert schedule.get_attribute('tabindex')=='0' and files.get_attribute('tabindex')=='-1'
    for clock in ('Start time','End time'):
        expect(page.get_by_role('textbox',name=clock,exact=True)).to_be_enabled()
    assert int(a.get_attribute('aria-valuenow'))==expected[0] and int(b.get_attribute('aria-valuenow'))==expected[1]
    capture('schedule-pointer')
    # Focus and selected tab remain stable under transfer/polling refresh.
    page.evaluate("window.syncNamedQueueState({queues:test.queues,items:test.items})")
    expect(schedule).to_be_focused()
    expect(schedule).to_have_attribute('aria-selected','true')
    schedule.press('ArrowRight')
    expect(files).to_be_focused();expect(files).to_have_attribute('aria-selected','true')
    expect(files_panel).to_be_visible();expect(schedule_panel).to_be_hidden()
    files.press('ArrowLeft')
    expect(schedule).to_be_focused();expect(schedule).to_have_attribute('aria-selected','true')
    expect(schedule_panel).to_be_visible()
    capture('schedule-keyboard')
    # Keep local draft separate from committed schedule, and detect invalid
    # equal bounds + no weekdays; setting both endpoints off disables Save.
    a.press('Home');[a.press('PageUp') for _ in range(23)]
    b.press('Home');[b.press('PageUp') for _ in range(6)]
    expect(page.locator('#queue-timeline-next')).to_be_visible()
    expect(page.locator('#queue-draft-status')).to_have_text('Unsaved schedule changes')
    expect(page.locator('.queue-saved-value')).to_contain_text('08:30')
    assert page.evaluate("!test.calls.some(c=>['weekly','window'].includes(c[0]))")
    a.press('Home');[a.press('PageUp') for _ in range(6)]
    expect(save).to_be_disabled()
    expect(page.locator('#queue-draft-status')).to_have_text('Choose a different stop time.')
    a.press('ArrowRight')
    for day in page.locator('.scheduler-weekdays input').all():
        if day.is_checked():day.uncheck(force=True)
    expect(save).to_be_disabled()
    expect(page.locator('#queue-draft-status')).to_have_text('Choose at least one weekday.')
    page.locator('.scheduler-weekdays input[value="5"]').check(force=True)
    expect(save).to_be_enabled()
    page.locator('#queue-start-enabled').uncheck()
    page.locator('#queue-end-enabled').uncheck()
    expect(save).to_be_enabled()
    expect(timeline).to_be_hidden()
    page.locator('#queue-overview-back').click()
    expect(page.locator('#v3-queue-leave-prompt')).to_be_visible()
    page.locator('#v3-queue-leave-prompt [data-leave=discard]').click()
    page.locator('.queue-overview-card-open').first.click()
    schedule.click()
    assert int(a.get_attribute('aria-valuenow'))==expected[0] and int(b.get_attribute('aria-valuenow'))==expected[1]
    assert page.evaluate("!test.calls.some(c=>['weekly','window'].includes(c[0]))")
    if mode=='original' and NEW_PICKER:
        page.set_viewport_size({'width':1440,'height':900})
        expect(page.locator('#queue-list')).to_be_visible()
        expect(page.locator('#original-queue-picker')).to_be_hidden()
        expect(tabs).to_be_hidden()
        expect(files_panel).to_be_visible();expect(schedule_panel).to_be_visible()
        page.set_viewport_size({'width':width,'height':height})
        expect(schedule).to_have_attribute('aria-selected','true')
    print(f'PASS {mode} {width}x{height}: pointer+keyboard tab state, refresh, draft isolation/invalid bounds/overnight/no days/disabled schedule',flush=True)

def single_v2_identity(page,url):
    # Recreate exact native one-queue state: v3 intentionally hides the
    # switcher tab strip if there is only one available queue.
    page.add_init_script(fixture+"""
      app.InterfaceDesign=async()=>'v2';
      test.queues=test.queues.slice(0,1);
      test.queues[0].name='Weekly archive';
      test.queues[0].weeklySchedule={localTime:'08:30',endLocalTime:'14:00',weekdays:[5],timeZone:'UTC'};
    """)
    page.goto(url);page.evaluate('window.ywdStartupReady')
    page.locator('#open-named-queues').click();page.locator('.queue-overview-card-open').first.click()
    name=page.locator('#queue-selected-name')
    expect(name).to_be_focused()
    page.get_by_role('tab',name='Schedule').click()
    expect(page.locator('#v3-queue-strip')).to_be_hidden()
    for width,height in ((800,560),(1000,660),(1440,900)):
        page.set_viewport_size({'width':width,'height':height})
        expect(name).to_have_text('Weekly archive')
        if EVIDENCE:
            out=Path(EVIDENCE);out.mkdir(parents=True,exist_ok=True)
            page.screenshot(path=out/f'v2-single-{width}x{height}-schedule.png')
        assert name.evaluate("el=>{const r=el.getBoundingClientRect();return r.width>=120&&r.height>=16&&r.right<=innerWidth&&r.bottom<=innerHeight&&getComputedStyle(el).clipPath==='none'}")
        expect(page.get_by_role('textbox',name='Start time',exact=True)).to_have_value('08:30')
        expect(page.get_by_role('textbox',name='End time',exact=True)).to_have_value('14:00')
        assert page.locator('#queue-overview-back').evaluate("el=>{const r=el.getBoundingClientRect();return el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))}")
    print('PASS V2 single-queue visible identity, unchanged schedule and hittable back at 800/1000/1440',flush=True)

if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=root/'frontend'/'dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            single=browser.new_page(viewport={'width':1000,'height':660},reduced_motion='reduce')
            single_v2_identity(single,f'http://127.0.0.1:{server.server_port}/')
            single.close()
            for mode in ('original','v2'):
                for width,height in ((800,560),(1000,660)):
                    page=browser.new_page(viewport={'width':width,'height':height},reduced_motion='reduce')
                    run(page,f'http://127.0.0.1:{server.server_port}/',mode,width,height)
                    page.close()
            browser.close()
