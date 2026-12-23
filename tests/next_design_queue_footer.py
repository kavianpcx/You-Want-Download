"""Verify actual schedule action hit targets while the schedule panel scrolls."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from design_v2_dialogs import fixture, Handler
ROOT=Path(__file__).resolve().parents[1]
EVIDENCE=os.getenv('YWD_NEXT_PHASE2_SCREENSHOTS')
with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=ROOT/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':800,'height':560},reduced_motion='reduce')
        page.add_init_script(fixture);page.goto(f'http://127.0.0.1:{server.server_port}/')
        page.locator('#open-named-queues').click();page.locator('.queue-overview-card-open').first.click();expect(page.locator('#queues-dialog[open]')).to_be_visible()
        for w,h in ((800,560),(1000,660),(1024,690),(1440,900)):
            page.set_viewport_size({'width':w,'height':h})
            tab=page.locator('#queue-tab-schedule')
            if tab.is_visible():tab.click()
            panel=page.locator('#queue-schedule-panel');expect(panel).to_be_visible();scroller=panel.locator('.v2-queue-schedule-scroll');expect(scroller).to_be_visible()
            # Keep current state; open repeat/timeline to exercise the tall form.
            page.locator('#queue-mode-repeat').check();page.locator('#queue-start-enabled').check();page.locator('#queue-end-enabled').check()
            first_day=page.locator('.scheduler-weekdays input').first
            if not first_day.is_checked():first_day.check(force=True)
            for offset in (0,10000):
                scroller.evaluate('(e,offset)=>e.scrollTop=offset',offset)
                for name in ('#queue-set','#queue-clear'):
                    b=page.locator(name);expect(b).to_be_visible()
                    assert b.evaluate('''e=>{const r=e.getBoundingClientRect();const p=e.closest('#queue-schedule-panel').getBoundingClientRect();const hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.top>=p.top-1&&r.bottom<=p.bottom+1&&(hit===e||e.contains(hit))}'''),(w,h,offset,name,b.bounding_box(),panel.bounding_box())
                assert scroller.evaluate('''e=>{const s=e.getBoundingClientRect(),f=document.getElementById('queue-schedule-actions').getBoundingClientRect();return s.bottom<=f.top+1}'''),(w,h,offset,'form-overlap-footer')
                if EVIDENCE:
                    target=Path(EVIDENCE)/f'queue-{w}x{h}-{offset}.png';target.parent.mkdir(parents=True,exist_ok=True);page.screenshot(path=target)
            # Real pointer drag through each independent center at the reported
            # compact size after ordinary scrolling. Save must stay reachable
            # and the footer must never intercept either marker or interval.
            timeline=page.locator('#queue-timeline')
            start=timeline.locator('[data-event=start]');stop=timeline.locator('[data-event=stop]');band=timeline.locator('.queue-timeline-band[role=slider]')
            # The compact native window initially clips the lower Stop marker.
            # Test actual ordinary wheel reveal without scrolling a hidden
            # control by script or focusing it first. Only the reset is setup.
            scroller.evaluate('e=>e.scrollTop=0')
            for _ in range(12):
                geometry=timeline.evaluate('''t=>{
                    const s=t.closest('.v2-queue-schedule-scroll').getBoundingClientRect();
                    const f=document.getElementById('queue-schedule-actions').getBoundingClientRect();
                    const controls=[...t.querySelectorAll('[data-event=start],[data-event=stop],.queue-timeline-band[role=slider]')];
                    const r=controls.map(e=>e.getBoundingClientRect());const band=t.querySelector('.queue-timeline-band[role=slider]').getBoundingClientRect();
                    return {top:s.top,bottom:Math.min(s.bottom,f.top-3),minTop:Math.min(...r.map(x=>x.top)),maxBottom:Math.max(...r.map(x=>x.bottom)),
                        x:band.x+band.width/2,y:Math.min(s.bottom-12,s.top+45),visible:controls.length===3&&controls.every((e,i)=>{
                        const x=r[i].x+r[i].width/2,y=r[i].y+r[i].height/2,hit=document.elementFromPoint(x,y);
                        return r[i].top>s.top&&r[i].bottom<Math.min(s.bottom,f.top-3)&&(hit===e||e.contains(hit));})}
                }''')
                if geometry['visible']:break
                page.mouse.move(geometry['x'],geometry['y']);page.mouse.wheel(0,-120 if geometry['minTop']<geometry['top'] else 120);page.wait_for_timeout(200)
            else:raise AssertionError((w,h,'ordinary wheel did not reveal timeline',geometry))
            def minute(track):return int(track.get_attribute('aria-valuenow'))
            def hit(track):
                assert track.evaluate('''e=>{const r=e.getBoundingClientRect(),s=e.closest('.v2-queue-schedule-scroll').getBoundingClientRect(),f=document.getElementById('queue-schedule-actions').getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2,hit=document.elementFromPoint(x,y);return y>=s.top&&y<=s.bottom&&y<f.top&&(hit===e||e.contains(hit))}'''),(w,h,track.bounding_box(),scroller.bounding_box())
            def drag(track,dx):
                hit(track);r=track.bounding_box();x=r['x']+r['width']/2;y=r['y']+r['height']/2;page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+dx,y,steps=6);page.mouse.up()
            # Deterministic non-overlapping interval away from day endpoints.
            start.press('Home');start.press('PageUp');start.press('PageUp');start.press('PageUp');start.press('PageUp');start.press('PageUp');start.press('PageUp');start.press('PageUp');start.press('PageUp')
            stop.press('Home');[stop.press('PageUp') for _ in range(14)]
            timeline.evaluate("e=>e.scrollIntoView({block:'center'})");a,z=minute(start),minute(stop);assert a==480 and z==840
            drag(start,12);m=minute(start);assert m>a and minute(stop)==z
            drag(stop,12);n=minute(stop);assert n>z and minute(start)==m
            drag(band,12);assert minute(start)>m and minute(stop)-minute(start)==n-m
            assert page.evaluate("!test.calls.some(c=>['weekly','window'].includes(c[0]))")
        # Exact failure shape from the packaged P14 Original case: a saved
        # 08:30–14:00 weekly interval, then first pointer movement reveals the
        # draft cue. That must not shift the Stop target toward the fixed footer.
        original=browser.new_page(viewport={'width':1000,'height':660},reduced_motion='reduce')
        original.add_init_script(fixture+"""
app.InterfaceDesign=async()=>'original';
test.queues[0].weeklySchedule={localTime:'08:30',endLocalTime:'14:00',weekdays:[5],timeZone:'UTC'};
""")
        original.goto(f'http://127.0.0.1:{server.server_port}/')
        original.locator('#open-named-queues').click();original.locator('.queue-overview-card-open').first.click()
        expect(original.locator('#queues-dialog[open]')).to_be_visible()
        original.locator('#queue-tab-schedule').click()
        timeline=original.locator('#queue-timeline')
        start=timeline.locator('[data-event=start]');stop=timeline.locator('[data-event=stop]');band=timeline.locator('.queue-timeline-band[role=slider]')
        expect(original.locator('#queue-draft-status')).not_to_be_visible()
        def original_geometry():
            return timeline.evaluate("""t=>{
                const region=t.closest('.scheduler-grid').getBoundingClientRect(), footer=document.getElementById('queue-footer').getBoundingClientRect();
                const controls=[...t.querySelectorAll('[data-event=start],[data-event=stop],.queue-timeline-band[role=slider]')], rects=controls.map(e=>e.getBoundingClientRect());
                const band=rects[2];
                return {x:Math.round(band.x+band.width/2),y:Math.round(region.top+45),top:Math.max(region.top,document.getElementById('queue-tab-schedule').getBoundingClientRect().bottom),bottom:Math.min(region.bottom,footer.top-3),
                  stopY:t.querySelector('[data-event=stop]').getBoundingClientRect().y,
                  visible:controls.every((e,i)=>{const r=rects[i],hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.top>region.top&&r.bottom<Math.min(region.bottom,footer.top-3)&&(hit===e||e.contains(hit));})}
            }""")
        for _ in range(12):
            g=original_geometry()
            if g['visible']:break
            original.mouse.move(g['x'],g['y']);original.mouse.wheel(0,120);original.wait_for_timeout(200)
        else:raise AssertionError(('Original timeline not revealed using wheel',g))
        def original_drag(control,dx):
            r=control.bounding_box();x=r['x']+r['width']/2;y=r['y']+r['height']/2
            assert control.evaluate("e=>{const r=e.getBoundingClientRect(),hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return hit===e||e.contains(hit)}")
            original.mouse.move(x,y);original.mouse.down();original.mouse.move(x+dx,y,steps=6);original.mouse.up()
        assert (minute(start),minute(stop))==(510,840)
        y_before=original_geometry()['stopY']
        original_drag(start,16)
        m=minute(start);assert m>510 and minute(stop)==840
        expect(original.locator('#queue-draft-status')).to_have_text('Unsaved schedule changes')
        assert abs(original_geometry()['stopY']-y_before)<1,('Stop shifted vertically when draft badge appeared',y_before,original_geometry())
        original_drag(stop,12)
        n=minute(stop);assert n>840 and minute(start)==m
        original_drag(band,12)
        assert minute(start)>m and minute(stop)-minute(start)==n-m
        assert original.evaluate("!test.calls.some(c=>['weekly','window'].includes(c[0]))")
        if EVIDENCE:
            dest=Path(EVIDENCE);dest.mkdir(parents=True,exist_ok=True);original.screenshot(path=dest/'original-1000x660-draft-drag.png')
        print('PASS: Original 1000x660 native failure shape, draft badge leaves stop geometry stable and all three real pointer drags move independently')
        browser.close()
    print('PASS: V2 Save/Clear remain within schedule scroll viewport and center hit targets and all native-form pointer targets remain unoccluded at 800×560, 1000×660, 1024×690 and 1440×900')
