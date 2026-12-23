"""Film the uninstrumented V2 app in actual Win32 window-resize steps with real traffic."""
import argparse
import ctypes
from ctypes import wintypes
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from threading import Lock, Thread
import time

from pywinauto import Desktop
import win32api
import win32con
from windows_design_v2_qa import pick, screen_mode, wait
from windows_portable_capture import NativeManifest

TOTAL = 32 * 1024 * 1024
CHUNK = bytes(range(256)) * 256
NAMES = ('Concurrent reference fixture.iso', 'Concurrent media fixture.mp4')
ARCHIVE = 'Native resize archive'
stats = {}
lock = Lock()
user32 = ctypes.windll.user32


class Serve(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_HEAD(self):
        self.payload(False)

    def do_GET(self):
        self.payload(True)

    def payload(self, write):
        if self.path not in ('/live-0', '/live-1'):
            return self.send_error(404)
        start, end = 0, TOTAL - 1
        match = re.fullmatch(r'bytes=(\d+)-(\d*)', self.headers.get('Range', ''))
        if match:
            start = int(match[1])
            end = min(end, int(match[2]) if match[2] else end)
        if start > end:
            return self.send_error(416)
        self.send_response(206 if match else 200)
        self.send_header('Content-Length', str(end-start+1))
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('ETag', '"premium-video-fixture"')
        if match:
            self.send_header('Content-Range', f'bytes {start}-{end}/{TOTAL}')
        self.end_headers()
        if write:
            try:
                for offset in range(start, end+1, len(CHUNK)):
                    data = CHUNK[:end-offset+1]
                    self.wfile.write(data)
                    with lock:
                        stats[self.path] = stats.get(self.path, 0) + len(data)
                    time.sleep(.08 + int(self.path[-1]) * .01)
            except OSError:
                pass


def sample_bytes():
    with lock:
        return stats.copy()


def capture(exe, out, *, inspector_only=False):
    out.mkdir(parents=True, exist_ok=True)
    manifest=NativeManifest(out/'CAPTURE-MANIFEST.json',exe) if exe.with_name('COMMIT.txt').exists() else None
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise RuntimeError('FFmpeg is required for continuous video')
    screen = [win32api.GetSystemMetrics(k) for k in (0, 1)]
    work = wintypes.RECT()
    if not user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(work), 0):
        raise RuntimeError('Could not measure the actual Windows work area')
    ox, oy = work.left + 12, work.top + 10
    large_w = min(1440, work.right-ox-16)
    large_h = min(900, work.bottom-oy-16)
    large_w -= large_w % 2
    large_h -= large_h % 2
    if large_w < 940 or large_h < 630:
        raise RuntimeError(f'Hosted work area too small for varying test sizes: {screen}')
    measurements = []
    video_path = out/'continuous-resize.mp4'

    with tempfile.TemporaryDirectory(prefix='ywd-resize-', ignore_cleanup_errors=True) as tmp, ThreadingHTTPServer(('127.0.0.1',0), Serve) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        path = Path(tmp)
        cfg = path/'Roaming'/'YouWantDownload'
        cfg.mkdir(parents=True)
        dst = path/'Downloads'
        dst.mkdir()
        (cfg/'interface-design').write_text('v2\n')
        (cfg/'startup-choice-v1').write_text('dismissed\n')
        items = []
        def item(key, name, url, status, size):
            return dict(id=key,fileName=name,url=url,directory=str(dst),target=str(dst/name),status=status,total=size,downloaded=0,createdAt='2026-12-01T10:00:00Z')
        base = f'http://127.0.0.1:{server.server_port}'
        for idx,name in enumerate(NAMES):
            items.append(item(f'live-{idx}',name,f'{base}/live-{idx}','queued',TOTAL))
        for idx in range(1,14):
            name = f'{ARCHIVE}.part{idx:02d}.rar'
            items.append(item(f'archive-{idx}',name,f'{base}/not-requested-{idx}','paused',1024))
        (cfg/'downloads.json').write_text(json.dumps(dict(items=items,settings=dict(concurrency=2,segments=1,downloadDirectory=str(dst)))),encoding='utf-8')
        env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(path/'Local'),USERPROFILE=str(path),WEBVIEW2_USER_DATA_FOLDER=str(path/'WebView2'))
        with (out/'app.log').open('wb') as log:
            proc=subprocess.Popen([str(exe)],cwd=path,env=env,stdout=log,stderr=subprocess.STDOUT)
        desk=Desktop(backend='uia')
        recorder=None
        try:
            w=wait(lambda:next((x for x in desk.windows(title='You Want Download') if x.is_visible() and x.element_info.process_id==proc.pid),None),'Native review window did not appear',30)
            w.set_focus()
            h=ctypes.c_void_p(w.handle)
            def position(width,height):
                if not user32.SetWindowPos(h,0,ox,oy,width,height,0x14): # no activate or z-order changes
                    raise ctypes.WinError()
            position(large_w,large_h)
            pick(w,ARCHIVE,('Button',),True,17).click_input()
            def select_archive_child():
                return pick(w,'Select '+ARCHIVE+'.part01.rar',('DataItem',),True,6)
            child=select_archive_child()
            child.click_input(coords=(110,max(4,child.rectangle().height()//2)))
            def inspector():
                # During native resize an anonymous UIA ancestor may be a
                # sticky header, document fragment, or stale layout wrapper.
                # Query the application's named region instead. Its label is
                # the actual visible heading + selected filename; do not infer
                # identity from a height threshold or an arbitrary descendant.
                expected='Download details '+ARCHIVE+'.part01.rar'
                diagnostics=[]
                def matching_region():
                    diagnostics.clear()
                    for candidate in w.descendants():
                        kind=candidate.element_info.control_type
                        if kind not in ('Group','Pane','Document') or not candidate.is_visible():
                            continue
                        label=candidate.window_text()
                        if not label.startswith('Download details'):
                            continue
                        diagnostics.append(dict(name=label,type=kind,bounds=str(candidate.rectangle())))
                        if label!=expected:
                            continue
                        # An exact named region must actually contain the visible
                        # close control, excluding a tab group or detached label.
                        if any(child.is_visible() and child.window_text()=='Close details'
                               for child in candidate.descendants(control_type='Button')):
                            return candidate
                    return None
                try:
                    return wait(matching_region,'The selected archive member is no longer the inspector subject',6)
                except AssertionError:
                    image=out/'inspector-subject-diagnostic.png';w.capture_as_image().save(image)
                    if manifest:manifest.add_window(image,w,'Inspector subject diagnostic','classic','en')
                    (out/'inspector-subject-diagnostic.json').write_text(json.dumps(dict(expected=expected,observed=diagnostics,trajectory=measurements),indent=2))
                    raise
            def corner_drag(dx, dy, duration, direction):
                # Query the real window's non-client corner before issuing
                # native pointer input, rather than assuming border thickness.
                initial=w.rectangle()
                start=None
                for inset in (1, 3, 5, 7, 9, 12):
                    x,y=initial.right-inset,initial.bottom-inset
                    answer=ctypes.c_size_t()
                    spec=(x & 0xffff) | ((y & 0xffff) << 16)
                    ok=user32.SendMessageTimeoutW(h,win32con.WM_NCHITTEST,0,spec,2,250,ctypes.byref(answer))
                    if ok and answer.value==17: # HTBOTTOMRIGHT
                        start=(x,y)
                        break
                if start is None:
                    return {'leg':direction,'status':'unverified','reason':'No hittable bottom-right Win32 resize corner in this environment'}
                x,y=start
                win32api.SetCursorPos((x,y))
                win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN,0,0,0,0)
                try:
                    time.sleep(.13)
                    for step in range(1,33):
                        win32api.SetCursorPos((x+round(dx*step/32),y+round(dy*step/32)))
                        time.sleep(duration/32)
                finally:
                    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP,0,0,0,0)
                time.sleep(.2)
                actual=w.rectangle()
                width,height=actual.width()-initial.width(),actual.height()-initial.height()
                verified=abs(width-dx)<=8 and abs(height-dy)<=8
                if verified:inspector()
                return {'leg':direction,'status':'passed' if verified else 'failed',
                        'expected_delta':[dx,dy],'observed_delta':[width,height],
                        'pointer_seconds':duration,'network_bytes':sample_bytes()}
            inspector()
            wait(lambda:all(sample_bytes().get(f'/live-{i}',0)>len(CHUNK) for i in range(len(NAMES))),'Both downloads did not start sending real loopback bytes',15)
            before=sample_bytes()
            if inspector_only:
                def shot(name):
                    img=out/(name+'.png')
                    w.set_focus();time.sleep(.28)
                    w.capture_as_image().save(img)
                    if manifest:manifest.add_window(img,w,name,'classic','en')
                shot('02-expanded-package-and-details')
                for tab,filename in [('Parts','02-details-parts'),('Advanced','02-details-advanced'),('Details','02-details-details')]:
                    pick(w,tab,('Button',),True,9).click_input()
                    inspector()
                    if tab=='Advanced':
                        pick(w,'Configured default connections',('Text','Group','DataItem'),False,8)
                    shot(filename)
                assert all(sample_bytes().get(k,0)>before[k] for k in before)
                (out/'run-notes.json').write_text(json.dumps({'checks':{'expanded-archive':'pass','details-parts-and-advanced':'pass'},
                    'archive_parts':13,'network_before':before,'network_after':sample_bytes(),
                    'limits':'Exact native portable UI Automation and actual loopback traffic.'},indent=2))
                return
            with (out/'ffmpeg.log').open('wb') as video_log:
                recorder=subprocess.Popen([ffmpeg,'-y','-loglevel','error','-f','gdigrab','-framerate','30',
                    '-draw_mouse','1','-offset_x',str(ox),'-offset_y',str(oy),'-video_size',f'{large_w}x{large_h}',
                    '-i','desktop','-vf','scale=trunc(iw/2)*2:trunc(ih/2)*2',
                    '-c:v','libx264','-preset','ultrafast','-crf','24','-pix_fmt','yuv420p',str(video_path)],
                    stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=video_log)
                time.sleep(.6)
                clock=time.monotonic()
                # Continuous Win32 SetWindowPos trajectory; not a sequence of stills or synthetic CSS resizing.
                for target_w,target_h,direction in [(800,560,'contract'),(large_w,large_h,'expand')]:
                    from_w,from_h=(large_w,large_h) if direction=='contract' else (800,560)
                    for i in range(1,81):
                        width=round(from_w+(target_w-from_w)*i/80)
                        height=round(from_h+(target_h-from_h)*i/80)
                        position(width,height)
                        time.sleep(.033)
                        if i in (1,20,40,60,80):
                            rect=w.rectangle()
                            client=wintypes.RECT()
                            if not user32.GetClientRect(h, ctypes.byref(client)):
                                raise ctypes.WinError()
                            measurements.append(dict(leg=direction,at_ms=round((time.monotonic()-clock)*1000),outer_actual=[rect.width(),rect.height()],client=[client.right,client.bottom],requested=[width,height],network_bytes=sample_bytes()))
                            if i==80:
                                assert abs(rect.width()-width)<=3 and abs(rect.height()-height)<=3, measurements[-1]
                    inspector()
                    frame=out/(direction+'-endpoint.png')
                    w.capture_as_image().save(frame)
                    if manifest:manifest.add_window(frame,w,'active Downloads and Details resize '+direction,'classic','en')
                    time.sleep(.35)
                pointer_checks=[]
                dx,dy=large_w-800,large_h-560
                pointer_checks.append(corner_drag(-dx,-dy,1.8,'pointer-contract'))
                if pointer_checks[-1]['status']=='passed':
                    pointer_checks.append(corner_drag(dx,dy,.75,'pointer-expand'))
                else:
                    position(large_w,large_h)
                select_archive_child()
                after=sample_bytes()
                assert all(after.get(k,0)>before[k] for k in before), (before,after)
                if recorder.poll() is not None:
                    raise RuntimeError('Native desktop capture exited unexpectedly')
                recorder.communicate(input=b'q\n',timeout=10)
                if recorder.returncode or not video_path.exists() or video_path.stat().st_size<20_000:
                    raise RuntimeError('Native recording invalid')
            (out/'resize.json').write_text(json.dumps(dict(
                commit=os.environ.get('CANDIDATE'),exe_sha256=sha256(exe.read_bytes()).hexdigest(),
                screen_px=screen,windows_dpi=user32.GetDpiForWindow(h),capture_requested_fps=30,
                native_resize='Win32 SetWindowPos sampled trajectory; not app frame pacing or physical DPI',
                selected_archive='part01 selected via UI Automation; inspector stayed open at each endpoint',
                before=before,after=after,trajectory=measurements,corner_pointer_checks=pointer_checks),indent=2))
        finally:
            if recorder and recorder.poll() is None:
                try: recorder.communicate(input=b'q\n',timeout=5)
                except subprocess.TimeoutExpired: recorder.kill();recorder.wait(3)
            subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
            server.shutdown()


if __name__=='__main__':
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Run only on disposable hosted Windows CI')
    parser=argparse.ArgumentParser()
    parser.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    parser.add_argument('--out',required=True,type=lambda x:Path(x).resolve())
    parser.add_argument('--inspector-only',action='store_true')
    args=parser.parse_args()
    desktop=screen_mode()
    backdrop=None
    try:
        # Put a blank, disposable surface behind the app. A continuous
        # resizing recording must not expose unrelated runner consoles.
        pythonw=Path(sys.executable).with_name('pythonw.exe')
        backdrop=subprocess.Popen([str(pythonw),'-c',
            "import tkinter as t; r=t.Tk(); r.title('YWD QA capture backdrop'); "
            "r.configure(bg='#162135'); r.attributes('-fullscreen', True); r.mainloop()"])
        qa_desktop=Desktop(backend='uia')
        wait(lambda:any(w.is_visible() for w in qa_desktop.windows(title='YWD QA capture backdrop')),
            'Disposable blank recording backdrop did not appear',12)
        capture(args.exe,args.out,inspector_only=args.inspector_only)
    finally:
        if backdrop and backdrop.poll() is None:
            backdrop.terminate()
            backdrop.wait(5)
        if desktop:win32api.ChangeDisplaySettings(desktop,0)
