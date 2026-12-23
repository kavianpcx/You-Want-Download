"""Production renderer, disposable fixture bridge. Native evidence separate."""
from functools import partial
from http.server import ThreadingHTTPServer
from threading import Thread
from pathlib import Path
import os,json
from playwright.sync_api import sync_playwright,expect
from design_v2_dialogs import root, fixture, Handler
OUT=os.environ.get('YWD_QUEUE_FOLLOWUP_EVIDENCE')
def snapshot(page,name):
    if OUT:
        path=Path(OUT);path.mkdir(parents=True,exist_ok=True);page.screenshot(path=path/(name+'.png'))
def run(browser, url, design, count):
    page=browser.new_page(viewport={'width':800,'height':560},reduced_motion='reduce')
    errors=[]
    page.on('pageerror',lambda error: errors.append(str(error)))
    page.add_init_script(fixture+f"""
      app.InterfaceDesign=async()=>'{design}';
      test.queues=Array.from({{length:{count}}},(_,i)=>({{id:'q'+i,name:i===0?'Night transfers':i===1?'Night transfers':'Mixed Persian — فارسی — queue '+i+' with a deliberately long title',concurrency:1}}));
      test.queues[0].weeklySchedule={{localTime:'08:30',endLocalTime:'14:00',weekdays:[5],timeZone:'UTC'}};
      test.items=[...Array.from({{length:6}},(_,i)=>({{...test.items[0],id:'file-'+i,fileName:'Queue file '+(i+1)+'.zip',queueId:'q0',queuePosition:i+1,status:'held',queueHeld:true}}))];
      test.rejectSchedule=false;
      const save=app.ScheduleQueueWeekly;app.ScheduleQueueWeekly=async(...args)=>{{if(test.rejectSchedule)throw new Error('Fixture persistence failed');return save(...args);}};
    """)
    page.goto(url);page.evaluate('window.ywdStartupReady')
    page.locator('#open-named-queues').click()
    expect(page.locator('.queue-overview-card')).to_have_count(count)
    snapshot(page,f'{design}-{count}-overview-800')
    page.locator('.queue-overview-card-open').first.click()
    chooser=page.locator('#v3-queue-strip')
    tabs=page.locator('#queue-tabs');tab=page.locator('#queue-tab-schedule')
    if design=='v2':
        assert chooser.is_visible()==(count>1)
        assert tabs.evaluate("e=>e.firstElementChild.id==='queue-tab-files'")
        expect(page.locator('#queue-tab-files')).to_have_attribute('aria-selected','true')
        # Open actual contextual row actions, not permanent move/remove controls.
        row=page.locator('#queue-jobs [data-queue-member=file-0]')
        trigger=row.get_by_role('button',name='Queue file actions: Queue file 1.zip')
        expect(row.get_by_role('button',name='Move Queue file 1.zip up')).to_have_count(0)
        trigger.click()
        menu=page.locator('.queue-member-popover:visible')
        expect(menu).to_be_visible()
        expect(menu.get_by_role('button',name='Move Queue file 1.zip up')).to_be_disabled()
        expect(menu.get_by_role('button',name='Move Queue file 1.zip down')).to_be_enabled()
        snapshot(page,f'{design}-{count}-row-actions-800')
        page.keyboard.press('Escape');expect(trigger).to_be_focused()
        trigger.click();menu.get_by_role('button',name='Move Queue file 1.zip down').click()
        expect(page.locator('#queue-jobs [data-queue-member]').nth(1)).to_have_attribute('data-queue-member','file-0')
        assert page.evaluate("test.calls.at(-1).join('|')==='move|q0|file-0|1'")
    tab.click();start=page.get_by_role('textbox',name='Start time',exact=True)
    expect(start).to_have_value('08:30')
    expect(page.locator('#queue-set')).not_to_be_visible()
    # Endpoint keyboard, neutral track click, and precise times share draft.
    start.fill('23:15')
    expect(page.locator('#queue-draft-status')).to_have_text('Unsaved schedule changes')
    expect(page.locator('#queue-set')).to_be_visible()
    marker=page.locator('.queue-timeline-marker[data-event=start]')
    marker.scroll_into_view_if_needed();marker.focus()
    marker.press('Shift+ArrowLeft');expect(start).to_have_value('23:00')
    track=page.locator('.queue-timeline-track')
    track.scroll_into_view_if_needed()
    box=track.bounding_box()
    # Outside current overnight band at 16:00; only focused start changes.
    page.mouse.click(box['x']+box['width']*2/3,box['y']+box['height']/2)
    assert abs(int(marker.get_attribute('aria-valuenow'))-960)<=4
    expect(page.get_by_role('textbox',name='End time',exact=True)).to_have_value('14:00')
    start.fill('23:15')
    snapshot(page,f'{design}-{count}-schedule-800')
    if count>1:
        prompt=page.locator('#v3-queue-leave-prompt')
        if design=='v2':
            first=chooser.locator('[data-queue=q0]');first.focus();first.press('End')
            expect(prompt).to_be_visible();expect(first).to_have_attribute('aria-selected','true')
            prompt.get_by_role('button',name='Cancel').click();expect(first).to_be_focused()
            expect(start).to_have_value('23:15')
            first.press('End');expect(prompt).to_be_visible()
        else:
            picker=page.locator('#original-queue-picker')
            picker.select_option('q'+str(count-1));expect(prompt).to_be_visible()
            prompt.get_by_role('button',name='Cancel').click();expect(picker).to_be_focused();expect(picker).to_have_value('q0')
            picker.select_option('q'+str(count-1));expect(prompt).to_be_visible()
        # Save failure leaves the selected queue, full draft, and focus intact.
        page.evaluate('test.rejectSchedule=true')
        prompt.get_by_role('button',name='Save schedule').click()
        expect(page.locator('#queue-feedback')).to_have_text('Fixture persistence failed')
        expect(start).to_have_value('23:15')
        expect(page.locator('#queue-selected-name')).to_have_text('Night transfers')
        if design=='v2':
            expect(first).to_be_focused();first.press('End')
        else:
            expect(picker).to_be_focused();picker.select_option('q'+str(count-1))
        page.evaluate('test.rejectSchedule=false')
        prompt.get_by_role('button',name='Save schedule').click()
        expect(page.locator('#queue-selected-name')).to_have_text(page.evaluate('test.queues.at(-1).name'))
        assert page.evaluate("test.calls.at(-1)[0]==='weekly'&&test.calls.at(-1)[1]==='q0'&&test.calls.at(-1)[2].localTime==='23:15'")
        if design=='v2':
            last=chooser.locator('[data-queue=q'+str(count-1)+']')
            expect(last).to_be_focused();expect(last).to_have_attribute('aria-selected','true')
            # RTL: visual ArrowRight from the last item goes one earlier.
            page.evaluate("document.documentElement.dir='rtl'")
            last.press('ArrowRight')
            expect(chooser.locator('[data-queue=q'+str(count-2)+']')).to_have_attribute('aria-selected','true')
            chooser.locator('[aria-selected=true]').press('Home')
        else:
            picker.select_option('q0')
        expect(page.locator('#queue-selected-name')).to_have_text('Night transfers')
        if tab.is_visible() and not page.locator('#queue-schedule-panel').is_visible():tab.click()
        expect(start).to_have_value('23:15')
        if design=='v2':page.evaluate("document.documentElement.dir='ltr'")
    else:
        page.locator('#queue-set').click()
        expect(page.locator('#queue-set')).not_to_be_visible()
    # Actual content-width split and compact track footer. At full width
    # both panes fit their prescribed margins.
    for width,height in ((1010,660),(1440,900),(800,560)):
        page.set_viewport_size({'width':width,'height':height})
        if design=='v2' and count>1:
            expect(chooser).to_be_visible()
            assert chooser.bounding_box()['width']>300,chooser.bounding_box()
            selected=chooser.locator('[aria-selected=true]')
            assert selected.evaluate("e=>{let a=e.getBoundingClientRect(),b=e.parentElement.getBoundingClientRect();return a.left>=b.left-1&&a.right<=b.right+1}"),'Selected tab must remain in view on resize'
        if design=='v2' and width==1440:
            expect(page.locator('#queues-dialog')).to_have_class(__import__('re').compile('queue-detail-split'))
            expect(page.locator('#queue-files-panel')).to_be_visible();expect(page.locator('#queue-schedule-panel')).to_be_visible()
            assert page.locator('#queue-files-panel').bounding_box()['width']>=559
            assert page.locator('#queue-schedule-panel').bounding_box()['width']>=379
        elif width<1280:
            expect(tabs).to_be_visible()
            if not page.locator('#queue-schedule-panel').is_visible():tab.click()
        labels=page.locator('.scheduler-weekdays label').evaluate_all("els=>{let rows=new Map();for(let x of els){let y=Math.round(x.getBoundingClientRect().top);rows.set(y,(rows.get(y)||0)+1)}return [...rows.values()]}")
        assert labels in ([7],[4,3]),(design,count,width,labels)
        snapshot(page,f'{design}-{count}-schedule-{width}')
    assert not errors,errors
    page.close()
    print(f'PASS {design} {count} queues: accessible scope, exact draft, save/cancel/failure, width and weekday layout',flush=True)

with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=root/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        for design in ('original','v2'):
            for count in (1,2,12):run(browser,f'http://127.0.0.1:{server.server_port}/',design,count)
        browser.close()
