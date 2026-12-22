"""Use native Windows pointer input to change and save packaged queue schedules."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from pywinauto import Desktop, mouse

from windows_design_v2_qa import pick, wait
from windows_portable_capture import record_region
from windows_premium_compact_queue import install_fixture, QID, QUEUE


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
            schedule_tabs = [x for x in w.descendants() if x.window_text()=="Schedule"
                             and x.element_info.control_type in ("TabItem","Button") and x.is_visible()]
            if schedule_tabs:
                schedule_tabs[0].click_input()
            def slider(name):
                return pick(w,name,("Slider",),timeout=10)
            def value(name):
                return round(slider(name).iface_range_value.CurrentValue)
            start, end, band = "Start time", "Stop time", "Move scheduled interval"
            # Scroll the existing schedule pane into view, using actual visible geometry.
            pick(w,"Start hour",("ComboBox","Button"),timeout=12)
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
                bottom=min(area.bottom-35,footer.top-3) if mode=='v2' and footer else area.bottom-35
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
            return dict(interface=mode, start_drag_minutes=first-510, stop_drag_minutes=last-840,
                        interval_drag_minutes=moved-first, saved=saved(), native_recording=clip.name,
                        recording_sha256=sha256(clip.read_bytes()).hexdigest())
        except Exception:
            if 'w' in locals():
                try:
                    w.capture_as_image().save(out/(mode+'-timeline-failed-state.png'))
                    (out/(mode+'-timeline-failure-uia.json')).write_text(json.dumps([{'name':x.window_text(),'type':x.element_info.control_type,'rectangle':str(x.rectangle()),'visible':x.is_visible()} for x in w.descendants() if x.window_text() in ('Start time','Stop time','Move scheduled interval','Save schedule')],indent=2),encoding='utf-8')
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
