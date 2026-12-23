"""Use native Windows pointer input to change and save packaged queue schedules."""
import argparse
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys

from windows_design_v2_qa import pick, wait
from windows_queue_clock_controls import find_clock, clock_value
from windows_portable_capture import record_region
from windows_premium_compact_queue import install_fixture, QID, QUEUE


def tab_state(control):
    # WebView2 generally exposes ARIA tab selection via UIA's
    # SelectionItem. Older WebView2 can expose the same selection
    # state via MSAA. Neither a screenshot nor a missing pattern is
    # silently accepted as selection.
    try:
        return bool(control.iface_selection_item.CurrentIsSelected), "UIA.SelectionItem"
    except Exception:
        try:
            return bool(control.iface_legacy_iaccessible.CurrentState & 0x2), "UIA.LegacyIAccessible"
        except Exception:
            return None, "selection pattern unavailable"

def verify(exe, out, mode):
    with tempfile.TemporaryDirectory(prefix="nova-timeline-", ignore_cleanup_errors=True) as scratch:
        root = Path(scratch)
        conf, _ = install_fixture(root)
        (conf/"interface-design").write_text(mode+"\n", encoding="utf-8")
        state = conf/"downloads.json"
        def saved():
            entry = next(q["weeklySchedule"] for q in json.loads(state.read_text(encoding="utf-8"))["queues"] if q["id"] == QID)
            return entry["localTime"], entry["endLocalTime"]
        def clock(m):
            return f"{m//60:02}:{m%60:02}"
        assert saved() == ("08:30", "14:00")
        env = dict(os.environ, APPDATA=str(conf.parent), LOCALAPPDATA=str(root/"Local"),
                   USERPROFILE=str(root), WEBVIEW2_USER_DATA_FOLDER=str(root/"WebView2"))
        for key in ("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER"):
            env.pop(key, None)
        proc = subprocess.Popen([str(exe)],cwd=root,env=env)
        try:
            desk = Desktop(backend="uia")
            w = wait(lambda: next((x for x in desk.windows(title="You Want Download")
                      if x.is_visible() and x.element_info.process_id==proc.pid),None),"Packaged queue window missing",35)
            w.set_focus()
            pick(w, "Queues", timeout=25).click_input()
            pick(w, "Open queue: "+QUEUE, timeout=16).click_input()
            # The public independent audit found Files still selected and an
            # empty slider tree. The old one-shot enumeration could run while
            # openManager was waiting for State or while the window resized,
            # silently skipping the click. Verify the actual compact tab and
            # its accessibility state instead of assuming it was opened.
            def tab_control(name):
                area=w.rectangle()
                for x in w.descendants():
                    if (x.window_text()==name and x.element_info.control_type in ("TabItem","Button")
                            and x.is_visible() and x.is_enabled()):
                        r=x.rectangle()
                        if r.width()>10 and r.height()>10 and area.left<r.left<r.right<area.right and area.top<r.top<r.bottom<area.bottom:
                            return x
            def accessible_clock_controls():
                return all(find_clock(w,kind) is not None for kind in ('start','stop'))
            def selected_tab(name, other):
                control=tab_control(name);opposite=tab_control(other)
                if control is None or opposite is None:return None
                selected,method=tab_state(control)
                alternate,alternate_method=tab_state(opposite)
                if selected is True and alternate is False:
                    if name=="Schedule" and not accessible_clock_controls():return None
                    if name=="Files in the queue" and accessible_clock_controls():return None
                    return dict(name=name, selected=True, other_selected=False, method=method,
                                other_method=alternate_method, clock_controls=accessible_clock_controls())
            # Compact bounds ensure the product is in its genuine tabbed mode,
            # not the deliberately simultaneous two-panel wide layout. The
            # fixture uses the same user-visible selector in both designs.
            def resize(width,height):
                outer=w.rectangle(); hwnd=ctypes.c_void_p(w.handle)
                if not ctypes.windll.user32.SetWindowPos(hwnd,0,outer.left,outer.top,width,height,0x14):
                    raise ctypes.WinError()
                wait(lambda:abs(w.rectangle().width()-width)<=2 and abs(w.rectangle().height()-height)<=2,
                     f"Window did not reach {width} x {height}",5)
            resize(800,560)
            states=[]
            states.append(wait(lambda:selected_tab("Files in the queue","Schedule"),
                                "Files tab was not selected and enabled before pointer action",18))
            w.capture_as_image().save(out/(mode+"-files-tab-before.png"))
            schedule=wait(lambda:tab_control("Schedule"),"Schedule tab missing, clipped or disabled",18)
            schedule.click_input()
            states.append(wait(lambda:selected_tab("Schedule","Files in the queue"),
                               "Actual Schedule-tab pointer click did not select Schedule and expose both clocks",12))
            w.capture_as_image().save(out/(mode+"-schedule-tab-pointer.png"))
            # Validate the actual editable HH:mm controls, independently of
            # their slider and label wrappers. Input and read back through
            # native UIA; restore the initial values before pointer tests.
            for kind,initial,changed,slider_name in (
                ('start','08:30','08:31','Start time'),
                ('stop','14:00','14:01','Stop time')):
                field=wait(lambda:find_clock(w,kind),f"Native {kind} clock Edit missing",8)
                assert clock_value(field)==initial, (kind,clock_value(field))
                for target in (changed,initial):
                    field=wait(lambda:find_clock(w,kind),f"Native {kind} clock Edit missing before typing",8)
                    field.click_input()
                    send_keys('^a'+target,with_spaces=True,pause=.05)
                    wait(lambda:clock_value(find_clock(w,kind))==target,
                         f"Native {kind} clock did not read back {target}",8)
                    hours,minutes=map(int,target.split(':'))
                    wait(lambda:any(round(x.iface_range_value.CurrentValue)==hours*60+minutes
                                    for x in w.descendants(control_type='Slider') if x.window_text()==slider_name),
                         f"Native {kind} clock did not update its timeline marker",8)
            assert saved()==("08:30","14:00"),"Editing must not persist the schedule before Save"
            # Verify actual keyboard tab navigation, not a second click.
            wait(lambda:tab_control("Schedule"),"Schedule tab unavailable for keyboard",8).set_focus()
            send_keys("{RIGHT}")
            states.append(wait(lambda:selected_tab("Files in the queue","Schedule"),
                               "ArrowRight did not select Files tab",8))
            wait(lambda:tab_control("Files in the queue"),"Files tab unavailable for keyboard",8).set_focus()
            send_keys("{LEFT}")
            states.append(wait(lambda:selected_tab("Schedule","Files in the queue"),
                               "ArrowLeft did not select Schedule and expose both clocks",8))
            w.capture_as_image().save(out/(mode+"-schedule-tab-keyboard.png"))
            # Return to the regular compact pointer fixture width, preserving
            # the selected tab. Actual drags, persistence and save remain
            # mandatory below; the 800x560 tab verification is independent.
            resize(1000,660)
            states.append(wait(lambda:selected_tab("Schedule","Files in the queue"),
                               "Schedule tab selection was lost after resizing",8))
            def slider(name):
                return pick(w,name,("Slider",),timeout=10)
            def value(name):
                return round(slider(name).iface_range_value.CurrentValue)
            start, end, band = "Start time", "Stop time", "Move scheduled interval"
            def raw_slider(name):
                # The native AX tree retains clipped controls with a genuine
                # rectangle but IsOffscreen=true. Inspect that geometry before
                # attempting to scroll, instead of pick() requiring visibility.
                return next((x for x in w.descendants(control_type="Slider")
                             if x.window_text()==name),None)
            def timeline_geometry():
                controls=[raw_slider(name) for name in (start,end,band)]
                if any(c is None for c in controls):
                    return None
                area=w.rectangle()
                rects=[control.rectangle() for control in controls]
                footer=next((x.rectangle() for x in w.descendants(control_type='Button')
                             if x.window_text()=='Save schedule' and x.is_visible()),None)
                bottom=min(area.bottom-35,footer.top-9) if footer else area.bottom-35
                # The selected Schedule tab is outside the scrolling form.
                # If tabs are visible, their lower edge is a better top
                # boundary than the top of the enclosing native window.
                tab=next((x.rectangle() for x in w.descendants()
                          if x.window_text()=="Schedule" and x.element_info.control_type in ("TabItem","Button")
                          and x.is_visible()),None)
                top=max(area.top+45,tab.bottom+1) if tab else area.top+45
                return controls,rects,area,top,bottom
            def reveal_timeline():
                # Do not request only visible sliders until after the actual
                # scroll. P6's Stop time was in the UIA tree but below the new
                # fixed footer; pick() timed out before wheel input could run.
                for _ in range(12):
                    geometry=timeline_geometry()
                    if geometry is None:
                        # If controls are truly absent from UIA, report a
                        # failure rather than pretending a successful drag.
                        time.sleep(.25)
                        continue
                    controls,rects,area,top,bottom=geometry
                    if all(c.is_visible() and area.left+3<r.left<r.right<area.right-3
                           and top<r.top<r.bottom<bottom for c,r in zip(controls,rects)):
                        return
                    # Keep pointer in the same schedule pane, away from the
                    # time dropdown and the movable rail. Use the actual band
                    # center x and a point within the scrolling region.
                    scroll_x=min(area.right-25,max(area.left+25,rects[2].mid_point().x))
                    scroll_y=max(top+8,min(bottom-12,top+45))
                    if scroll_y>=bottom:
                        break
                    direction=1 if min(r.top for r in rects)<top else -1
                    mouse.scroll(coords=(scroll_x,scroll_y),wheel_dist=direction)
                    time.sleep(.20)
                w.capture_as_image().save(out/(mode+'-timeline-visibility-failure.png'))
                raise AssertionError('Start/stop/interval rectangles are not jointly visible above schedule action footer')
            reveal_timeline()
            # C4: measure the real revealed hit rectangles, not clipped
            # offscreen accessibility bounds or a fixed DPI assumption.
            dpi=ctypes.windll.user32.GetDpiForWindow(w.handle)
            assert dpi>0, 'Window DPI unavailable'
            for handle in (start,end):
                hit=slider(handle).rectangle()
                assert hit.width()>=24*dpi/96-2 and hit.height()>=24*dpi/96-2,(handle,hit,dpi)
            assert (value(start),value(end))==(510,840)
            outer = w.rectangle()
            clip = out/(mode+"-timeline-pointer.mp4")
            def drag(name, dx):
                reveal_timeline()
                pt = slider(name).rectangle().mid_point()
                assert outer.left+3 < pt.x < outer.right-3 and outer.top+45 < pt.y < outer.bottom-35, name
                mouse.move(coords=(pt.x,pt.y))
                mouse.press(coords=(pt.x,pt.y))
                try:
                    for step in range(1,9):
                        mouse.move(coords=(pt.x+round(dx*step/8),pt.y))
                        time.sleep(.025)
                finally:
                    mouse.release(coords=(pt.x+dx,pt.y))
            with record_region(clip,(outer.left+5,outer.top+5,outer.width()-10,outer.height()-10)):
                drag(start,16)
                first = wait(lambda: (v if (v:=value(start))>510 else None),"Start handle did not move",8)
                assert value(end)==840 and saved()==("08:30","14:00")
                drag(end,12)
                last = wait(lambda: (v if (v:=value(end))>840 else None),"Stop handle did not move",8)
                assert value(start)==first and saved()==("08:30","14:00")
                drag(band,12)
                moved = wait(lambda: (v if (v:=value(start))>first else None),"Interval did not move",8)
                moved_end=value(end)
                assert moved_end-moved==last-first and saved()==("08:30","14:00")
                w.capture_as_image().save(out/(mode+"-timeline-after-drag.png"))
                def named_save():
                    for control in w.descendants(control_type="Button"):
                        caption = " ".join(control.element_info.name.casefold().split())
                        if caption == "save schedule" and control.is_enabled():
                            return control
                clipped = wait(named_save, "Save schedule missing from the accessibility tree", 6)
                try:
                    clipped.iface_scroll_item.ScrollIntoView()
                except Exception:
                    # Focusing a real WebView2 control uses the browser's own
                    # scroll-to-focused-element behavior; it does not save.
                    clipped.set_focus()
                def save_control():
                    # In Original the footer can be visibly present while
                    # WebView2's IsOffscreen lags after scrolling. Match the
                    # named UIA Button and require actual in-window bounds.
                    for control in w.descendants(control_type="Button"):
                        caption = " ".join(control.element_info.name.casefold().split())
                        if "save schedule" not in caption:
                            continue
                        r = control.rectangle()
                        if (r.width()>12 and r.height()>12 and outer.left+3<r.left<r.right<outer.right-3
                                and outer.top+35<r.top<r.bottom<outer.bottom-3 and control.is_enabled()):
                            return control
                # Wheel over the side of the panel, not the interactive rail, which
                # may consume pointer input. The fixture still requires a real click.
                pane = slider(band).rectangle()
                scroll_at=(min(outer.right-30, pane.right+10), max(outer.top+90, min(outer.bottom-70, pane.top)))
                for _ in range(10):
                    save = save_control()
                    if save:
                        break
                    mouse.scroll(coords=scroll_at,wheel_dist=-2)
                    time.sleep(.16)
                else:
                    (out/(mode+"-save-uia.json")).write_text(json.dumps([
                        dict(name=x.element_info.name,rectangle=str(x.rectangle()),visible=x.is_visible())
                        for x in w.descendants(control_type="Button")
                    ],indent=2),encoding="utf-8")
                    w.capture_as_image().save(out/(mode+"-save-unavailable.png"))
                    raise AssertionError("Named Save schedule Button never reached the visible window")
                save.click_input()
                wait(lambda: saved()==(clock(moved),clock(moved_end)),"Pointer changes did not survive Save",16)
            assert clip.is_file() and clip.stat().st_size>4096
            committed = saved()
            subprocess.run(["taskkill","/pid",str(proc.pid),"/t","/f"],capture_output=True,check=False)
            proc.wait(timeout=12)
            proc=subprocess.Popen([str(exe)],cwd=root,env=env)
            w=wait(lambda:next((x for x in desk.windows(title="You Want Download")
                      if x.is_visible() and x.element_info.process_id==proc.pid),None),"Restarted packaged queue window missing",35)
            resize(1000,660)
            w.set_focus()
            pick(w, "Queues", timeout=25).click_input()
            pick(w, "Open queue: "+QUEUE, timeout=16).click_input()
            wait(lambda:selected_tab("Files in the queue","Schedule"),"Restarted Files tab unavailable",18)
            wait(lambda:tab_control("Schedule"),"Restarted Schedule tab unavailable",18).click_input()
            states.append(wait(lambda:selected_tab("Schedule","Files in the queue"),
                               "Restarted Schedule tab did not expose both clocks",12))
            reveal_timeline()
            assert (value(start),value(end))==(moved,moved_end) and saved()==committed,"Restart did not hydrate the saved schedule"
            w.capture_as_image().save(out/(mode+"-timeline-after-restart.png"))
            return dict(interface=mode, tab_states=states, start_drag_minutes=first-510, stop_drag_minutes=last-840,
                        interval_drag_minutes=moved-first, saved=committed, restart_verified=True, native_recording=clip.name,
                        recording_sha256=sha256(clip.read_bytes()).hexdigest())
        except Exception:
            if 'w' in locals():
                try:
                    w.capture_as_image().save(out/(mode+'-timeline-failed-state.png'))
                    (out/(mode+'-timeline-failure-uia.json')).write_text(json.dumps([{
                        'name':x.window_text(),'uia_name':x.element_info.name,'automation_id':x.element_info.automation_id,'type':x.element_info.control_type,'rectangle':str(x.rectangle()),
                        'visible':x.is_visible(),'enabled':x.is_enabled(),
                        'selection':tab_state(x) if x.window_text() in ('Schedule','Files in the queue') else None
                    } for x in w.descendants() if x.element_info.control_type=='Edit' or x.window_text() in ('Schedule','Files in the queue','Start time','End time','Start time','Stop time','Move scheduled interval','Save schedule')],indent=2),encoding='utf-8')
                except Exception:pass
            raise
        finally:
            subprocess.run(["taskkill","/pid",str(proc.pid),"/t","/f"],capture_output=True,check=False)


if __name__=="__main__":
    if os.name!="nt" or os.getenv("RUNNER_ENVIRONMENT")!="github-hosted":
        raise RuntimeError("Run only on disposable hosted Windows CI")
    p=argparse.ArgumentParser()
    p.add_argument("exe",type=lambda s:Path(s).resolve(strict=True))
    p.add_argument("--out",type=Path,required=True)
    arg=p.parse_args()
    digest=sha256(arg.exe.read_bytes()).hexdigest()
    identity=arg.exe.with_name("COMMIT.txt").read_text().strip()
    assert identity==os.getenv("GITHUB_SHA")
    assert digest==arg.exe.with_name("SHA256SUMS.txt").read_text().split()[0].lower()
    arg.out.mkdir(parents=True,exist_ok=True)
    report=dict(commit=identity,exe_sha256=digest,run=os.getenv("GITHUB_RUN_ID"),cases=[])
    try:
        for mode in ("original","v2"):
            report["cases"].append(verify(arg.exe,arg.out,mode))
    finally:
        (arg.out/"pointer-receipt.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
