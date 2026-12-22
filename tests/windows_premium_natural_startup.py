"""QA-only contingency: observe actual clean native startup, never slow or replace it.

Run on a disposable hosted Windows desktop, not a workstation in use.
Dependencies: preinstalled FFmpeg; Python pillow, pywin32, pywinauto.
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
import subprocess
import sys
import tempfile
from threading import Thread
import time
import win32gui, win32process
from PIL import ImageGrab
from pywinauto import Desktop
from pywinauto.uia_element_info import IUIA
from windows_portable_capture import require_expected_receipt

LEGACY_PIN=('01fadbc7255514f2aad809b5f0268269c77c8b85',
            'c1ed73f5b21ffb68f015ec48417dd5cfc0b615956fe9940f39dd3af234806e72')
NUM_ROWS=10_000
TITLE='You Want Download'
BACKDROP='YWD disposable blank startup capture'
FIRST_LOAD='loading download history'
PAGING='loading more downloads'
ROW_PREFIX='review archive '


def caption(name):
    return ' '.join((name or '').casefold().rstrip('….').split())


def startup_state(nodes, total):
    """Classify observed native captions; a header alone cannot prove skeletons."""
    clean=[dict(text=caption(n['name']), bounds=n['bounds']) for n in nodes]
    marker=next((x for x in clean if x['text']=='filter and sort'),None)
    rows=[n for n in clean if ROW_PREFIX in n['text'] and '.zip' in n['text']]
    outside_hero=[n for n in clean if n['text']==FIRST_LOAD and marker
        and n['bounds'][1]>=marker['bounds'][3]-2]
    footer=any(n['text']==PAGING for n in clean)
    total_caption=any(n['text']==f'{total:,} downloads' or n['text'].startswith(f'{total:,} downloads ·') for n in clean)
    phase=('hydrated' if rows and total_caption and not footer else
           'progressive' if rows and footer else
           'skeleton' if outside_hero and not rows and not footer else
           'unclassified')
    return {'state':phase,'rows_observed':len(rows),'footer_pending':footer,
            'exact_total_caption':total_caption,'in_list_loading_label':bool(outside_hero)}


class NativeStartupObserver:
    """Read painted Windows UIA controls; never use a WebView debug endpoint."""
    def __init__(self):
        # Initialize COM/UIA before launch and before timing observation.
        self.desktop=Desktop(backend='uia')
        self.mode='UIA Window descendants'
        try:
            api=IUIA()
            self.client,self.ids=api.iuia,api.UIA_dll
            request=self.client.CreateCacheRequest()
            for prop in ('Name','BoundingRectangle','IsOffscreen'):
                request.AddProperty(getattr(self.ids,'UIA_'+prop+'PropertyId'))
            self.cache=request
            self.condition=self.client.CreateTrueCondition()
            self.mode='UIA batched cached name, bounds and offscreen properties'
        except Exception as error:
            self.cache=None
            self.cache_failure=str(error)

    def snapshot(self, hwnd, client_bounds):
        x1,y1,x2,y2=client_bounds
        def inside(rect):
            return (rect[2]>rect[0] and rect[3]>rect[1]
                 and rect[0]<x2 and rect[2]>x1 and rect[1]<y2 and rect[3]>y1)
        if self.cache is not None:
            try:
                root=self.client.ElementFromHandle(hwnd)
                visible=root.FindAllBuildCache(self.ids.TreeScope_Descendants,self.condition,self.cache)
                result=[]
                for idx in range(visible.Length):
                    elem=visible.GetElement(idx)
                    if elem.CachedIsOffscreen:continue
                    name=elem.CachedName
                    if not name:continue
                    rect=elem.CachedBoundingRectangle
                    box=[rect.left,rect.top,rect.right,rect.bottom]
                    if inside(box):result.append(dict(name=name,bounds=box))
                return result
            except Exception as error:
                self.cache_failure=str(error)
                # If this runner lacks cache support, a standard native query
                # is slower but does not reduce capture verification criteria.
                self.cache=None
                self.mode='UIA Window descendants (cache fallback)'
        result=[]
        for element in self.desktop.window(handle=hwnd).descendants():
            if not element.is_visible():continue
            name=element.window_text()
            if not name:continue
            rect=element.rectangle()
            box=[rect.left,rect.top,rect.right,rect.bottom]
            if inside(box):result.append(dict(name=name,bounds=box))
        return result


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


def receiver(pipe, frames):
    signalled=False
    for line in pipe:
        k,_,v=line.strip().partition(b'=')
        if not signalled and k==b'frame' and v.isdigit() and int(v)>0:
            frames.put(int(v));signalled=True
        # Always drain progress: a full native pipe can block FFmpeg.
    if not signalled:frames.put(None)


def capture(exe,out,rows=NUM_ROWS):
    if os.name!='nt' or os.getenv('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Disposable hosted Windows environment only')
    commit, digest=require_expected_receipt(exe,LEGACY_PIN)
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
    observer=NativeStartupObserver()
    result={'commit':commit,'exe_sha256':digest,'run_id':os.getenv('GITHUB_RUN_ID'),
      'environment':platform.platform(),'method':'Native Win32 hosted desktop recording, 30 fps requested; verified blank pre-roll and genuine UI Automation observations. No debugger, app delay, hook, or instrumentation.',
      'durable_records':rows,'native_work_area':[work.left,work.top,work.right,work.bottom],'capture_requested_fps':30,
      'skeleton_verified':False,'progressive_verified':False,'hydrated_verified':False,'samples':[]}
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
            createdAt='2026-12-01T10:00:00Z') for idx in range(rows)]
        write(conf/'downloads.json',dict(items=items,settings=dict(concurrency=2,segments=1,
            downloadDirectory=str(dst),autoPaste=False)))
        env=dict(os.environ,APPDATA=str(conf.parent),LOCALAPPDATA=str(temp/'Local'),
            USERPROFILE=str(temp),WEBVIEW2_USER_DATA_FOLDER=str(temp/'WebView2'))
        for key in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):
            env.pop(key,None)
        backdrop=record=app=None
        log=(out/'record.log').open('wb')
        clip=out/'startup-native-contingency.mp4'
        try:
            backdrop_code=(
                f'import tkinter as t; r=t.Tk(); r.title({BACKDROP!r}); '
                'r.configure(bg="#162135"); r.attributes("-fullscreen",True); '
                'r.update(); r.lift(); r.focus_force(); r.mainloop()')
            backdrop=subprocess.Popen([sys.executable,'-c',backdrop_code],
                creationflags=subprocess.CREATE_NO_WINDOW,stdout=log,stderr=log)
            blank=None
            backdrop_hwnd=None
            demoted=False
            deadline=time.monotonic()+15
            capture_box=(work.left,work.top,work.right,work.bottom)
            # Foreground activation can be denied on the runner while the
            # browser or another window owns focus. Locate the exact fixture
            # HWND by PID/title, temporarily raise it, and verify unobstructed
            # pixels again AFTER removing topmost before launching the app.
            while time.monotonic()<deadline and backdrop.poll() is None:
                if not backdrop_hwnd:
                    found=[]
                    def locate(w,_):
                        if (win32gui.IsWindowVisible(w) and win32gui.GetWindowText(w)==BACKDROP
                                and win32process.GetWindowThreadProcessId(w)[1]==backdrop.pid):
                            found.append(w)
                    win32gui.EnumWindows(locate,None)
                    backdrop_hwnd=found[0] if found else None
                foreground=win32gui.GetForegroundWindow()
                result['last_blank_foreground']={'title':win32gui.GetWindowText(foreground),
                    'pid':win32process.GetWindowThreadProcessId(foreground)[1]} if foreground else None
                if backdrop_hwnd:
                    result['last_blank_backdrop_bounds']=list(win32gui.GetWindowRect(backdrop_hwnd))
                    probe=ImageGrab.grab(bbox=capture_box,all_screens=True).convert('RGB')
                    extrema=probe.getextrema()
                    result['last_blank_probe_extrema']=extrema
                    if foreground==backdrop_hwnd and extrema==((22,22),(33,33),(53,53)):
                        if demoted and not (win32gui.GetWindowLong(backdrop_hwnd,-20)&8):
                            blank=backdrop_hwnd
                            result['blank_backdrop_demoted_verified']=True
                            break
                        win32gui.SetWindowPos(backdrop_hwnd,-2,0,0,0,0,0x0043)
                        demoted=True
                        time.sleep(.1)
                        continue
                    demoted=False
                    win32gui.SetWindowPos(backdrop_hwnd,-1,0,0,0,0,0x0043)
                    try:win32gui.SetForegroundWindow(backdrop_hwnd)
                    except Exception:pass
                time.sleep(.025)
            result['blank_backdrop_pixels_verified']=blank is not None
            if not blank:
                result['blank_backdrop_process_exit']=backdrop.poll()
                raise RuntimeError('Verified blank foreground backdrop was unavailable')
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
            native_seen=None
            deadline=time.perf_counter()+45
            while time.perf_counter()<deadline:
                hwnd=native_window(app.pid)
                ts=round((time.perf_counter()-t0)*1000,2)
                if hwnd and native_seen is None:
                    native_seen=ts
                    result['native_window_first_seen_ms']=ts
                    result['first_native_geometry']=bounds(hwnd)
                if not hwnd or win32gui.GetForegroundWindow()!=hwnd:
                    time.sleep(.015);continue
                geometry=bounds(hwnd)
                try:
                    before=startup_state(observer.snapshot(hwnd,geometry['screen_client_bounds']),rows)
                except Exception as error:
                    result['last_uia_error']=str(error);time.sleep(.02);continue
                elapsed=round((time.perf_counter()-t0)*1000,2)
                result['samples'].append(dict(at_ms=elapsed,sample_duration_ms=round(elapsed-ts,2),**before))
                phase=before['state']
                if phase=='unclassified' or result[phase+'_verified']:
                    time.sleep(.012);continue
                frame=ImageGrab.grab(tuple(geometry['screen_client_bounds']),all_screens=True)
                try:after=startup_state(observer.snapshot(hwnd,geometry['screen_client_bounds']),rows)
                except Exception as error:
                    result['last_uia_error']=str(error);continue
                if (after['state']!=phase or bounds(hwnd)!=geometry
                        or win32gui.GetForegroundWindow()!=hwnd or frame.size!=tuple(geometry['native_client_px'])):
                    continue
                photo=out/('native-startup-'+phase+'.png')
                frame.save(photo)
                result[phase+'_verified']=True
                result[phase+'_capture']={'file':photo.name,'sha256':hashlib.sha256(photo.read_bytes()).hexdigest(),
                    'theme':'classic','language':'en','native_geometry':geometry,
                    'before':before,'after':after,
                    'observation_ms':elapsed,
                    'source':'UIA native semantic state bracketing the actual Win32 capture'}
                if phase=='hydrated':
                    result['native_rows_seen_ms']=elapsed
                    result['final_native_geometry']=geometry
                    break
            result['accessibility_observer']=observer.mode
            if hasattr(observer,'cache_failure'):result['uia_cache_fallback']=observer.cache_failure
            if not result['hydrated_verified']:
                raise RuntimeError('Native app did not expose both the seeded rows and the exact hydrated count through UIA')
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
            screens=[]
            for phase in ('skeleton','progressive','hydrated'):
                if not result[phase+'_verified']:continue
                proof=result[phase+'_capture']
                g=proof['native_geometry']
                screens.append(dict(file=proof['file'],component='native-startup-'+phase,
                    theme=proof['theme'],language=proof['language'],image_px=g['native_client_px'],
                    client_px=g['native_client_px'],window_dpi=g['native_window_dpi'],
                    scaling_percent=g['scaling_percent'],file_sha256=proof['sha256'],
                    work_area_bounds_px=result['native_work_area'],webview_css=None))
            if screens:
                write(out/'CAPTURE-MANIFEST.json', dict(schema_version=1,candidate_commit=commit,portable_sha256=digest,
                    environment=dict(os=result['environment'],runner_environment=os.getenv('RUNNER_ENVIRONMENT'),
                        run_id=os.getenv('GITHUB_RUN_ID'),job=os.getenv('GITHUB_JOB'),capture_source=result['method']),
                    screenshots=screens))
            if not result['skeleton_verified']:
                result['skeleton_limitation']='No stable in-list skeleton label with no real rows was observed on both sides of native pixel acquisition. Do not infer skeleton from the header or progressive status.'
            if not result['progressive_verified']:
                result['progressive_limitation']='No stable true Loading more downloads footer with already loaded real rows was bracketed. Video review may independently distinguish that state.'
            write(out/'native-startup-contingency.json',result)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe',required=True,type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('--out',required=True,type=lambda p:Path(p).resolve())
    parser.add_argument('--records',type=int,default=NUM_ROWS,choices=range(1000,25001),
                        metavar='1000–25000',help='Natural durable paused rows. No added latency.')
    args=parser.parse_args()
    capture(args.exe,args.out,args.records)
