"""QA-only contingency: observe actual clean native startup, never slow or replace it.

Run on a disposable hosted Windows desktop, not a workstation in use.
Dependencies: preinstalled FFmpeg; Python pillow, pywin32, websocket-client.
Run with no other YWD instances and the exact portable build/receipt at --exe.
"""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import platform
from queue import Queue, Empty
import shutil
import socket
import subprocess
import sys
import tempfile
from threading import Thread
import time
from urllib.request import build_opener, ProxyHandler
import win32gui, win32process
from PIL import ImageGrab
import websocket

COMMIT='01fadbc7255514f2aad809b5f0268269c77c8b85'
SHA='c1ed73f5b21ffb68f015ec48417dd5cfc0b615956fe9940f39dd3af234806e72'
NUM_ROWS=10_000
TITLE='You Want Download'
BACKDROP='YWD disposable blank startup capture'
HTTP=build_opener(ProxyHandler({}))
STATE=r"""(() => {
 const node=document.querySelector('#downloads-screen:not([hidden]) .v2-history-skeleton-row');
 const rect=node?.getBoundingClientRect();
 const inViewport=rect&&rect.width>0&&rect.height>0&&rect.bottom>0&&rect.top<innerHeight;
 const topNode=inViewport&&document.elementFromPoint(rect.x+rect.width/2, Math.max(rect.top+1, 0));
 return {phase:document.documentElement?.dataset.historyState||null,
   visibleSkeleton:Boolean(inViewport&&node.checkVisibility({visibilityProperty:true})&&node.contains(topNode)),
   skeletonCount:document.querySelectorAll('#download-list .v2-history-skeleton-row').length,
   mountedRealRows:document.querySelectorAll('#download-list .download-row[data-id]').length,
   visibleDocument:document.visibilityState==='visible',
   layout:[innerWidth,innerHeight],dpr:devicePixelRatio,
   language:document.documentElement.lang,theme:document.documentElement.dataset.theme||'classic'};
})()"""


def write(path, data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')


def native_window(pid):
    found=[]
    def find(hwnd,_):
        if (win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd)==TITLE
                and win32process.GetWindowThreadProcessId(hwnd)[1]==pid):
            found.append(hwnd)
    win32gui.EnumWindows(find,None)
    return found[0] if found else None


def bounds(hwnd):
    x,y=win32gui.ClientToScreen(hwnd,(0,0))
    _,_,w,h=win32gui.GetClientRect(hwnd)
    dpi=ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(hwnd))
    return {'native_client_px':[w,h],'screen_client_bounds':[x,y,x+w,y+h],
            'outer_bounds':list(win32gui.GetWindowRect(hwnd)),'native_window_dpi':dpi or None,
            'scaling_percent':round(dpi/96*100) if dpi else None}


def genuine(sample):
    return (sample.get('visibleSkeleton') and sample.get('visibleDocument')
            and sample.get('phase') in ('waiting','paging') and sample.get('skeletonCount',0)>0)


def receiver(pipe, frames):
    signalled=False
    for line in pipe:
        k,_,v=line.strip().partition(b'=')
        if not signalled and k==b'frame' and v.isdigit() and int(v)>0:
            frames.put(int(v));signalled=True
        # Always drain progress: a full native pipe can block FFmpeg.
    if not signalled:frames.put(None)


def capture(exe,out):
    if os.name!='nt' or os.getenv('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Disposable hosted Windows environment only')
    if (exe.name!='YWD-Premium-V2-Portable-QA.exe' or
        exe.with_name('COMMIT.txt').read_text(encoding='ascii').strip()!=COMMIT or
        exe.with_name('SHA256SUMS.txt').read_text(encoding='ascii').split()[0]!=SHA or
        hashlib.sha256(exe.read_bytes()).hexdigest()!=SHA):
        raise ValueError('Not the exact verified clean 01fadbc portable')
    if win32gui.FindWindow(None,TITLE):
        raise RuntimeError('Another native app window exists; refusing to run over it')
    ffmpeg=shutil.which('ffmpeg')
    if not ffmpeg:raise RuntimeError('Native FFmpeg recorder not available')
    out.mkdir(parents=True,exist_ok=False)
    u=ctypes.windll.user32
    # Keep Windows geometry in actual screen pixels; no app or test zoom.
    try:u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:pass
    work=wintypes.RECT()
    if not u.SystemParametersInfoW(0x0030,0,ctypes.byref(work),0):
        raise ctypes.WinError()
    css_port=0
    with socket.socket() as reserve:
        reserve.bind(('127.0.0.1',0))
        css_port=reserve.getsockname()[1]
    result={'commit':COMMIT,'exe_sha256':SHA,'run_id':os.getenv('GITHUB_RUN_ID'),
      'environment':platform.platform(),'method':'Native Win32 hosted desktop recording, 30 fps requested; pre-roll blank backdrop. Read-only CDP observations, no artificial waiting in app.',
      'durable_records':NUM_ROWS,'native_work_area':[work.left,work.top,work.right,work.bottom],'capture_requested_fps':30,
      'skeleton_verified':False,'samples':[]}
    with tempfile.TemporaryDirectory(prefix='ywd-native-catch-',ignore_cleanup_errors=True) as scratch:
        temp=Path(scratch)
        conf=temp/'AppData'/'YouWantDownload'
        conf.mkdir(parents=True)
        dst=temp/'Downloads';dst.mkdir()
        (conf/'interface-design').write_text('v2\n')
        (conf/'startup-choice-v1').write_text('dismissed\n')
        items=[dict(id=f'catch-{idx}',fileName=f'Review archive {idx:05}.zip',
            url=f'http://127.0.0.1:1/no-transfer-{idx}',directory=str(dst),
            target=str(dst/f'Review archive {idx:05}.zip'),status='paused',total=1024,downloaded=0,
            createdAt='2026-12-01T10:00:00Z') for idx in range(NUM_ROWS)]
        write(conf/'downloads.json',dict(items=items,settings=dict(concurrency=2,segments=1,
            downloadDirectory=str(dst),autoPaste=False)))
        env=dict(os.environ,APPDATA=str(conf.parent),LOCALAPPDATA=str(temp/'Local'),
            USERPROFILE=str(temp),WEBVIEW2_USER_DATA_FOLDER=str(temp/'WebView2'),
            WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f'--remote-debugging-address=127.0.0.1 --remote-debugging-port={css_port}')
        backdrop=record=app=None
        log=(out/'record.log').open('wb')
        clip=out/'startup-native-contingency.mp4'
        try:
            backdrop_code=(
                f'import tkinter as t; r=t.Tk(); r.title({BACKDROP!r}); '
                'r.configure(bg="#162135"); r.attributes("-fullscreen",True); r.mainloop()')
            backdrop=subprocess.Popen([str(Path(sys.executable).with_name('pythonw.exe')),'-c',backdrop_code])
            blank=None
            deadline=time.monotonic()+10
            while time.monotonic()<deadline:
                h=win32gui.FindWindow(None,BACKDROP)
                if h and win32gui.IsWindowVisible(h) and win32gui.GetForegroundWindow()==h:
                    blank=h;break
                time.sleep(.025)
            if not blank:raise RuntimeError('Verified blank foreground backdrop was unavailable')
            w,h=work.right-work.left,work.bottom-work.top
            w-=w%2;h-=h%2
            record=subprocess.Popen([ffmpeg,'-y','-loglevel','warning','-stats_period','0.1',
                '-progress','pipe:1','-f','gdigrab','-framerate','30','-draw_mouse','0',
                '-offset_x',str(work.left),'-offset_y',str(work.top),'-video_size',f'{w}x{h}',
                '-i','desktop','-an','-c:v','libx264','-preset','ultrafast','-crf','25',
                '-pix_fmt','yuv420p',str(clip)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log)
            frames=Queue();Thread(target=receiver,args=(record.stdout,frames),daemon=True).start()
            try:first_recorded=frames.get(timeout=10)
            except Empty:raise RuntimeError('Native recording never began; did not launch app') from None
            if not first_recorded:raise RuntimeError('Native recorder stopped before launch')
            result['recording_first_frame_before_launch']=first_recorded
            t0=time.perf_counter()
            app=subprocess.Popen([str(exe)],cwd=temp,env=env)
            result['process_id']=app.pid
            ws=None;seq=0;native_seen=None;ready_at=None
            def snapshot():
                nonlocal seq
                seq+=1
                ws.send(json.dumps(dict(id=seq,method='Runtime.evaluate',params=dict(expression=STATE,returnByValue=True))))
                while True:
                    message=json.loads(ws.recv())
                    if message.get('id')==seq:return message['result']['result']['value']
            try:
                while time.perf_counter()-t0<22:
                    hwnd=native_window(app.pid)
                    ts=round((time.perf_counter()-t0)*1000,2)
                    if hwnd and native_seen is None:
                        native_seen=ts
                        result['native_window_first_seen_ms']=ts
                        result['first_native_geometry']=bounds(hwnd)
                    if not ws:
                        try:
                            with HTTP.open(f'http://127.0.0.1:{css_port}/json/list',timeout=.12) as response:
                                targets=json.load(response)
                            target=next(t for t in targets if t.get('type')=='page' and
                                t.get('url','').startswith(('http://wails.localhost','https://wails.localhost')))
                            ws=websocket.create_connection(target['webSocketDebuggerUrl'],timeout=.2,suppress_origin=True)
                        except (OSError,StopIteration,KeyError,websocket.WebSocketException):
                            time.sleep(.012);continue
                    try:before=snapshot()
                    except (OSError,KeyError,websocket.WebSocketException):
                        ws.close();ws=None;time.sleep(.012);continue
                    result['samples'].append(dict(at_ms=ts,**before))
                    if hwnd and not result['skeleton_verified'] and genuine(before) and win32gui.GetForegroundWindow()==hwnd:
                        geometry=bounds(hwnd)
                        frame=ImageGrab.grab(tuple(geometry['screen_client_bounds']),all_screens=True)
                        try:after=snapshot()
                        except (OSError,KeyError,websocket.WebSocketException):after={}
                        # Require both read-only samples to prove the same
                        # waiting surface surrounded native pixel acquisition.
                        if (genuine(after) and before['phase']==after['phase']
                                and before['layout']==after['layout'] and bounds(hwnd)==geometry
                                and win32gui.GetForegroundWindow()==hwnd
                                and frame.size==tuple(geometry['native_client_px'])):
                            photo=out/'native-startup-skeleton.png';frame.save(photo)
                            result['skeleton_verified']=True
                            result['skeleton_capture']={'file':photo.name,'sha256':hashlib.sha256(photo.read_bytes()).hexdigest(),
                                'theme':before['theme'],'language':before['language'],'native_geometry':geometry,
                                'before':before,'after':after,'observed_in_recording':'Timeline overlap only; no exact video frame certified'}
                    if hwnd and before.get('mountedRealRows',0)>0 and win32gui.GetForegroundWindow()==hwnd:
                        ready_at=ts;result['native_rows_seen_ms']=ready_at
                        result['final_native_geometry']=bounds(hwnd)
                        break
                    time.sleep(.012)
            finally:
                if ws:ws.close()
            if ready_at is None:raise RuntimeError('No verified ready WebView/native window before timeout')
            time.sleep(.65)  # Hold the already-loaded native scene in the recording.
        finally:
            if record and record.poll() is None:
                try:
                    record.stdin.write(b'q\n');record.stdin.flush()
                    record.wait(timeout=6)
                except (OSError,subprocess.TimeoutExpired):record.kill();record.wait(3)
            log.close()
            if app and app.poll() is None:
                subprocess.run(['taskkill','/pid',str(app.pid),'/t','/f'],capture_output=True,check=False)
            if backdrop and backdrop.poll() is None:backdrop.terminate();backdrop.wait(timeout=5)
            if record and record.returncode==0 and clip.is_file() and clip.stat().st_size>4096:
                result['recording']={'file':clip.name,'sha256':hashlib.sha256(clip.read_bytes()).hexdigest()}
            if result['skeleton_verified']:
                proof=result['skeleton_capture']
                g=proof['native_geometry']
                write(out/'CAPTURE-MANIFEST.json', dict(schema_version=1,candidate_commit=COMMIT,portable_sha256=SHA,
                    environment=dict(os=result['environment'],runner_environment=os.getenv('RUNNER_ENVIRONMENT'),
                        run_id=os.getenv('GITHUB_RUN_ID'),job=os.getenv('GITHUB_JOB'),capture_source=result['method']),
                    screenshots=[dict(file=proof['file'],component='native-startup-skeleton',theme=proof['theme'],
                        language=proof['language'],image_px=g['native_client_px'],client_px=g['native_client_px'],
                        window_dpi=g['native_window_dpi'],scaling_percent=g['scaling_percent'],file_sha256=proof['sha256'],
                        work_area_bounds_px=result['native_work_area'],webview_css=proof['before']['layout'])]))
            else:
                result['skeleton_limitation']='No stable real skeleton observed on both sides of native pixel acquisition. Do not label video frames as skeleton without independent visual verification.'
            write(out/'native-startup-contingency.json',result)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe',required=True,type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('--out',required=True,type=lambda p:Path(p).resolve())
    args=parser.parse_args()
    capture(args.exe,args.out)
