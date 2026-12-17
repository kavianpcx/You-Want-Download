"""QA-only exact portable Windows UIA, pointer, shell, and selector interactions."""
import argparse
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import time

from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
import win32api
import win32con
import win32gui
from windows_design_v2_qa import clipboard, pick, click, wait
from windows_portable_capture import NativeManifest, write_json, record_region
from windows_premium_compact_queue import install_fixture, QUEUE, QID
from windows_premium_resize_video import Serve, sample_bytes, TOTAL

ARCHIVE = 'Render archive'
ASSIGN_FILE = 'Queue assignment proof.iso'
LONG = 'A technical delivery with an unusually long filename for visual inspection and full tooltip accessibility in a compact Windows workspace 2026.tar.gz'
U = ctypes.windll.user32


def box(obj):
    r = obj.rectangle()
    return [r.left, r.top, r.right, r.bottom]


def client(hwnd):
    point, rc = wintypes.POINT(), wintypes.RECT()
    if not U.ClientToScreen(hwnd, ctypes.byref(point)) or not U.GetClientRect(hwnd, ctypes.byref(rc)):
        raise ctypes.WinError()
    return [point.x, point.y, point.x + rc.right, point.y + rc.bottom]


def within(rect, bounds, slack=2):
    return all((rect[i] >= bounds[i]-slack if i < 2 else rect[i] <= bounds[i]+slack) for i in range(4))


def run(exe, out, commit):
    out.mkdir(parents=True, exist_ok=True)
    manifest = NativeManifest(out/'CAPTURE-MANIFEST.json', exe, 'Uninstrumented Windows UIA, screen pixels, Win32 shell')
    if manifest.commit != commit:
        raise AssertionError((manifest.commit, commit))
    report = dict(commit=commit, checks={}, limitations={
        'dpi': 'Physical scaling settings are not changed on shared infrastructure. Actual current Win32 window DPI is sampled, not emulated.',
        'capture': 'Screen captures and native UIA/Win32 observations. No DOM instrumentation or synthetic browser resizing.',
    })
    w = backdrop = None
    language, appearance = 'en', 'v2'
    pids = set()
    desk = Desktop(backend='uia')
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-native-controls-', ignore_cleanup_errors=True) as scratch, ThreadingHTTPServer(('127.0.0.1',0), Serve) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            profile = Path(scratch)
            cfg, _ = install_fixture(profile)
            statepath = cfg/'downloads.json'
            state = json.loads(statepath.read_text())
            origin = f'http://127.0.0.1:{server.server_port}'
            dst = profile/'Downloads'
            normal_rows = 45
            def fixture(key, name, url, status='paused', length=1024, error='', age='2025-01-02T10:00:00Z'):
                return dict(id=key,fileName=name,url=origin+url,directory=str(dst),target=str(dst/name),
                            status=status,total=length,downloaded=0,error=error,createdAt=age)
            state['items'].extend(fixture(f'row{i}', f'Scroll proof {i:03d}.zip', f'/missing-{i}',
                                          'error',error='HTTP 404') for i in range(normal_rows))
            state['items'].insert(0, fixture('long',LONG,'/missing','error',error='HTTP 404',age='2026-03-02T10:00:00Z'))
            for i in range(1,14):
                name = f'{ARCHIVE}.part{i:02d}.rar'
                state['items'].append(fixture(f'part{i}', name, f'/live-{i-1}' if i <= 2 else f'/part-{i}',
                                              'paused', TOTAL, age=f'2026-03-04T10:{i:02d}:00Z'))
            state['items'].append(fixture('assign-proof',ASSIGN_FILE,'/qa-assignment'))
            statepath.write_text(json.dumps(state),encoding='utf-8')
            env = dict(os.environ, APPDATA=str(cfg.parent), LOCALAPPDATA=str(profile/'Local'), USERPROFILE=str(profile))
            # Keep genuine native process replacement visible without recording
            # a runner prompt or any other windows during the restart gap.
            backdrop_title = 'YWD disposable native restart backdrop'
            backdrop_code = (
                f'import tkinter as t; r=t.Tk(); r.title({backdrop_title!r}); '
                'r.configure(bg="#162135"); r.attributes("-fullscreen",True); r.mainloop()')
            backdrop = subprocess.Popen([str(Path(sys.executable).with_name('pythonw.exe')), '-c', backdrop_code])
            backdrop_hwnd = wait(lambda: win32gui.FindWindow(None, backdrop_title),
                                 'Runner privacy backdrop did not appear', 10)
            wait(lambda: win32gui.IsWindowVisible(backdrop_hwnd) and win32gui.GetForegroundWindow() == backdrop_hwnd,
                 'Runner privacy backdrop was not foreground before app launch', 8)
            proc = subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,
                                    stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
            pids.add(proc.pid)
            def window(old_pid=None):
                found = wait(lambda:next((x for x in desk.windows(title='You Want Download') if x.is_visible() and
                             ((old_pid is None and x.element_info.process_id==proc.pid) or
                              (old_pid is not None and x.element_info.process_id!=old_pid))),None),'Native app window absent',35)
                pids.add(found.element_info.process_id)
                return found
            w = window()
            pick(w,'Search or paste a link',('Button',),True,25)
            work = wintypes.RECT()
            if not U.SystemParametersInfoW(0x0030,0,ctypes.byref(work),0):
                raise ctypes.WinError()
            report['environment'] = dict(
                monitor_count=U.GetSystemMetrics(80),desktop_px=[U.GetSystemMetrics(0),U.GetSystemMetrics(1)],
                work_area_px=[work.left,work.top,work.right,work.bottom],version=str(win32api.GetVersionEx()))
            def hwnd():
                return wintypes.HWND(w.handle)
            def resize(width, height):
                x=max(work.left,min(work.left+8,work.right-width))
                y=max(work.top,min(work.top+8,work.bottom-height))
                if not U.SetWindowPos(hwnd(),0,x,y,width,height,0x04):
                    raise ctypes.WinError()
                time.sleep(.4)
                actual=box(w)
                assert abs(actual[2]-actual[0]-width)<=3 and abs(actual[3]-actual[1]-height)<=3,actual
            def nav(name,kinds=('Button',)):
                click(w,name,kinds,True,8)
            def snap(key):
                image=w.capture_as_image()
                if not image or not image.getbbox() or len(image.getcolors(maxcolors=512) or [None]*513)<12:
                    raise AssertionError('Blank or occluded screenshot')
                path=out/(key+'.png')
                image.save(path)
                manifest.add_window(path,w,key,'classic',language)
            def film(key):
                l,t,r,b=box(w)
                x1,x2=max(l, work.left),min(r,work.right)
                y1,y2=max(t, work.top),min(b,work.bottom)
                return record_region(out/(key+'.mp4'),(x1,y1,x2-x1,y2-y1))
            def attempt(key,fn):
                try:
                    details=fn()
                    report['checks'][key]=dict(status='pass',details=details)
                except NotImplementedError as e:
                    report['checks'][key]=dict(status='unavailable',reason=str(e))
                except Exception as e:
                    report['checks'][key]=dict(status='fail',reason=str(e))
                    try:
                        write_json(out/f'failure-{key}-uia.json',[dict(type=x.element_info.control_type,name=x.window_text(),bounds=box(x)) for x in w.descendants() if x.is_visible()][:140])
                    except Exception:
                        pass
                finally:
                    print(key,report['checks'][key],flush=True)
                    write_json(out/'native-interactions.json',report)
            def leave_menu():
                send_keys('{ESC}{ESC}')
            def menu_item(name):
                return pick(w,name,('MenuItem','Button'),False,8)
            def menu_in_client(items):
                bounds=client(hwnd())
                observed={name:box(menu_item(name)) for name in items}
                assert all(within(rect,bounds) for rect in observed.values()),(bounds,observed)
                return observed
            def queue_menu():
                resize(1024,690);nav('Queues')
                trigger_name='Queue actions: '+QUEUE
                item_names=('Rename queue: '+QUEUE,'Delete queue: '+QUEUE)
                def trigger():
                    return pick(w,trigger_name,('Button',),False,8)
                def commands():
                    return {x.window_text():x for x in w.descendants(control_type='Button')
                            if x.is_visible() and x.window_text() in item_names}
                observed=[]
                def placed():
                    items=commands()
                    bounds=client(hwnd())
                    if len(items)!=2:return None
                    rects={name:box(wrapper) for name,wrapper in items.items()}
                    observed.append(rects)
                    if not all(r[2]>r[0] and r[3]>r[1] and within(r,bounds) for r in rects.values()):
                        return None
                    if not all(r[1]>=box(trigger())[3]-2 or r[3]<=box(trigger())[1]+2 for r in rects.values()):
                        return None
                    return rects
                def focused(name):
                    return any(x.window_text()==name and x.is_visible() and x.element_info.element.CurrentHasKeyboardFocus
                               for x in w.descendants(control_type='Button'))
                # A DOM details toggle is followed by asynchronous WebView2
                # layout/UIA updates. Wait for on-screen, fully placed bounds.
                w.set_focus()
                wait(lambda:win32gui.GetForegroundWindow()==w.handle,'Queue window did not become foreground',8)
                try:
                    trigger().click_input()
                    mouse_bounds=wait(placed,f'Queue pointer menu did not settle inside its client (bounds logged)',8)
                    snap('queue-context-menu')
                    trigger().click_input()
                    wait(lambda:not commands(),'Queue pointer toggle did not dismiss',6)
                    send_keys('{DOWN}')
                    keyboard_bounds=wait(placed,'Queue keyboard menu did not settle inside its client',8)
                    wait(lambda:focused(item_names[0]),'ArrowDown did not focus Rename queue',6)
                    send_keys('{END}')
                    wait(lambda:focused(item_names[1]),'End did not focus Delete queue',6)
                    send_keys('{ESC}')
                    wait(lambda:not commands() and focused(trigger_name),'Escape did not dismiss and restore queue menu focus',6)
                    trigger()
                    pick(w,'Downloads in selected queue',('Table','DataGrid'),False,6)
                    return dict(pointer=mouse_bounds,keyboard=keyboard_bounds,focus_after_escape=trigger_name,
                                selected_queue=QUEUE, observed_bounds=observed)
                finally:
                    report['queue_menu_observed_bounds']=observed
                    leave_menu()
            def search(value):
                edit=pick(w,'Search downloads',('Edit',),False,8)
                edit.click_input()
                send_keys('^a{BACKSPACE}')
                if value:
                    clipboard(w,value)
                    send_keys('^v')
                time.sleep(.25)
            @contextmanager
            def downloads_view(destination, query=''):
                nav(destination)
                search(query)
                try:
                    yield
                finally:
                    leave_menu()
                    search('')
            def full_row(element):
                # WebView2 exposes both a gridcell and its containing DataItem
                # with concatenated display text. Use the ancestor that spans
                # the list rather than guessing which synthesized Name wins.
                grid=pick(w,'Downloads',('DataGrid','Table'),False,8)
                left,top,right,bottom=box(grid)
                for _ in range(7):
                    l,t,r,b=box(element)
                    if element.element_info.control_type=='DataItem' and r-l>=max(180,(right-left)*.8) and t<bottom and b>top:
                        return element
                    element=element.parent()
                raise AssertionError('Could not resolve a visible full-width download row from its UIA control')
            def download_row(name):
                return full_row(pick(w,'Select '+name,('CheckBox',),False,8))
            def right_edge(row):
                l,t,r,b=box(row)
                cl,ct,cr,cb=client(hwnd())
                x,y=min(r-7,cr-13),(t+b)//2
                assert cl<x<cr and ct<y<cb,(box(row),[cl,ct,cr,cb])
                mouse.click(button='right',coords=(x,y))
                return [x,y]
            def near_edge():
                resize(800,560)
                with downloads_view('Failed',LONG), film('motion-native-context-and-queue-assignment'):
                    point=right_edge(download_row(LONG))
                    try:
                        menus=menu_in_client(('Add to queue…','Download properties…','Remove…'))
                        snap('near-edge-file-context-menu')
                        time.sleep(.7)
                        menu_item('Add to queue…').click_input()
                        close=pick(w,'Close queue assignment',('Button',),True,8)
                        choice=pick(w,QUEUE,('Button','Text'),True,8)
                        choice_bounds=box(choice)
                        assert within(choice_bounds, client(hwnd())), choice_bounds
                        snap('queue-assignment-dialog')
                        time.sleep(.8)
                        close.click_input()
                        return dict(point=point,items=menus,queue_assignment_choice=choice_bounds)
                    finally: leave_menu()
            def persisted_queue_assignment():
                with downloads_view('All downloads',ASSIGN_FILE):
                    right_edge(download_row(ASSIGN_FILE))
                    try:
                        menu_item('Add to queue…').click_input()
                        choice=pick(w,QUEUE,('Button',),False,8)
                        assert within(box(choice),client(hwnd())), 'Queue selection falls outside the native dialog client'
                        choice.click_input()
                        def saved():
                            result=json.loads(statepath.read_text(encoding='utf-8'))
                            return next((row for row in result['items'] if row.get('id')=='assign-proof' and row.get('queueId')==QID),None)
                        record=wait(saved,'Assignment did not persist to the selected queue',12)
                    finally:
                        leave_menu()
                resize(1024,690);nav('Queues')
                pick(w,'Queue actions: '+QUEUE,('Button',),False,8)
                table=pick(w,'Downloads in selected queue',('DataGrid','Table'),False,8)
                region=pick(w,'Queue file list',('Group','Pane','Custom'),False,8)
                l,t,r,b=box(region)
                mouse.scroll(coords=((l+r)//2,(t+b)//2),wheel_dist=-8)
                confirmed=pick(table,ASSIGN_FILE,('DataItem','Text'),True,8)
                assert within(box(confirmed),box(region),slack=8), 'Assigned file did not scroll fully into view'
                snap('queue-assignment-persisted')
                return dict(confirmed_control=confirmed.window_text(),file=record['fileName'],queue_id=record['queueId'])
            def multi():
                with downloads_view('Failed'):
                    select_all=pick(w,'Select all visible downloads',('CheckBox',),False,8)
                    if select_all.get_toggle_state()!=1: select_all.click_input()
                    assert select_all.get_toggle_state()==1, 'Visible failed files were not selected'
                    right_edge(download_row('Scroll proof 000.zip'))
                    try:
                        positions=menu_in_client(('Remove selected…',))
                        snap('context-menu-multiple-selection')
                        return positions
                    finally: leave_menu()
            def tooltip():
                with downloads_view('Failed',LONG):
                    return hover_tooltip(download_row(LONG))
            def hover_tooltip(row):
                l,t,r,b=box(row)
                for x in (l+145,l+126,l+112,l+170,l+200):
                    for y in (t+16,t+20,t+24):
                        mouse.move(coords=(x,y))
                        time.sleep(.06)
                        tips=[x for x in w.descendants() if x.is_visible()
                              and x.element_info.control_type in ('ToolTip','Text') and LONG in x.window_text()
                              and (x.element_info.control_type=='ToolTip' or box(x)[1] > t+27)]
                        if tips:
                            b=box(tips[0])
                            assert within(b,client(hwnd())),b
                            snap('long-filename-tooltip')
                            return dict(tooltip=tips[0].window_text(),bounds=b)
                raise AssertionError('Matching full filename ToolTip not exposed through Windows UIA')
            def scrollbar():
                with downloads_view('Failed'):
                    grid=pick(w,'Downloads',('DataGrid','Table'),False,8)
                    l,t,r,b=box(grid)
                    row=download_row('Scroll proof 000.zip')
                    before=box(row)
                    start=(r-4,t+11);end=(r-4,t+min(160,(b-t)//2))
                    def top_rows():
                        return [x.window_text() for x in grid.descendants(control_type='CheckBox')
                                if x.is_visible() and t<=x.rectangle().top<b-12]
                    with film('motion-native-scrollbar-drag'):
                        initial=top_rows()
                        mouse.move(coords=start);time.sleep(.35)
                        mouse.press(coords=start)
                        try:
                            clicked=top_rows()
                            assert clicked==initial, ('Pointer missed the thumb and jumped by clicking the track',initial,clicked)
                            for i in range(1,31):
                                mouse.move(coords=(end[0],start[1]+round((end[1]-start[1])*i/30)))
                                time.sleep(.025)
                            moved=top_rows()
                        finally: mouse.release(coords=end)
                        assert moved and moved!=initial, (start,end,initial,moved)
                        snap('native-long-list-after-scrollbar-drag')
                return dict(start=start,end=end,list_bounds=[l,t,r,b],first_row_before=before,visible_before=initial,visible_after_drag=moved)
            def archive():
                resize(1024,690)
                with downloads_view('All downloads',ARCHIVE):
                    return archive_active()
            def package_controls():
                label=pick(w,ARCHIVE,('Button',),False,8)
                return label, full_row(label)
            def ensure_archive_open():
                label,_=package_controls()
                try: return download_row(ARCHIVE+'.part01.rar')
                except AssertionError:
                    label.click_input()
                    return download_row(ARCHIVE+'.part01.rar')
            def archive_active():
                ensure_archive_open()
                names=[f'{ARCHIVE}.part0{i}.rar' for i in (1,2)]
                for name in names:
                    click(w,'Resume '+name,('Button',),True,8)
                wait(lambda:all(sample_bytes().get('/live-'+str(i),0)>65536 for i in (0,1)),
                     'Concurrent children did not transfer real server bytes',16)
                before=sample_bytes()
                covers=[]
                with film('motion-active-multipart-children'):
                    for width,height in ((1024,690),(800,560)):
                        resize(width,height)
                        for name in names:
                            member=download_row(name)
                            cells=[(x.window_text(),box(x)) for x in member.descendants() if x.is_visible()
                                   and x.element_info.control_type in ('ProgressBar','Text')]
                            covers.append(dict(size=[width,height],file=name,uia_visual_cells=cells))
                        snap(f'active-multipart-children-{width}x{height}')
                        time.sleep(1)
                after=sample_bytes()
                assert all(after.get('/live-'+str(i),0)>before['/live-'+str(i)] for i in (0,1)),(before,after)
                return dict(before=before,after=after,layout_evidence=covers,note='Pixels require human collision review; UIA cells are supporting evidence')
            def part_context(child):
                with downloads_view('All downloads',ARCHIVE):
                    row=ensure_archive_open() if child else package_controls()[1]
                    right_edge(row)
                    try:
                        result=menu_in_client(('Download properties…',) if child else ('Resume selected','Remove selected…'))
                        if not child:
                            leaked=[x for x in w.descendants(control_type='MenuItem')
                                    if x.is_visible() and x.window_text()=='Download properties…']
                            assert not leaked,'Package context incorrectly offers one child’s Properties'
                        snap('multipart-child-menu' if child else 'multipart-package-parent-menu')
                        return result
                    finally: leave_menu()
            def snap_os():
                resize(1024,690)
                before=box(w)
                send_keys('{VK_LWIN down}{LEFT}{VK_LWIN up}');time.sleep(.9)
                after=box(w)
                # Positive recognition only if the shell placed it at the left
                # work-area edge occupying the full available height.
                observed=abs(after[0]-work.left)<=16 and abs(after[1]-work.top)<=16 and abs(after[3]-work.bottom)<=16 and before!=after
                if not observed:
                    resize(1024,690)
                    raise NotImplementedError(f'Hosted Windows shell did not demonstrate Win+Left Snap: {before} → {after}')
                send_keys('{ESC}');snap('windows-shell-left-snap')
                resize(1024,690)
                return dict(before=before,after=after)
            def corner():
                resize(1024,690)
                before=box(w)
                start=None
                for inset in (1,3,5,7,9,12):
                    x,y=before[2]-inset,before[3]-inset
                    answer=ctypes.c_size_t()
                    ok=U.SendMessageTimeoutW(hwnd(),win32con.WM_NCHITTEST,0,(x&65535)|((y&65535)<<16),2,250,ctypes.byref(answer))
                    if ok and answer.value==17:
                        start=(x,y);break
                if start is None:
                    raise NotImplementedError('No hittable actual Win32 bottom-right resize area on this runner')
                with film('motion-native-corner-pointer-resize'):
                    mouse.move(coords=start);mouse.press(coords=start)
                    try:
                        for i in range(1,33):
                            mouse.move(coords=(start[0]-round(224*i/32),start[1]-round(130*i/32)))
                            time.sleep(.028)
                    finally: mouse.release(coords=(start[0]-224,start[1]-130))
                    time.sleep(.5)
                    after=box(w)
                    assert abs((before[2]-after[2])-224)<=10 and abs((before[3]-after[3])-130)<=10, (before,after,start)
                    snap('native-corner-pointer-resize-compact')
                return dict(before=before,after=after,start=start)
            def scaling():
                dpi=int(U.GetDpiForWindow(hwnd()))
                scale=round(dpi/96*100) if dpi else None
                if scale in (125,150,175,200):
                    snap(f'physical-dpi-{scale}-percent')
                    report['limitations']['dpi']=f'Only actual current {scale}% Windows DPI verified; other physical settings were not exercised.'
                    return dict(dpi=dpi,scale_percent=scale)
                raise NotImplementedError(f'Physical settings above 100% not available for this lane; sampled DPI={dpi}, scale={scale}%')
            def selector():
                nonlocal w,appearance
                results=[]
                w.set_focus()
                movie = out/'motion-interface-restart.mp4'
                # Record the full work area, not a crop of the former HWND:
                # the fresh Original window can have a different size.
                with record_region(movie, (work.left, work.top, work.right-work.left, work.bottom-work.top)):
                    for design, expected in (('Original','Tasks'),('Version 2','Search or paste a link')):
                        nav('Settings');nav('Appearance',('TabItem','Button'))
                        snap('selector-'+appearance+'-before-restart')
                        old=w.element_info.process_id
                        nav(design,('Button','RadioButton'))
                        nav('Apply and restart')
                        w=window(old)
                        # UIA readiness can return a new HWND still under the
                        # privacy backdrop. Raise it and check actual foreground.
                        w.set_focus()
                        wait(lambda: win32gui.GetForegroundWindow() == w.handle,
                             'New native workspace could not be foregrounded', 10)
                        pick(w,expected,('Button','MenuItem','Group','Text'),True,25)
                        want='original' if design=='Original' else 'v2'
                        pref=(cfg/'interface-design').read_text().strip()
                        assert pref==want, pref
                        appearance=want
                        snap('selector-after-restart-'+want)
                        results.append(dict(before_pid=old,after_pid=w.element_info.process_id,preference=pref))
                    time.sleep(.8)
                if not movie.is_file():
                    raise AssertionError('The real restart occurred but native recording was unavailable')
                return results

            for key, c in (
                ('queue-menu',queue_menu),('long-filename-tooltip',tooltip),('near-edge-file-menu-and-queue-assignment',near_edge),
                ('multi-selection-menu',multi),('scrollbar-pointer-drag',scrollbar),('active-multipart-child-layout',archive),
                ('multipart-child-menu',lambda:part_context(True)),('multipart-parent-menu',lambda:part_context(False)),
                ('windows-snap',snap_os),('native-pointer-corner-resize',corner),('physical-scaling',scaling),
                ('selector-real-restarts',selector),('queue-assignment-persists',persisted_queue_assignment)
            ):
                if not os.getenv('YWD_NATIVE_FOCUS_MEDIA') or key in {
                    'queue-menu','active-multipart-child-layout','selector-real-restarts'
                }:
                    attempt(key,c)
    finally:
        for pid in pids:
            subprocess.run(['taskkill','/pid',str(pid),'/t','/f'],capture_output=True,check=False)
        if backdrop is not None and backdrop.poll() is None:
            backdrop.terminate()
            try: backdrop.wait(timeout=4)
            except subprocess.TimeoutExpired: backdrop.kill()
        manifest.flush()
        report['images'] = list(manifest.entries.values())
        report['recordings'] = [p.name for p in sorted(out.glob('*.mp4'))]
        write_json(out/'native-interactions.json',report)
    if not report['checks']:
        raise AssertionError('No native interaction cases ran')
    bad = [name for name, result in report['checks'].items() if result['status'] == 'fail']
    if bad:
        raise AssertionError('Unverified required native interactions: ' + ', '.join(bad))


if __name__=='__main__':
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Run only on disposable hosted Windows CI')
    parser=argparse.ArgumentParser()
    parser.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    parser.add_argument('--out',required=True,type=lambda x:Path(x).resolve())
    parser.add_argument('--commit',required=True)
    args=parser.parse_args()
    run(args.exe,args.out,args.commit)
