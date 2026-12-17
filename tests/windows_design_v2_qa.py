"""Isolated Windows QA: exact production webview, real Wails bindings and local files."""
from hashlib import sha256
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import ctypes
from datetime import datetime, timedelta, timezone
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time
import win32api
import win32con
import win32clipboard
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
from pywinauto import mouse
from PIL import ImageGrab
from windows_portable_capture import NativeManifest, WebViewObserver, record_region

ARCHIVE = 'Debian workstation recovery'
FIXTURE = bytes(range(256)) * 65536
fast = Event()
retry_released = Event()
requests = []

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_HEAD(self): self.respond(False)
    def do_GET(self): self.respond(True)
    def respond(self, write):
        if self.path.startswith('/missing'): self.send_error(404); return
        if self.path.startswith('/retry-proof') and not retry_released.is_set(): self.send_error(503); return
        if self.path in ('/installed-toolbar-fixture','/installed-toolbar-fixture-dark'):
            # Link display only: the reserved example.com URLs are never
            # fetched or started by this end-to-end handoff check.
            dark=self.path.endswith('-dark')
            names=('بخش آرشیو آزمایشی','جزء الأرشيف التجريبي') if dark else ('Fixture archive part','Fixture archive part')
            links=''.join(f'<a href="https://downloads.example.com/final-proof.part{i:02d}.rar">{names[i%2]} {i:02d}</a>' for i in range(1,14))
            colors=('#090f1a','#eef3ff','#141f31','#82aaff') if dark else ('#edf1f8','#182130','#ffffff','#164ac5')
            title,copy=('آزمایش انتخاب پیوندها','سیزده فایل قابل انتخاب است؛ این آزمون دانلودی را شروع نمی‌کند.') if dark else (
                'Archive selection fixture','Thirteen selectable files. Nothing is downloaded by this check.')
            html=(f'<!doctype html><html lang="{"fa" if dark else "en"}" dir="{"rtl" if dark else "ltr"}"><meta charset=utf-8><title>YWD installed toolbar test</title>'
                f'<style>body{{background:{colors[0]};color:{colors[1]};font:16px Segoe UI,sans-serif;padding:42px}}'
                f'main{{max-width:680px;margin:auto;padding:28px;background:{colors[2]};border-radius:14px}}'
                f'a{{display:block;color:{colors[3]};padding:7px;line-height:20px}}</style>'
                f'<main><h1>{title}</h1><p>{copy}</p>'+
                links+'<a href="https://downloads.example.com/article">Ordinary navigation link</a></main>').encode()
            self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(html)));self.end_headers()
            if write:self.wfile.write(html)
            return
        start, stop = 0, len(FIXTURE)-1
        span = re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
        if span:
            start=int(span[1]); stop=min(int(span[2]) if span[2] else stop,stop)
            if start>stop: self.send_error(416);return
        requests.append((self.path, start, stop, write))
        self.send_response(206 if span else 200)
        if span: self.send_header('Content-Range',f'bytes {start}-{stop}/{len(FIXTURE)}')
        self.send_header('Content-Length',str(stop-start+1))
        self.send_header('Content-Type','application/octet-stream')
        self.send_header('Accept-Ranges','bytes')
        self.send_header('ETag','"design-v2-qa-fixture-v1"')
        self.end_headers()
        if write:
            try:
                for i in range(start,stop+1,32768):
                    self.wfile.write(FIXTURE[i:min(i+32768,stop+1)])
                    if (self.path=='/switch-proof.bin' and not fast.is_set()) or self.path.startswith('/resource-6-'): time.sleep(.095)
                    if self.path.startswith('/premium-live/'):
                        # Intentionally varying real loopback writes; the UI still samples the engine.
                        band=(i//(32768*19) + int('workstation' in self.path))%5
                        time.sleep((.10,.19,.075,.15,.22)[band])
            except (OSError,ConnectionError): pass

def wait(check, why, seconds=30):
    end=time.monotonic()+seconds
    err=None
    while time.monotonic()<end:
        try:
            if result:=check(): return result
        except Exception as e: err=e
        time.sleep(.25)
    raise AssertionError(f'{why} ({err})')

def pick(window,name,kinds=('Button',),prefix=False,timeout=12):
    def locate():
        for control in window.descendants():
            if control.element_info.control_type not in kinds or not control.is_visible():
                continue
            label=control.window_text()
            if label==name or prefix and label.startswith(name):
                return control
    return wait(locate,f'control not found: {name}',timeout)

def click(window,name,kinds=('Button',),prefix=False,timeout=12):
    target=pick(window,name,kinds,prefix,timeout)
    target.click_input()
    return target

def clipboard(window,text):
    def acquire():
        win32clipboard.OpenClipboard(window.handle)
        return True
    wait(acquire,'could not access isolated clipboard',5)
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT,text)
    finally:
        win32clipboard.CloseClipboard()

def read_size(window):
    r=window.rectangle()
    return r.width(),r.height()

def screen_mode(prefer_large=False):
    try:
        current=win32api.EnumDisplaySettings(None,win32con.ENUM_CURRENT_SETTINGS)
        min_width,min_height=(2560,1440) if prefer_large else (1920,1080)
        if current.PelsWidth>=min_width and current.PelsHeight>=min_height:
            return current
        modes=[];i=0
        while True:
            try: mode=win32api.EnumDisplaySettings(None,i);i+=1
            except Exception: break
            if mode.PelsWidth>=1600 and mode.PelsHeight>=940 and mode.BitsPerPel==32:
                modes.append(mode)
        # Prefer the largest requested resolution on the clean visual lane;
        # lower available modes never overwrite a larger working desktop.
        if prefer_large:
            modes=[m for m in modes if (m.PelsWidth,m.PelsHeight)>(current.PelsWidth,current.PelsHeight)]
            modes.sort(key=lambda m:(not(m.PelsWidth>=2560 and m.PelsHeight>=1440),
                not(m.PelsWidth>=1920 and m.PelsHeight>=1080),
                abs(m.PelsWidth-2560)+abs(m.PelsHeight-1440)))
        else:
            modes.sort(key=lambda m:(not(m.PelsWidth>=1920 and m.PelsHeight>=1080),abs(m.PelsWidth-1920)+abs(m.PelsHeight-1080)))
        for mode in modes:
            if win32api.ChangeDisplaySettings(mode,0)==win32con.DISP_CHANGE_SUCCESSFUL:
                return current
    except Exception as error:
        print(f'Could not enlarge runner desktop: {error}',flush=True)
    return None

def main(*, exe_path=None, out_path=None, clean=False, helper_path=None):
    sys.stdout.reconfigure(encoding='utf-8',errors='backslashreplace')
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':
        raise RuntimeError('Native QA requires a disposable Windows GitHub runner.')
    out=Path(out_path or 'qa-design-v2').resolve();out.mkdir(exist_ok=True, parents=True)
    exe=Path(exe_path or sys.argv[1]).resolve(strict=True)
    manifest=NativeManifest(out/'CAPTURE-MANIFEST.json',exe) if clean else None
    observer=WebViewObserver() if clean else None
    last_metadata={}
    if manifest:
        expected_source=os.getenv('YWD_EXACT_SOURCE_SHA') or os.getenv('GITHUB_SHA')
        if expected_source and expected_source!=manifest.commit:
            raise ValueError('Portable receipt does not match the candidate under test')
        manifest.flush()
    current=screen_mode(prefer_large=clean)
    taskbar=ctypes.windll.user32.FindWindowW('Shell_TrayWnd',None)
    taskbar_was_visible=bool(taskbar and ctypes.windll.user32.IsWindowVisible(taskbar))
    if taskbar_was_visible:ctypes.windll.user32.ShowWindow(taskbar,0)
    results={}
    failures={}
    limitations={}
    with tempfile.TemporaryDirectory(prefix='ywd-v2-native-',ignore_cleanup_errors=True) as temp, ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        host=f'http://127.0.0.1:{server.server_port}'
        profile=Path(temp)
        downloads=profile/'Downloads'; downloads.mkdir()
        config=profile/'AppData'/'Roaming'/'YouWantDownload';config.mkdir(parents=True)
        (config/'startup-choice-v1').write_text('dismissed\n')
        rows=[]
        for i in range(1,14):
            name=f'{ARCHIVE}.part{i:02d}.rar'
            p=downloads/name
            complete=i<=7
            size=2**20*(24+i)
            if complete:
                with p.open('wb') as f: f.truncate(size)
            rows.append(dict(id=f'part-{i:02d}',url=f'{host}/part{i}',fileName=name,directory=str(downloads),target=str(p),status='completed' if complete else 'paused',total=size,downloaded=size if complete else 0,createdAt='2026-12-01T10:00:00Z'))
        for i,(name,status) in enumerate([('Graphics driver.exe','completed'),('Archived project notes.pdf','completed'),('Resource artwork.zip','paused'),('Conference videos.mp4','paused'),('Missing report.pdf','error')]):
            p=downloads/name
            if status=='completed':p.write_bytes(bytes(1024))
            rows.append(dict(id=f'file-{i}',url=f'{host}/retry-proof.bin' if i==4 else f'{host}/archive-{i}',fileName=name,directory=str(downloads),target=str(p),status=status,total=1024,downloaded=1024 if status=='completed' else 0,error='HTTP 404' if status=='error' else '',createdAt='2026-12-01T11:00:00Z'))
        for i,row in enumerate(x for x in rows if x['id']=='file-3'):
            row.update(queueId='qa-queue',queuePosition=i+1,queueHeld=True)
        seeded=downloads/'switch-proof.bin'
        rows.append(dict(id='active-proof',url=host+'/switch-proof.bin',fileName=seeded.name,directory=str(downloads),target=str(seeded),status='queued',downloaded=0,createdAt='2026-12-01T12:00:00Z'))
        queue_specs=[('qa-queue','Workstation setup'),('training','Training resources'),('media','Media production'),('research','Research library'),('archive','Monthly archive'),('shared','Shared downloads')]
        for index,(qid,_) in enumerate(queue_specs):
            for offset in range(1,index%3+4):
                name=f'Queue resource {index+1}-{offset}.zip'
                rows.append(dict(id=f'q-{qid}-{offset}',url=f'{host}/resource-{index+1}-{offset}.zip',fileName=name,directory=str(downloads),target=str(downloads/name),status='held',queueId=qid,queuePosition=offset+(qid=='qa-queue'),queueHeld=True,total=2**20*(18+index),createdAt='2026-12-01T10:00:00Z'))
        long_name='Long archive - گزارش بازبینی پروژه - 確認資料 and many extended words describing the release assembly version for multiple destinations - snapshot-2026.tar.gz'
        long_folder=downloads/'Bilingual delivery files - نسخه آزمایشی'/'Extremely long distribution workspace - archive and translation comparison'
        long_folder.mkdir(parents=True)
        long_url=host+'/download-reports?workspace=archive&token=fixture-only-'+('a'*85)
        rows.append(dict(id='qa-long',url=long_url,fileName=long_name,directory=str(long_folder),target=str(long_folder/long_name),status='error',total=2**20,error='QA fixture: connection closed while reading '+long_url,createdAt='2026-12-01T13:00:00Z'))
        review_long_queue='Nightly archive — بسته پژوهشی فارسی — 週次バックアップ distribution queue'
        queue_specs.append(('qa-long-queue',review_long_queue))
        settings=dict(concurrency=3,segments=1,downloadDirectory=str(downloads),networkMode='system',interfaces=[],retries=2,autoPaste=False)
        for i,name in enumerate(['Windows Workstation Recovery.iso','Studio Render Sources.rar']):
            rows.insert(i,dict(id=f'premium-live-{i}',url=f'{host}/premium-live/'+('workstation' if i==0 else 'render'),
                fileName=name,directory=str(downloads),target=str(downloads/name),status='paused',total=len(FIXTURE),
                downloaded=0,createdAt=f'2026-12-01T14:0{i}:00Z'))
        review_queues=[dict(id=qid,name=name,concurrency=2) for qid,name in queue_specs]
        future=datetime.now(timezone.utc)+timedelta(days=5)
        # Test a single-span once schedule at deterministic local hours.
        # Taking the current hour could accidentally cover midnight and
        # correctly produce two spans, duplicating the overnight scenario.
        daytime=future.astimezone().replace(hour=10,minute=0,second=0,microsecond=0)
        review_queues[1].update(scheduledAt=daytime.isoformat(),stopAt=(daytime+timedelta(hours=2)).isoformat())
        for index,start,end in [(2,'08:30','14:00'),(3,'22:30','02:00')]:
            review_queues[index]['weeklySchedule']=dict(localTime=start,endLocalTime=end,weekdays=[int(future.strftime('%w'))],timeZone='UTC',nextAt=future.isoformat())
        (config/'downloads.json').write_text(json.dumps({'items':rows,'settings':settings,'queues':review_queues}),encoding='utf-8')
        env=dict(os.environ,APPDATA=str(config.parent),USERPROFILE=str(profile))
        if observer:
            env.update(observer.env())
            env['WEBVIEW2_USER_DATA_FOLDER']=str(profile/'WebView2')
            env['LOCALAPPDATA']=str(profile/'Local')
        desktop=Desktop(backend='uia')
        def launch(process_env=None):
            proc=subprocess.Popen([str(exe)],env=process_env or env,stdout=(out/'app.log').open('ab'),stderr=subprocess.STDOUT)
            return proc
        proc=launch()
        def window(old_pid=None,title='You Want Download'):
            def match():
                return next((w for w in desktop.windows(title=title) if w.is_visible() and w.element_info.process_id!=old_pid),None)
            return wait(match,f'window {title} did not open',40)
        layout_samples={}
        def sample_layout(w,name):
            w.set_focus()
            if observer:
                sample=wait(observer.layout,'Read-only WebView2 CDP geometry observer unavailable',12)
                layout_samples[name]=sample
                return sample
            def read_trace():
                win32clipboard.OpenClipboard(w.handle)
                try:
                    value=win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
                    return json.loads(value.removeprefix('YWD-QA-LAYOUT:')) if value.startswith('YWD-QA-LAYOUT:') else None
                finally:win32clipboard.CloseClipboard()
            clipboard(w,'YWD-QA-LAYOUT-PENDING')
            send_keys('^%{F8}')
            data=wait(read_trace,'No native WebView computed-style response',8)
            layout_samples[name]=data
            return data
        def pic(w,name,*,hover=False):
            reason=None
            meta={}
            is_main=w.window_text()=='You Want Download'
            if observer:
                try:
                    meta=observer.chrome() if is_main else last_metadata.copy()
                    if is_main:last_metadata.update(meta)
                except Exception as error:
                    reason=str(error)
            if not hover:
                w.set_focus()
                r=w.rectangle()
                mouse.move(coords=(max(0,r.left-6),max(0,r.top-6)))
                time.sleep(.35)
            img=w.capture_as_image()
            if not img or not img.getbbox():raise AssertionError('window screenshot is blank')
            path=out/(name+'.png')
            img.save(path)
            if manifest:
                # The secondary window inherits the theme/language but has
                # independent Win32 client dimensions and DPI measurement.
                css=({k:meta.get(k) for k in ('width','height','dpr')} if is_main and meta else None)
                manifest.add_window(path,w,name,meta.get('theme') or None,meta.get('language') or None,css=css)
                if reason:limitations['capture-metadata-'+name]=reason
            print(f'CAPTURE {name} {img.width}x{img.height}',flush=True)
            return sha256(img.tobytes()).hexdigest()
        def browser_pic(page,name):
            path=out/(name+'.png');page.screenshot(path=str(path))
            if manifest:
                css=page.evaluate('() => ({width:innerWidth,height:innerHeight,dpr:devicePixelRatio,lang:document.documentElement.lang})')
                dpi=ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(ctypes.windll.user32.GetForegroundWindow()))
                manifest.add(path,name,'dark' if 'dark' in name else 'light',css['lang'],
                    client_px=[round(css['width']*css['dpr']),round(css['height']*css['dpr'])],
                    window_dpi=dpi or None, scaling_percent=round(dpi/96*100) if dpi else None, webview_css=css,
                    capture_source='Windows Chromium, actual installed extension')
        def did_record(w,name,action):
            # Capture only the active application bounds, not unrelated desktop content.
            r=w.rectangle()
            if clean:
                path=out/(name+'.mp4')
                with record_region(path,(r.left,r.top,r.width(),r.height())): action()
                if not path.is_file(): limitations[name]='Native FFmpeg recording unavailable; no substitute supplied.'
                return
            box=(r.left,r.top,r.right,r.bottom)
            buffer=[];errors=[];stop=Event()
            def frames():
                start=time.monotonic()
                while not stop.is_set() and time.monotonic()-start<5:
                    try: buffer.append(ImageGrab.grab(bbox=box).convert('RGB'))
                    except Exception as error: errors.append(str(error));return
                    stop.wait(.14)
            w.set_focus()
            thread=Thread(target=frames,daemon=True);thread.start()
            try:
                time.sleep(.28)
                action()
                time.sleep(.65)
            finally:
                stop.set();thread.join(2)
                if len(buffer)>=4:
                    for f in buffer:
                        f.thumbnail((900,620))
                    buffer[0].save(out/(name+'.gif'),save_all=True,append_images=buffer[1:],duration=150,loop=0,disposal=2)
                else:
                    limitations[name]='Native frame sampling unavailable: '+(errors[0] if errors else 'too few frames')
        def attempt(key,fn):
            try:
                fn()
                results[key]='pass'
            except Exception as error:
                failures[key]=str(error)
                print(f'QA {key}: {error}',flush=True)
                visible=next((x for x in desktop.windows(title='You Want Download') if x.is_visible()),None)
                if visible:
                    try:
                        names=[(x.element_info.control_type,x.window_text()) for x in visible.descendants() if x.is_visible()]
                        (out/f'error-{key}.json').write_text(json.dumps({'controls':names,'requests':requests,'error':str(error)},indent=2))
                    except Exception:pass
        def resize(w,ww,hh):
            safe_x=0 if win32api.GetSystemMetrics(0)-ww<24 else 12
            safe_y=0 if win32api.GetSystemMetrics(1)-hh<34 else 16
            ok=ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(w.handle),0,safe_x,safe_y,ww,hh,0x04)
            assert ok,'native SetWindowPos failed'
            time.sleep(.25)
            return read_size(w)
        def select(w,name):
            return click(w,name,('TabItem','Button'),prefix=True)
        def action(w,name):
            return click(w,name,prefix=True)
        def change(w,design,via_updates=False):
            w.set_focus()
            if via_updates:
                action(w,'Updates')
                try:
                    pick(w,'Try Design Version 2',timeout=4)
                except AssertionError:
                    # After a process restart, the first native mouse click may
                    # only activate the window. Retrying navigation is reversible.
                    button=pick(w,'Updates',prefix=True)
                    button.invoke()
                action(w,'Try Design Version 2')
            else:
                action(w,'Settings')
                select(w,'Appearance')
                if design=='v2':
                    action(w,'Version 2')
                else:
                    action(w,'Original')
            pid=w.element_info.process_id
            action(w,'Apply and restart')
            after=window(pid)
            expected='Search or paste a link' if design=='v2' else 'Tasks'
            pick(after,expected,('Button','MenuItem','Group','Text'),True,30)
            return after
        try:
            old=window()
            pick(old,'Add URL',('Button',),True,30)
            pic(old,'00-original')
            def restart_check():
                wait(lambda:any(name=='/switch-proof.bin' and write and stop-start>32768 for name,start,stop,write in requests),'test transfer never started',20)
                time.sleep(2)
                old.set_focus();send_keys('^f')
                edit=pick(old,'Search downloads',('Edit',),True,8)
                edit.click_input();send_keys('switch-proof.bin',with_spaces=True)
                before_pause=len(requests)
                action(old,'Pause switch-proof.bin')
                wait(lambda:pick(old,'Resume switch-proof.bin',('Button',),True,2),'real download did not pause',12)
                action(old,'Resume switch-proof.bin')
                wait(lambda:any(n=='/switch-proof.bin' and st>0 and en-st>32768 and wr for n,st,en,wr in requests[before_pause:]),'manual Resume did not request its partial range',12)
                before_switch=len(requests)
                v2=change(old,'v2')
                wait(lambda:any(start>0 and write and stop-start>32768 for name,start,stop,write in requests[before_switch:] if name=='/switch-proof.bin'),'the transfer did not resume from partial bytes in V2',18)
                preview_w=min(1440,win32api.GetSystemMetrics(0)-24)
                preview_h=min(900,win32api.GetSystemMetrics(1)-36)
                resize(v2,preview_w,preview_h)
                time.sleep(1.05)
                pic(v2,'01-live-transfer')
                count=len(requests)
                before=change(v2,'original')
                wait(lambda:len([1 for n,s,e,w in requests[count:] if n=='/switch-proof.bin' and w and s>0])>0,'the transfer did not resume after returning to Original',18)
                fast.set()
                path=downloads/'switch-proof.bin'
                wait(lambda:path.exists() and path.stat().st_size==len(FIXTURE),'test transfer did not finish',25)
                assert sha256(path.read_bytes()).digest()==sha256(FIXTURE).digest()
                assert next(x for x in json.loads((config/'downloads.json').read_text(encoding='utf-8-sig'))['items'] if x['id']=='file-2')['status']=='paused'
                print('PASS: Original -> V2 -> Original with real active transfer; exact bytes verified.',flush=True)
            attempt('active-download-switch',restart_check)
            fast.set()
            w=window()
            selection=(config/'interface-design')
            def enter_review():
                nonlocal w
                if not selection.exists() or selection.read_text().strip()!='v2':
                    w=change(w,'v2',via_updates=True)
                else:
                    pick(w,'Search or paste a link',('Button',),True,20)
            attempt('open-v2-via-settings',enter_review)
            if 'open-v2-via-settings' in failures:
                pic(w,'diagnostic-original-switch')
                # Capture independently if the UI switch failed. This never marks switch as passed.
                subprocess.run(['taskkill','/IM',exe.name,'/F'],capture_output=True,check=False)
                selection.write_text('v2\n')
                proc=launch()
                w=window()
                pick(w,'Search or paste a link',('Button',),True,25)
            main_pid=w.element_info.process_id
            desk_w=win32api.GetSystemMetrics(0)
            desk_h=win32api.GetSystemMetrics(1)
            print(f'Desktop {desk_w}x{desk_h}',flush=True)
            resize(w,min(1440,desk_w-24),min(900,desk_h-36))
            all_page=lambda:action(w,'All downloads')
            def main_screen():
                all_page()
                pic(w,'01-downloads-classic')
            attempt('downloads',main_screen)
            attempt('completed-list',lambda:(action(w,'Completed'),pic(w,'01-completed-transfers'),all_page()))
            def active_compared():
                all_page()
                search=pick(w,'Search downloads',('Edit',),True,8)
                for name in ['Windows Workstation Recovery.iso','Studio Render Sources.rar']:
                    search.click_input();send_keys('^a')
                    clipboard(w,name);send_keys('^v')
                    click(w,'Resume '+name,('Button',),False,15)
                search.click_input();send_keys('^a{BACKSPACE}')
                wait(lambda:sum(any(n==f'/premium-live/{p}' and write for n,_,_,write in requests)
                    for p in ['workstation','render'])==2,'Both fixture transfers must hit the HTTP server',20)
                time.sleep(3)
                pic(w,'01-live-transfer')
                pick(w,'Select Studio Render Sources.rar',('DataItem',),True,8).click_input(coords=(110,30))
                pick(w,'Close details')
                action(w,ARCHIVE)
                pic(w,'02-live-transfer-and-details')
                for width,height in [(1344,800),(1200,750),(1100,690),(1024,690),(900,600),(800,560),(1024,690),(1440,900)]:
                    if width<=desk_w and height<=desk_h:
                        resize(w,width,height)
                        probe=sample_layout(w,f'active-resize-{width}')
                        assert abs(width-probe['viewport']['width'])<=3,(width,probe['viewport'])
                        pick(w,'Close details',('Button',),True,8)
                action(w,'Close details')
                action(w,ARCHIVE)
            attempt('active-fixture-and-resize',active_compared)
            def group():
                all_page();action(w,ARCHIVE)
                # The child name is part of an accessible row; avoid its checkbox.
                found=pick(w,'Select '+ARCHIVE+'.part01.rar',('DataItem',),True)
                found.click_input(coords=(110,max(4,found.rectangle().height()//2)))
                pick(w,'Close details')
                pic(w,'02-expanded-package-and-details')
                sample_layout(w,'expanded-package-and-details')
                for tab in ['Parts','Advanced','Details']:
                    click(w,tab,('Button',),False)
                    pic(w,'02-details-'+tab.lower())
                action(w,'Close details')
            attempt('expanded-archive',lambda:did_record(w,'motion-expand-and-details',group))
            def close_add():
                # Explicit dismiss prevents failed assertions from leaving the shell inert.
                click(w,'Close Add URLs',('Button',),True,5)
                pick(w,'All downloads',('Button',),True,8)
            def add():
                all_page();action(w,'Add URL')
                try:
                    pic(w,'03-add-url')
                    click(w,'Paste links',('Edit',),True,8)
                    clipboard(w,host+'/download-example.zip')
                    send_keys('^v')
                    wait(lambda:any('download-example.zip' in x.window_text() for x in w.descendants() if x.is_visible() and x.element_info.control_type in ('Text','ListItem','DataItem','CheckBox','Button')), 'pasted fixture did not appear in the link review', 10)
                    pic(w,'03-add-url-populated')
                finally:
                    close_add()
            attempt('add-url',lambda:did_record(w,'motion-add-url',add))
            def invalid_link():
                all_page();action(w,'Add URL')
                try:
                    click(w,'Paste links',('Edit',),True,8)
                    clipboard(w,'not a valid URL')
                    send_keys('^v')
                    pick(w,'No links found.',('Text',),True,10)
                    pic(w,'03-add-url-invalid')
                finally:
                    close_add()
            attempt('add-url-invalid',invalid_link)
            import_tree=[]
            def sample_import_tree(mode,stage):
                try:
                    import psutil
                except ImportError:
                    limitations['native-import-memory']='Process-tree sampler was unavailable in the visual job.'
                    return
                try:
                    parent=psutil.Process(w.element_info.process_id)
                    processes=[]
                    for child in [parent,*parent.children(recursive=True)]:
                        try:
                            info=child.memory_info()
                            processes.append(dict(pid=child.pid,executable=child.name(),resident_bytes=info.rss,
                                private_bytes=getattr(info,'private',None),main_app=child.pid==parent.pid))
                        except (psutil.NoSuchProcess,psutil.AccessDenied):pass
                    import_tree.append(dict(mode=mode,stage=stage,elapsed_ms=round((time.monotonic()-import_baseline)*1000),
                        tree_resident_bytes=sum(item['resident_bytes'] for item in processes),processes=processes))
                except (psutil.NoSuchProcess,psutil.AccessDenied) as err:
                    import_tree.append(dict(mode=mode,stage=stage,error=str(err)))
                (out/'native-import-process-tree.json').write_text(json.dumps(import_tree,indent=2))
            import_baseline=time.monotonic()
            def review(mode='unrelated'):
                sample_import_tree(mode,'before')
                inbox=config/'browser-inbox';inbox.mkdir(exist_ok=True)
                single=[host+'/sample.zip',host+'/logo.png',host+'/notes.pdf']
                archive=[host+'/course-assets.part%02d.rar'%i for i in range(1,14)]
                links={'unrelated':single,'multipart':archive,'mixed-partial':single+archive,
                       '1':[single[0]],'50':archive+[host+'/sample-%03d.zip'%i for i in range(1,38)],
                       'compact-dropdown':single+archive,
                       '180':archive+[host+'/sample-%03d.zip'%i for i in range(1,168)],
                       '200':archive+[host+'/sample-%03d.zip'%i for i in range(1,188)],
                       'duplicate':[host+'/switch-proof.bin']}[mode]
                payload=json.dumps({'links':links,'created':datetime.now(timezone.utc).isoformat()})
                scratch=inbox/'.write';scratch.write_text(payload,encoding='utf-8');scratch.replace(inbox/'review.json')
                r=window(title='You Want Download - Review browser downloads')
                try:
                    if mode=='compact-dropdown':
                        size=resize(r,580,450)
                        assert size[0]<=610 and size[1]<=480, f'Native companion could not enter compact layout: {size}'
                        click(r,'Filters',('Button',),False,15)
                        click(r,'Select all visible',('CheckBox',),True,15)
                        click(r,'Filters',('Button',),False,10)
                        pick(r,'Start selected now',('Button',),True,10)
                        pic(r,'04-native-browser-import-compact')
                        click(r,'Import settings',('Button',),False,15)
                        click(r,'Add to queue',('CheckBox',),True,10)
                        picker=pick(r,'Queue',('ComboBox',),True,10)
                        picker.click_input()
                        # The overnight Research library is intentionally not an import destination.
                        # Require a genuine non-default, unscheduled option while the picker is open.
                        try:
                            pick(r,'Shared downloads',('ListItem','Text','MenuItem','DataItem','TreeItem','Button'),True,10)
                        except AssertionError:
                            pic(r,'diagnostic-import-picker-unverified',hover=True)
                            raise
                        pic(r,'04-native-browser-import-compact-dropdown',hover=True)
                        send_keys('{ESC}')
                        pick(r,'Add to queue',('CheckBox',),True,10)
                        send_keys('{ESC}')
                        pick(r,'Import settings',('Button',),False,10)
                        pick(r,'Add selected to queue',('Button',),True,10)
                    elif mode in ('50','180','200'):
                        click(r,'Select all visible',('CheckBox',),True,20)
                        wait(lambda:any((mode+' selected') in x.window_text() for x in r.descendants(control_type='Text')),mode+' distinct links did not become selected',15)
                    elif mode=='mixed-partial':
                        member=pick(r,'course-assets.part01.rar',('CheckBox',),True,15)
                        member.click_input()
                        group=pick(r,'course-assets.rar',('CheckBox',),True,15)
                        assert group.get_toggle_state()==2,'multipart selection is not indeterminate'
                    elif mode=='duplicate':
                        click(r,'Start download',('Button',),True,15)
                        pick(r,'A selected link or filename already exists.',('Text',),True,15)
                    elif mode=='1':
                        pick(r,'sample.zip',('CheckBox','Text','DataItem'),True,15)
                        pick(r,'Start download',('Button',),True,10)
                    elif mode=='multipart':
                        pick(r,'course-assets.rar',('CheckBox','Text','DataItem'),True,15)
                    else:
                        pick(r,'sample.zip',('CheckBox','Text','DataItem'),True,15)
                    pic(r,'04-native-browser-import'+('' if mode=='unrelated' else '-'+mode))
                    sample_import_tree(mode,'open')
                finally:
                    r.close()
                wait(lambda:not any(x.is_visible() for x in desktop.windows(title='You Want Download - Review browser downloads')),'browser dialog did not close',10)
                time.sleep(.2)
                sample_import_tree(mode,'closed+200ms')
            attempt('browser-import-3',review)
            for mode in ['1','multipart','mixed-partial','50','180','200','duplicate','compact-dropdown']:
                attempt('browser-import-'+mode,lambda mode=mode:review(mode))
            def named_queue(name):
                if observer:
                    # Use exact queue destinations, not hidden duplicated cards.
                    def choose(ctx,page):
                        control=page.locator('.v2-saved-queue').filter(has_text=name).first
                        if control.count() and control.is_visible():
                            control.click(timeout=4500)
                        else:
                            switch=page.get_by_role('combobox',name='Select queue',exact=True)
                            if switch.count() and switch.is_visible():
                                switch.click(timeout=3500)
                                page.get_by_role('option',name=name,exact=True).click(timeout=4000)
                            else:
                                page.get_by_role('button',name=name,exact=True).first.click(timeout=4000)
                    observer.observe(choose)
                else:
                    try:
                        pick(w,'Select queue',('ComboBox','Button'),False,2).click_input()
                        click(w,name,('ListItem','Text'),False,8)
                    except AssertionError:click(w,name,('Button','TabItem'),True)
                pick(w,name,('Text','Header','Heading'),False,10)
            def queue_tab(label):
                # The split desktop already presents both sections, while
                # compact files-first queues require explicit Schedule.
                try:
                    select(w,label)
                except AssertionError:
                    if label=='Schedule' and not observer:raise
                    if label=='Schedule' and observer and not observer.observe(lambda ctx,page:page.locator('#queue-schedule-panel').is_visible()):raise
            def queues():
                action(w,'Queues');named_queue('Workstation setup');pic(w,'05-queues')
                for queue,state in [('Workstation setup','disabled'),('Training resources','once'),('Media production','weekly'),('Research library','overnight')]:
                    named_queue(queue)
                    if observer:
                        loc=observer.observe(lambda ctx,page:page.locator('#queue-tab-schedule').is_visible())
                        if loc:queue_tab('Schedule')
                    snapshot=sample_layout(w,'05-queue-'+state)
                    schedule=snapshot.get('queue',{})
                    assert schedule.get('name')==queue,('wrong selected queue',schedule)
                    expected={'disabled':(False,0),'once':(False,1),'weekly':(True,1),'overnight':(True,2)}[state]
                    assert (schedule.get('repeat'),schedule.get('segments'))==expected,(state,schedule)
                    pic(w,'05-queue-'+state)
                named_queue('Shared downloads')
                click(w,'Start queue',('Button',),True)
                wait(lambda:any(n.startswith('/resource-6-') and wr for n,st,en,wr in requests),'queue did not transfer from loopback',15)
                pic(w,'05-queue-active');sample_layout(w,'05-queue-active')
                click(w,'Stop queue',('Button',),True)
                def held():
                    entries=json.loads((config/'downloads.json').read_text(encoding='utf-8-sig'))['items']
                    active=[e for e in entries if e.get('queueId')=='shared']
                    return active and all(x['status'] in ['held','completed'] for x in active) and any(x['status']=='held' for x in active)
                wait(held,'stopping queue did not return unfinished files to hold',12)
                pic(w,'05-queue-stopped');sample_layout(w,'05-queue-stopped')
            attempt('queues',lambda:did_record(w,'motion-queue-schedules',queues) if clean else queues())
            for name in ['General','Appearance','Downloads','Files','Network']:
                def settings_page(name=name):
                    action(w,'Settings');select(w,name);shot='settings-'+name.lower();pic(w,shot);sample_layout(w,shot)
                attempt('settings-'+name.lower(),settings_page)
            attempt('updates',lambda:(action(w,'Updates'),pic(w,'06-updates'),sample_layout(w,'06-updates')))
            def updater_fixtures():
                for index,state in enumerate(['current','checking','available','downloading','verifying','ready','failure','unsupported'],1):
                    action(w,'Updates')
                    w.set_focus();send_keys('^%'+str(index))
                    pick(w,'QA fixture',('Text',),True,5)
                    check=pick(w,'Check for updates',('Button',),True,12)
                    wait(check.is_enabled,'previous update state still busy',12)
                    check.click_input()
                    if state in ['downloading','verifying','ready']:
                        action(w,'Download and install')
                        time.sleep({'downloading':.55,'verifying':1.1,'ready':1.2}[state])
                    elif state!='checking':
                        time.sleep(.45)
                    pic(w,'update-fixture-'+state);sample_layout(w,'update-fixture-'+state)
                    # Ready falls through to the existing close/install action.
                    # The review-only fixture suppresses that native close.
                    if state=='ready':
                        w.set_focus();send_keys('^%0')
                        pick(w,'Search or paste a link',('Button',),True,10)
                    else:
                        time.sleep(4.5 if state in ['checking','downloading','verifying'] else .1)
                w.set_focus();send_keys('^%0');pick(w,'Search or paste a link',('Button',),True,10)
            if not clean:
                attempt('controlled-updater-states',updater_fixtures)
            else:
                limitations['controlled-updater-states']='Not executed against the clean binary: existing instrumented regression tests these states separately.'
            for theme in ['Cinema','Light','Pink','Matrix','Pure Black','Classic']:
                def palette(theme=theme):
                    action(w,'Settings');select(w,'Appearance')
                    choice=pick(w,theme,('RadioButton',),True,10)
                    choice.click_input()
                    # Keep lives below the preview grid. A Settings scroller
                    # must be used instead of assuming Keep is above the fold.
                    rect=choice.rectangle()
                    mouse.scroll(coords=(max(rect.left+10,rect.right-12),rect.top+8),wheel_dist=-9)
                    try:
                        click(w,'Keep',('Button',),False,8)
                        def saved_theme():
                            snapshot=sample_layout(w,'theme-saved-'+theme.lower().replace(' ','-'))
                            state=snapshot['settingsResult']
                            return state if state and state.get('state')=='saved' and state['text'] in (
                                'Saved. Settings apply to new downloads.','Settings saved.') else None
                        wait(saved_theme,'Theme did not show successful persistence',10)
                    except Exception:
                        # Keep a failing theme check from invalidating the rest
                        # of the suite with an unrelated dirty-settings modal.
                        action(w,'All downloads')
                        click(w,'Leave without saving',('Button',),False,8)
                        raise
                    if theme=='Classic':pic(w,'settings-appearance-scrolled-to-theme-controls')
                    all_page()
                    name='theme-'+theme.lower().replace(' ','-')
                    pic(w,name);sample_layout(w,name)
                attempt('theme-'+theme.lower(),lambda palette=palette,theme=theme:
                    did_record(w,'motion-settings-theme',palette) if clean and theme=='Light' else palette())
            def failed_and_retry():
                action(w,'Failed')
                pick(w,'Select Missing report.pdf',('CheckBox','DataItem'),True,15)
                pic(w,'01-failed-transfer')
                retry_released.set()
                click(w,'Retry',('Button',),True,15)
                path=downloads/'Missing report.pdf'
                wait(lambda:path.exists() and path.stat().st_size==len(FIXTURE),'failed item did not complete after Retry',25)
                assert sha256(path.read_bytes()).digest()==sha256(FIXTURE).digest()
                all_page()
            attempt('failed-and-retry',failed_and_retry)
            def proxy_states():
                action(w,'Settings');select(w,'Network')
                def value():
                    return json.loads((config/'downloads.json').read_text(encoding='utf-8-sig'))['settings'].get('proxyUrl','')
                initial=value()
                assert not initial,'proxy fixture did not start in its unconfigured state'
                def set_proxy(text):
                    click(w,'Proxy URL',('Edit',),False,12)
                    send_keys('^a{BACKSPACE}')
                    if text:
                        clipboard(w,text);send_keys('^v')
                    click(w,'Apply')
                    wait(lambda:value()==text,'the real settings service did not persist the proxy',12)
                pic(w,'settings-network-unconfigured');sample_layout(w,'settings-network-unconfigured')
                address=host # never used for download; a local-only display fixture
                try:
                    set_proxy(address)
                    pick(w,'Proxy configured; connection not verified.',('Text',),True,8)
                    pic(w,'settings-network-configured');sample_layout(w,'settings-network-configured')
                finally:
                    if value()!=initial:set_proxy(initial)
            attempt('settings-network-proxy-states',proxy_states)
            for width,height in [(800,560),(1024,690),(1280,720),(1280,800),(1366,768),(1440,900),(1920,1080),(2560,1440)]:
                def responsive(width=width,height=height):
                    got=resize(w,width,height)
                    assert abs(got[0]-width)<=2 and abs(got[1]-height)<=2,got
                    all_page();pic(w,f'viewport-{width}x{height}')
                    sample_layout(w,f'viewport-{width}x{height}')
                if width>desk_w or height>desk_h:
                    limitations[f'viewport-{width}x{height}']=f'runner desktop {desk_w}x{desk_h} cannot contain requested frame'
                else:
                    attempt(f'viewport-{width}x{height}',responsive)
            def responsive_surfaces():
                for width,height in [(800,560),(1024,690),(1280,720),(1280,800),(1366,768),(1440,900),(1920,1080),(2560,1440)]:
                    if width>desk_w or height>desk_h:
                        limitations['responsive-surfaces-'+str(width)]='Hosted desktop too small'
                        continue
                    resize(w,width,height)
                    def check(key):
                        trace=sample_layout(w,f'responsive-{key}-{width}x{height}')
                        assert trace['records']['html']['scrollWidth']<=trace['viewport']['width']+2, (key,width,'viewport scrolls horizontally')
                        if observer:
                            client=wintypes.RECT()
                            if not ctypes.windll.user32.GetClientRect(ctypes.c_void_p(w.handle),ctypes.byref(client)):
                                raise ctypes.WinError()
                            viewport=trace['viewport']; dpr=viewport['dpr']
                            assert abs(viewport['width']*dpr-client.right)<=3 and abs(viewport['height']*dpr-client.bottom)<=3, (
                                key,'WebView CSS/client bounds mismatch',(client.right,client.bottom),viewport)
                        if (width,height) in ((800,560),(1024,690),(1280,720),(1440,900)):pic(w,f'responsive-{key}-{width}x{height}')
                        return trace
                    action(w,'Settings')
                    for section in ['General','Appearance','Downloads','Files','Network']:
                        select(w,section);check('settings-'+section.lower())
                    for key,label in [('queues','Queues'),('updates','Updates')]:
                        action(w,label);check(key)
                    all_page()
                    check('downloads')
                    action(w,'Add URL')
                    try:
                        trace=check('add')
                        rect=trace['records']['#add-dialog']['rect']
                        assert rect['right']<=trace['viewport']['width']+2 and rect['bottom']<=trace['viewport']['height']+2, ('Add URL exceeds viewport',width,rect)
                    finally:close_add()
            attempt('responsive-primary-surfaces',responsive_surfaces)
            def additional_real_menus():
                resize(w,800,560)
                action(w,'Failed')
                def visible_inside(page,selector):
                    overlay=page.locator(selector)
                    box=overlay.bounding_box()
                    assert box, f'No visible overlay: {selector}'
                    view=page.evaluate('() => ({w:innerWidth,h:innerHeight})')
                    assert box['x']>=-1 and box['y']>=-1 and box['x']+box['width']<=view['w']+1 and box['y']+box['height']<=view['h']+1, (selector,box,view)
                def open_right(ctx,page):
                    row=page.locator('[data-id="qa-long"]')
                    row.click(button='right',position={'x':row.bounding_box()['width']-12,'y':20},timeout=5500)
                    visible_inside(page,'#download-context')
                observer.observe(open_right)
                pic(w,'near-edge-file-context-menu',hover=True)
                def assign(ctx,page):
                    page.locator('#download-context').get_by_role('menuitem',name='Add to queue…').click(timeout=5000)
                    visible_inside(page,'.queue-context-assignment[open]')
                observer.observe(assign)
                pic(w,'queue-assignment-submenu',hover=True)
                click(w,'Close queue assignment',('Button',),False)
                observer.observe(open_right)
                def remove_confirmation(ctx,page):
                    page.locator('#download-context').get_by_role('menuitem',name='Remove…').click(timeout=5000)
                    visible_inside(page,'#remove-download-dialog')
                observer.observe(remove_confirmation)
                pic(w,'remove-confirmation',hover=True)
                click(w,'Cancel',('Button',),False)
                # Select all in the actual focused file list; do not activate any
                # destructive item. Preserve semantics of the multi-item menu.
                def multiselect(ctx,page):
                    row=page.locator('[data-id="qa-long"]')
                    row.click(position={'x':70,'y':20},timeout=5000)
                    page.keyboard.press('Control+a')
                    row.click(button='right',position={'x':70,'y':20},timeout=5000)
                    assert page.locator('#download-context').get_by_role('menuitem',name='Remove selected…').is_visible(), 'No multiple selected downloads'
                    visible_inside(page,'#download-context')
                observer.observe(multiselect)
                pic(w,'context-menu-multiple-selection',hover=True)
                send_keys('{ESC}')
                if 'responsive-primary-surfaces' not in failures:
                    action(w,'Queues');named_queue('Media production')
                    def selected_queue_menu(ctx,page):
                        page.locator('#v2-selected-queue-menu summary').click(timeout=5000)
                        visible_inside(page,'#v2-selected-queue-menu .v2-queue-overflow-pop')
                    observer.observe(selected_queue_menu)
                    pic(w,'selected-queue-context-menu',hover=True)
                    send_keys('{ESC}')
                all_page()
            if observer:
                def menus_with_cleanup():
                    try:
                        did_record(w,'motion-windows-context-controls',additional_real_menus)
                    finally:
                        w.set_focus();send_keys('{ESC}{ESC}')
                        all_page()
                attempt('native-near-edge-and-destructive-confirmation',menus_with_cleanup)
            def prepare_long():
                action(w,'Failed')
                pick(w,'Select '+long_name,('DataItem',),True,10)
            def file_point(records):
                target=records['records']['[data-id="qa-long"] .file-text strong']['rect']
                # CSS coordinates are relative to the actual WebView client area,
                # not the outer window frame or its invisible Win32 borders.
                origin=wintypes.POINT(0,0)
                if not ctypes.windll.user32.ClientToScreen(ctypes.c_void_p(w.handle),ctypes.byref(origin)):
                    raise ctypes.WinError()
                dpr=records['viewport']['dpr']
                return (origin.x+round(dpr*(target['x']+min(35,target['width']/2))),
                        origin.y+round(dpr*(target['y']+target['height']/2)))
            def scene_hover(label):
                prepare_long()
                trace=sample_layout(w,'premium-long-filename-'+label)
                part=trace['records']['[data-id="qa-long"] .multipart-suffix']
                assert part and part['displayed'] and not part['clipped'], ('Suffix disappeared or clipped',label,part)
                assert trace['longFile']['shownSuffix'].endswith('.gz'), trace['longFile']
                point=file_point(trace)
                mouse.move(coords=(max(0,point[0]-75),max(0,point[1]-45)))
                mouse.move(coords=point)
                time.sleep(.35)
                hover=sample_layout(w,'premium-long-filename-tooltip-'+label)['longFile']
                assert hover.get('tooltip')==long_name and hover['isHovered'], ('Native full-name tooltip did not appear',label,hover)
                assert hover['tooltipInViewport'],('Tooltip exceeded WebView client bounds',label,hover)
                # The standard pic() parks the pointer, hiding the tooltip.
                pic(w,f'premium-hover-long-name-{label}',hover=True)
            def scene_menu(label):
                prepare_long()
                point=file_point(sample_layout(w,'premium-context-menu-anchor-'+label))
                mouse.click(button='right',coords=point)
                try:
                    pick(w,'Download properties…',('MenuItem','Button'),False,8)
                    menu=sample_layout(w,'premium-context-menu-'+label)['longFile']
                    assert menu['menuInViewport'] and 'Download properties…' in menu['menuItems'], menu
                    pic(w,f'premium-context-menu-{label}',hover=True)
                finally:
                    send_keys('{ESC}')
            def scene_details(label):
                prepare_long()
                anchor=sample_layout(w,'premium-long-error-anchor-'+label)
                point=file_point(anchor)
                mouse.click(coords=point)
                try:
                    pick(w,'Close details',('Button',),True,8)
                    # Verify the full diagnostic before scrolling. The old
                    # native locator incorrectly assumed its action was above
                    # the fold in the overlay. Use an actual pointer wheel.
                    current=sample_layout(w,'premium-long-error-before-scroll-'+label)
                    details=current['longFile']
                    assert details['detailName']==long_name and details['technicalError'].endswith(long_url), details
                    origin=wintypes.POINT(0,0)
                    if not ctypes.windll.user32.ClientToScreen(ctypes.c_void_p(w.handle),ctypes.byref(origin)):
                        raise ctypes.WinError()
                    def screen_point(rect):
                        dpr=current['viewport']['dpr']
                        return (origin.x+round(dpr*(rect['x']+rect['width']/2)),
                                origin.y+round(dpr*(rect['y']+rect['height']/2)))
                    if not details['errorCopyReachable']:
                        target=screen_point(details['detailsRect'])
                        for _ in range(8):
                            box=details.get('errorCopyRect');panel=details['detailsRect']
                            # If a large wheel step took the action under the
                            # sticky identity, scroll back a little instead of
                            # clicking whichever element visually covers it.
                            if box and box['top']<panel['y']+95:
                                amount=1
                            else:
                                amount=-3
                            mouse.scroll(coords=target,wheel_dist=amount)
                            time.sleep(.22)
                            details=sample_layout(w,'premium-long-error-scroll-'+label)['longFile']
                            if details['errorCopyReachable']:break
                    assert details['errorCopyReachable'], ('Copy action not reachable after scrolling Details',label,details)
                    pic(w,f'premium-long-error-details-{label}')
                    clipboard(w,'YWD-QA-COPY-PENDING')
                    mouse.click(coords=screen_point(details['errorCopyRect']))
                    def copied_error():
                        win32clipboard.OpenClipboard(w.handle)
                        try:return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)==details['technicalError']
                        finally:win32clipboard.CloseClipboard()
                    wait(copied_error,'Native clipboard did not receive the full technical error',8)
                finally:
                    send_keys('{ESC}')
                    try:click(w,'Close details',timeout=2)
                    except AssertionError:pass
            def scene_no_results(label):
                prepare_long()
                search=pick(w,'Search downloads',('Edit',),True,8)
                search.click_input();send_keys('^a')
                clipboard(w,'qa no result unique 4729');send_keys('^v')
                try:
                    pick(w,'No matching downloads',('Text','DataItem'),True,8)
                    empty=sample_layout(w,'premium-no-results-'+label)['longFile']
                    assert empty['emptyText']=='No matching downloads' and not empty['mountedLongRow'], empty
                    pic(w,f'premium-no-results-{label}')
                finally:
                    search.click_input();send_keys('^a{BACKSPACE}')
            def scene_dropdown(label):
                prepare_long()
                click(w,'Filter and sort')
                try:
                    pick(w,'All types',('Button',),True,7)
                    panel=sample_layout(w,'premium-file-type-dropdown-'+label)['filterPanel']
                    assert panel and panel['inViewport'] and not panel['nestedListbox'], panel
                    assert panel['height']<=218, panel
                    groups={group['key']:group['options'] for group in panel['groups']}
                    assert set(groups)=={'status','type','sort'}, panel
                    assert all(option['inViewport'] for options in groups.values() for option in options), panel
                    assert any(x['selected'] and x['text']=='All types' for x in groups['type']), panel
                    pic(w,f'premium-file-type-dropdown-{label}')
                    click(w,'Documents',('Button',),True)
                    panel=sample_layout(w,'premium-type-choice-active-'+label)['filterPanel']
                    active=next(group for group in panel['groups'] if group['key']=='type')
                    assert any(x['selected'] and x['text']=='Documents' for x in active['options']), panel
                    click(w,'All types',('Button',),True)
                finally:
                    send_keys('{ESC}')
            for width,height in [(800,560),(1024,690),(1280,720),(1440,900)]:
                label=f'{width}x{height}'
                if width>desk_w or height>desk_h:
                    limitations['long-filename-scenes-'+label]='Hosted desktop too small'
                    continue
                resize(w,width,height)
                for scene,run in [('tooltip',scene_hover),('context-menu',scene_menu),('error-details',scene_details),
                                  ('no-results',scene_no_results),('file-type-dropdown',scene_dropdown)]:
                    attempt(f'long-filename-{scene}-{label}',lambda run=run,scene=scene:
                        did_record(w,'motion-open-dropdown',lambda:run(label))
                        if clean and label=='800x560' and scene=='file-type-dropdown' else run(label))
            def compact_settings_end(section):
                resize(w,800,560)
                action(w,'Settings');select(w,section)
                key=section.lower()
                initial=sample_layout(w,'premium-settings-'+key+'-before-scroll-800x560')
                scroller=initial['settingsScroll']
                assert scroller and scroller['viewportHeight']>0, scroller
                origin=wintypes.POINT(0,0)
                if not ctypes.windll.user32.ClientToScreen(ctypes.c_void_p(w.handle),ctypes.byref(origin)):
                    raise ctypes.WinError()
                r=scroller['rect'];dpr=initial['viewport']['dpr']
                anchor=(origin.x+round(dpr*(r['x']+r['width']/2)),
                        origin.y+round(dpr*(r['y']+r['height']/2)))
                def scroll_end():
                    for _ in range(3):
                        mouse.scroll(coords=anchor,wheel_dist=-12)
                        time.sleep(.28)
                if scroller['fullHeight']>scroller['viewportHeight']+2:scroll_end()
                end=sample_layout(w,'premium-settings-'+key+'-at-end-800x560')['settingsScroll']
                if section=='Downloads' and not end.get('advancedOpen'):
                    # HTML details can report client rects for collapsed
                    # children but they are not user-reachable until opened.
                    summary=end.get('advancedSummary')
                    assert summary and summary['height']>0, end
                    mouse.click(coords=(origin.x+round(dpr*(summary['x']+summary['width']/2)),
                                        origin.y+round(dpr*(summary['y']+summary['height']/2))))
                    scroll_end()
                    end=sample_layout(w,'premium-settings-'+key+'-advanced-at-end-800x560')['settingsScroll']
                    assert end['advancedOpen'],end
                assert abs(max(0,end['fullHeight']-end['viewportHeight'])-end['top'])<=2, end
                assert end['lastControlAtEnd'], (section,end)
                if section=='Appearance':
                    assert end['keepInViewport'], end
                    for name in ['Revert','Keep']:pick(w,name,('Button',),False,6)
                pic(w,'premium-settings-'+key+'-at-end-800x560')
                if observer and key=='appearance' and end['fullHeight']>end['viewportHeight']+2:
                    def scrollbar_interaction():
                        mouse.scroll(coords=anchor,wheel_dist=12)
                        time.sleep(.25)
                        scroll_end()
                        trace=sample_layout(w,'native-scrollbar-at-end')['settingsScroll']
                        assert trace['fullHeight']>trace['viewportHeight'] and trace['top']>0, trace
                        rect=trace['rect']
                        mouse.move(coords=(origin.x+round(dpr*(rect['x']+rect['width']-4)),
                                           origin.y+round(dpr*(rect['y']+rect['height']*.75))))
                        pic(w,'long-content-scrollbar',hover=True)
                    did_record(w,'motion-settings-scrollbar',scrollbar_interaction)
            if desk_w>=800 and desk_h>=560:
                for section in ['General','Appearance','Downloads','Files','Network']:
                    attempt('compact-settings-bottom-'+section.lower(),lambda section=section:compact_settings_end(section))
                all_page()
            def disabled_add():
                all_page();action(w,'Add URL')
                try:
                    trace=sample_layout(w,'premium-disabled-add')
                    controls=trace['records']['#add-dialog button:disabled']
                    assert controls and controls['displayed'], 'No visible disabled control in blank Add URL'
                    pic(w,'premium-disabled-add')
                finally:close_add()
            attempt('premium-disabled-add',disabled_add)
            def reduced_motion():
                user32=ctypes.windll.user32;previous=ctypes.c_int()
                if not user32.SystemParametersInfoW(0x1042,0,ctypes.byref(previous),0):
                    limitations['reduced-motion']='Host did not expose Windows client-area animation state.'
                    return
                def set_motion(enabled):
                    return user32.SystemParametersInfoW(0x1043,0,ctypes.c_void_p(int(bool(enabled))),0x02)
                if not set_motion(False):
                    limitations['reduced-motion']='Hosted account could not change Windows animation preference.'
                    return
                try:
                    time.sleep(.6)
                    sample=sample_layout(w,'reduced-motion-windows-setting')
                    if not sample['reducedMotion']:
                        limitations['reduced-motion']='WebView did not report the live Windows animation setting; no native reduced-motion animation claim.'
                    else:
                        did_record(w,'motion-reduced-add',lambda:(all_page(),action(w,'Add URL'),time.sleep(.4),close_add()))
                finally:
                    if not set_motion(previous.value):
                        limitations['reduced-motion-restoration']='Host rejected resetting its previous animation preference.'
            attempt('native-reduced-motion-measurement',reduced_motion)
            def rtl():
                resize(w,min(1440,desk_w),min(900,desk_h))
                action(w,'Settings');select(w,'General')
                combo=pick(w,'App language',('ComboBox',),True);combo.click_input()
                click(w,'العربية',('ListItem','Text'),True)
                click(w,'كل التنزيلات',('Button',),True,15)
                pic(w,'rtl-arabic')
                if observer:
                    # The app's public language renderer is only called from
                    # the isolated harness after observing actual Arabic UI.
                    observer.observe(lambda ctx,page:page.evaluate("() => window.ywdSetLanguage('fa')"))
                else:w.set_focus();send_keys('^%{F2}')
                click(w,'همهٔ دانلودها',('Button',),True,15)
                pic(w,'rtl-persian')
                if observer:
                    observer.observe(lambda ctx,page:page.evaluate("() => window.ywdSetLanguage('en')"))
                else:w.set_focus();send_keys('^%{F1}')
            w=window()
            attempt('rtl',rtl)
            captured_dpi=ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(w.handle))
            def failed_v2_falls_back():
                w.set_focus();send_keys('^%9')
                pick(w,'QA fallback armed',('Text',),True,5)
                time.sleep(.65)
                subprocess.run(['taskkill','/IM',exe.name,'/F'],capture_output=True,check=True)
                bad=launch()
                wait(lambda:selection.read_text().strip()=='original','native fallback did not restore Original preference',32)
                original=window(old_pid=bad.pid)
                assert original.element_info.process_id!=bad.pid
                print('PASS: failed V2 confirmation restored and relaunched Original.',flush=True)
            if not clean:
                attempt('native-interface-fallback',failed_v2_falls_back)
            else:
                limitations['native-interface-fallback']='Instrumented fallback arming is not used for clean-binary evidence.'
            def empty_profile():
                subprocess.run(['taskkill','/IM',exe.name,'/F'],capture_output=True,check=False)
                empty=profile/'empty-profile'; empty.mkdir()
                empty_appdata=empty/'AppData';cfg=empty_appdata/'YouWantDownload';cfg.mkdir(parents=True)
                (empty/'Downloads').mkdir()
                (cfg/'interface-design').write_text('v2\n')
                (cfg/'startup-choice-v1').write_text('dismissed\n')
                launch(dict(env,APPDATA=str(empty_appdata),USERPROFILE=str(empty)))
                clean=window()
                pick(clean,'No downloads yet',('Text','DataItem'),True,20)
                resize(clean,min(1024,desk_w),min(690,desk_h))
                pic(clean,'premium-empty-library')
                click(clean,'Queues',('Button',),False)
                pick(clean,'No queues yet',('Text','DataItem','Heading'),True,8)
                pic(clean,'premium-empty-queue')
            attempt('premium-empty-library',empty_profile)
            def staged_startup():
                nonlocal w
                subprocess.run(['taskkill','/IM',exe.name,'/F'],capture_output=True,check=False)
                stage=profile/'staged-history-profile';stage.mkdir()
                stage_appdata=stage/'AppData';cfg=stage_appdata/'YouWantDownload';cfg.mkdir(parents=True)
                stage_downloads=stage/'Downloads';stage_downloads.mkdir()
                (cfg/'interface-design').write_text('v2\n')
                (cfg/'startup-choice-v1').write_text('dismissed\n')
                local_rows=[dict(id=f'staged-{i}',url=f'{host}/startup-item-{i}.zip',fileName=f'Startup item {i}.zip',
                      directory=str(stage_downloads),target=str(stage_downloads/f'Startup item {i}.zip'),
                      status='paused',total=1024,downloaded=0,createdAt='2026-12-01T10:00:00Z') for i in range(50)]
                (cfg/'downloads.json').write_text(json.dumps({'items':local_rows,'settings':dict(settings,downloadDirectory=str(stage_downloads))}),encoding='utf-8')
                probe=stage/'qa-probe';probe.mkdir()
                width,height=min(1440,desk_w),min(900,desk_h)
                ffmpeg=shutil.which('ffmpeg')
                movie=None
                recording=out/'instant-native-startup-navigation.mp4'
                if not ffmpeg: print('FFmpeg not on PATH; native startup will use timestamped GIF fallback',flush=True)
                if ffmpeg:
                    # Same rectangle resize() places the native window in.
                    # Begin on the disposable desktop, before launching the process.
                    left=0 if desk_w-width<24 else 12
                    top=0 if desk_h-height<34 else 16
                    movie=subprocess.Popen([ffmpeg,'-y','-loglevel','error','-f','gdigrab','-framerate','30',
                       '-draw_mouse','1','-offset_x',str(left),'-offset_y',str(top),'-video_size',
                       f'{width}x{height}','-i','desktop','-vf','scale=trunc(iw/2)*2:trunc(ih/2)*2',
                       '-c:v','libx264','-preset','ultrafast','-crf','25','-pix_fmt','yuv420p',str(recording)],
                       stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=(out/'ffmpeg-native-startup.log').open('wb'))
                begin=time.monotonic()
                try:
                    launch(dict(env,APPDATA=str(stage_appdata),USERPROFILE=str(stage),YWD_QA_SCENARIO='slow-history',YWD_QA_RESULT_DIR=str(probe)))
                    w=window()
                    resize(w,width,height)
                except Exception:
                    if movie and movie.poll() is None:movie.kill();movie.wait(3)
                    raise
                r=w.rectangle()
                frames=[];stop=Event()
                def fallback_frames():
                    # Do not double-capture while FFmpeg is active.
                    if movie and not stop.wait(.8) and movie.poll() is None:return
                    box=(r.left,r.top,r.right,r.bottom)
                    while not stop.is_set() and len(frames)<320:
                        try:
                            image=ImageGrab.grab(bbox=box).convert('RGB');image.thumbnail((820,550))
                            frames.append((time.monotonic(),image))
                        except OSError:return
                        stop.wait(.1)
                fallback=Thread(target=fallback_frames,daemon=True);fallback.start()
                marks=[]
                def observe(label,**expected):
                    last=None
                    def read_matching():
                        nonlocal last
                        last=json.loads((probe/'review.json').read_text(encoding='utf-8'))
                        return last if all(last.get(key)==value for key,value in expected.items()) else None
                    try:state=wait(read_matching,label,7)
                    except AssertionError:
                        diagnostic=dict(action=label,expected=expected,observed=last,
                            elapsed_ms=round((time.monotonic()-begin)*1000))
                        path=out/'instant-native-startup-diagnostics.json'
                        history=json.loads(path.read_text()) if path.exists() else []
                        path.write_text(json.dumps([*history,diagnostic],indent=2))
                        print('STARTUP STAGE DIAGNOSTIC '+json.dumps(diagnostic),flush=True)
                        raise
                    marks.append(dict(action=label,elapsed_ms=round((time.monotonic()-begin)*1000),state=state))
                    (out/'instant-native-startup-navigation.json').write_text(json.dumps(marks,indent=2))
                    return state
                def command(name):
                    temp=probe/'command.next';temp.write_text(name);temp.replace(probe/'command')
                def click_until(target,**expected):
                    is_tab=target=='Downloads' and expected.get('screen')=='settings'
                    btn=pick(w,target,('TabItem','Button') if is_tab else ('Button',),not is_tab,4)
                    try: btn.invoke()
                    except Exception:btn.click_input()
                    try:return observe(target,**expected)
                    except AssertionError:
                        btn.click_input()
                        return observe(target,**expected)
                try:
                    observe('Shell and pending history',phase='seed-held',history='waiting',screen='downloads')
                    fingerprints=[pic(w,'instant-01-shell-skeleton-qa-fixture')]
                    click_until('Settings',screen='settings',history='waiting')
                    fingerprints.append(pic(w,'instant-02-settings-during-load-qa-fixture'))
                    click_until('Downloads',section='downloads',screen='settings',history='waiting')
                    fingerprints.append(pic(w,'instant-03-settings-downloads-during-load-qa-fixture'))
                    click_until('All downloads',screen='downloads',history='waiting')
                    command('seed')
                    observe('First rows visible while tail is held',phase='tail-held',history='paging',screen='downloads')
                    click(w,'Search downloads',('Edit',),True,5)
                    send_keys('Startup item 0',with_spaces=True)
                    observe('Filtered the available rows',query='Startup item 0',history='paging',rows=['staged-0'])
                    fingerprints.append(pic(w,'instant-04-history-first-page-filtered-qa-fixture'))
                    click(w,'Search downloads',('Edit',),True,5);send_keys('^a{BACKSPACE}')
                    observe('Cleared the filter',query='',history='paging')
                    action(w,'Add URL');click(w,'Paste links',('Edit',),True,5)
                    clipboard(w,host+'/new-visual-proof.zip');send_keys('^v')
                    button=pick(w,'Start selected now',('Button',),True,5)
                    wait(button.is_enabled,'Add request not enabled',5);button.click_input()
                    observe('Request pending while the tail is held',phase='add-pending',history='paging',pending=True)
                    fingerprints.append(pic(w,'instant-05-add-awaiting-confirmation-qa-fixture'))
                    confirmed=observe('Native Add returned actual transfer IDs before hydration',
                                      phase='add-native-confirmed',history='paging',pending=False)
                    assert confirmed['result'] and all(confirmed['result']),'Native Add returned no transfer ID'
                    fingerprints.append(pic(w,'instant-06-add-native-confirmed-qa-fixture'))
                    command('tail')
                    observe('Remaining history hydrated',history='ready',archiveReleased=True)
                    pick(w,'Select new-visual-proof.zip',('DataItem','CheckBox'),True,7)
                    fingerprints.append(pic(w,'instant-07-history-complete-qa-fixture'))
                    assert len(set(fingerprints))==len(fingerprints),'Native stages yielded duplicate screenshots'
                    target=stage_downloads/'new-visual-proof.zip'
                    wait(lambda:target.exists() and target.stat().st_size==len(FIXTURE),
                         'real staged transfer did not complete',25)
                    assert sha256(target.read_bytes()).digest()==sha256(FIXTURE).digest(),'staged transfer content differs'
                    saved=json.loads((cfg/'downloads.json').read_text(encoding='utf-8-sig'))['items']
                    assert sum(row.get('id') in confirmed['result'] for row in saved)==1,'native transfer identity was lost or duplicated'
                finally:
                    stop.set();fallback.join(2)
                    if movie and movie.poll() is None:
                        try:movie.communicate(input=b'q\n',timeout=6)
                        except subprocess.TimeoutExpired:movie.kill();movie.wait(3)
                    if (movie and movie.returncode!=0) or not recording.exists() or recording.stat().st_size<20000:
                        recording.unlink(missing_ok=True)
                        if len(frames)>4:
                            durations=[round(1000*(b[0]-a[0])) for a,b in zip(frames,frames[1:])]+[100]
                            frames[0][1].save(out/'instant-native-startup-navigation.gif',save_all=True,
                                append_images=[im for _,im in frames[1:]],duration=durations,loop=0,disposal=2)
                            limitations['startup-motion']='FFmpeg capture was unavailable; retained timestamped desktop fallback.'
                    else:
                        limitations['startup-motion']='Native desktop capture requested at 30 fps; capture rate is not app frame pacing.'
            if not clean:
                attempt('native-staged-history-and-add',staged_startup)
            else:
                limitations['native-staged-history-and-add']='No staged bridge delay in the clean portable; startup coverage uses natural hydration only.'
                def natural_startup():
                    subprocess.run(['taskkill','/IM',exe.name,'/F'],capture_output=True,check=False)
                    stage=profile/'natural-history'; stage.mkdir()
                    stage_appdata=stage/'AppData';cfg=stage_appdata/'YouWantDownload';cfg.mkdir(parents=True)
                    target=stage/'Downloads';target.mkdir()
                    (cfg/'interface-design').write_text('v2\n')
                    (cfg/'startup-choice-v1').write_text('dismissed\n')
                    local_rows=[dict(id=f'natural-{i}',url=f'{host}/startup-item-{i}.zip',
                      fileName=f'Startup item {i}.zip',directory=str(target),
                      target=str(target/f'Startup item {i}.zip'),status='paused',total=1024,downloaded=0,
                      createdAt='2026-12-01T10:00:00Z') for i in range(10_000)]
                    (cfg/'downloads.json').write_text(json.dumps({'items':local_rows,
                        'settings':dict(settings,downloadDirectory=str(target))}),encoding='utf-8')
                    native_start=time.monotonic()
                    proc=launch(dict(env,APPDATA=str(stage_appdata),USERPROFILE=str(stage),
                                     WEBVIEW2_USER_DATA_FOLDER=str(stage/'WebView2')))
                    # Loop faster than the regular UIA search without changing
                    # the app's built-in timing; only observe the clean startup.
                    while time.monotonic()-native_start<30:
                        hwnd=ctypes.windll.user32.FindWindowW(None,'You Want Download')
                        if hwnd and ctypes.windll.user32.IsWindowVisible(hwnd):break
                        time.sleep(.025)
                    else:raise AssertionError('Fresh profile native window not visible')
                    view=desktop.window(handle=hwnd).wrapper_object()
                    r=view.rectangle()
                    result={'records':len(local_rows),'nativeWindowVisibleAtMs':round((time.monotonic()-native_start)*1000),
                            'method':'Natural uninstrumented V2 process launch. No staged response or delay.'}
                    started=out/'motion-native-startup.mp4'
                    with record_region(started,(r.left,r.top,r.width(),r.height()),minimum_seconds=1.5):
                        def present():
                            return observer.observe(lambda ctx,page:page.evaluate(
                                '''() => ({state:document.documentElement.dataset.historyState || null,
                                   skeleton:!!document.querySelector('.v2-history-skeleton-row')?.getClientRects().length,
                                   rows:document.querySelectorAll('#download-list .download-row[data-id]').length})'''))
                        first=wait(present,'No app WebView target during natural startup',18)
                        result['firstObservedAtMs']=round((time.monotonic()-native_start)*1000)
                        result['firstObserved']=first
                        if first['skeleton']:
                            pic(view,'native-startup-skeleton',hover=True)
                            if not present()['skeleton']:
                                # Never label a raced frame showing actual data
                                # as a skeleton or keep a dangling manifest entry.
                                path=out/'native-startup-skeleton.png';path.unlink(missing_ok=True)
                                manifest.entries.pop(path.name,None);manifest.flush()
                                limitations['natural-skeleton']='Observed but gone before a verified still could be taken.'
                        else:limitations['natural-skeleton']='Not seen before CDP attached; no staged or substitute image.'
                        wait(lambda:present()['rows']>0,'No visible rows after real history hydration',30)
                        result['visibleRowsByMs']=round((time.monotonic()-native_start)*1000)
                        pic(view,'native-startup-loaded')
                    result['recording']=started.name if started.is_file() else None
                    (out/'native-startup.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
                    # The installed browser fixture below uses the empty
                    # profile. Relaunch the exactly same binary in that profile.
                    subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
                    empty=profile/'empty-profile'
                    launch(dict(env,APPDATA=str(empty/'AppData'),USERPROFILE=str(empty)))
                    window()
                attempt('native-natural-history-startup',natural_startup)
            def installed_browser_handoff():
                import winreg
                from playwright.sync_api import sync_playwright
                helper=Path(helper_path).resolve(strict=True) if helper_path else exe.with_name('ywd-browser-host.exe')
                assert helper.is_file(),'Disposable native messaging helper missing'
                assert not any(x.is_visible() for x in desktop.windows(title='You Want Download - Review browser downloads'))
                manifest=profile/'qa-native-host-manifest.json'
                subprocess.run([str(helper),'--manifest',str(manifest)],check=True,env=env)
                assert manifest.is_file()
                # Chromium builds differ in registry branding. Restore all
                # previous entries and values; the enclosing script is CI-only.
                paths=[fr'Software\{family}\NativeMessagingHosts\com.you_want_download.browser'
                       for family in ('Chromium',r'Google\Chrome')]
                old=[]
                profiles=profile/'installed-browser-handoff';profiles.mkdir()
                stage=profile/('empty-profile' if clean else 'staged-history-profile')
                browser_env=dict(env,APPDATA=str(stage/'AppData'),USERPROFILE=str(stage))
                recorder=None
                recording=out/'installed-extension-to-native-import.mp4'
                try:
                    for key in paths:
                        exists=True;value=None
                        try:
                            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as state:
                                try:value=winreg.QueryValueEx(state,'')
                                except FileNotFoundError:pass
                        except FileNotFoundError:exists=False
                        old.append((key,exists,value))
                        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,key) as state:
                            winreg.SetValueEx(state,'',0,winreg.REG_SZ,str(manifest))
                    extension=(Path(__file__).resolve().parents[1]/'browser-extension').resolve()
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch_persistent_context(str(profiles),headless=False,no_viewport=True,env=browser_env,
                            args=['--start-maximized','--no-default-browser-check','--no-first-run',
                                f'--load-extension={extension}',f'--disable-extensions-except={extension}'])
                        try:
                            page=browser.pages[0];page.goto(host+'/installed-toolbar-fixture')
                            page.bring_to_front()
                            marker='[data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm="selection"]'
                            page.locator('[data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm-controller="on"]').wait_for(state='attached',timeout=8000)
                            if ffmpeg:=shutil.which('ffmpeg'):
                                recorder=subprocess.Popen([ffmpeg,'-y','-loglevel','error','-f','gdigrab','-framerate','30',
                                    '-draw_mouse','1','-i','desktop','-vf','scale=trunc(iw/2)*2:trunc(ih/2)*2',
                                    '-c:v','libx264','-preset','ultrafast','-crf','25','-pix_fmt','yuv420p',str(recording)],
                                    stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=(out/'ffmpeg-browser-handoff.log').open('wb'))
                            page.keyboard.press('Control+a')
                            bar=page.locator(marker)
                            bar.wait_for(state='visible',timeout=8000)
                            browser_pic(page,'installed-windows-chromium-toolbar')
                            bounds=bar.bounding_box()
                            assert bounds and bounds['width']>80,'Native handoff toolbar not placed'
                            selection_before=page.evaluate('getSelection().toString()')
                            view=page.evaluate('({width:innerWidth,height:innerHeight})')
                            gx,gy=bounds['x']+bounds['width']-18,bounds['y']+20
                            dx=105 if gx<view['width']/2 else -105
                            dy=52 if gy<view['height']/2 else -52
                            page.mouse.move(gx,gy);page.mouse.down()
                            page.mouse.move(gx+dx,gy+dy,steps=9);page.mouse.up()
                            moved=bar.bounding_box()
                            assert moved and abs(moved['x']-bounds['x'])>35,'Trusted grip drag did not move toolbar'
                            assert page.evaluate('getSelection().toString()')==selection_before,'Drag lost the selected links'
                            assert not any(x.is_visible() for x in desktop.windows(title='You Want Download - Review browser downloads')),'Drag triggered import'
                            browser_pic(page,'installed-windows-chromium-dragged')
                            page.mouse.click(moved['x']+16,moved['y']+20)
                            imported=window(title='You Want Download - Review browser downloads')
                            try:
                                pick(imported,'final-proof.rar',('CheckBox','Text','DataItem'),True,15)
                                pick(imported,'final-proof.part01.rar',('CheckBox','Text','DataItem'),True,15)
                                for label in ('Hide HTML and web pages','Hide folder and navigation links'):
                                    filter_control=pick(imported,label,('CheckBox',),True,5)
                                    if filter_control.get_toggle_state()==1:filter_control.click_input()
                                pick(imported,'13 links visible',('Text','DataItem'),True,8)
                                assert len(browser.pages)==1,'Intermediate browser page unexpectedly opened'
                                pic(imported,'installed-windows-native-import')
                            finally:imported.close()
                            page.bring_to_front();page.goto(host+'/installed-toolbar-fixture-dark')
                            page.locator('[data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm-controller="on"]').wait_for(state='attached',timeout=8000)
                            page.keyboard.press('Control+a');bar.wait_for(state='visible',timeout=8000)
                            assert page.locator('html').get_attribute('dir')=='rtl','RTL fixture did not load'
                            browser_pic(page,'installed-windows-chromium-dark-rtl-toolbar')
                        finally:browser.close()
                finally:
                    if recorder and recorder.poll() is None:
                        try:recorder.communicate(input=b'q\n',timeout=6)
                        except subprocess.TimeoutExpired:recorder.kill();recorder.wait(3)
                    if recording.exists() and (recording.stat().st_size<20000 or recorder and recorder.returncode!=0):
                        recording.unlink()
                    for key,exists,value in reversed(old):
                        if not exists:
                            try:winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key)
                            except FileNotFoundError:pass
                        else:
                            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key,0,winreg.KEY_SET_VALUE) as state:
                                if value is not None:winreg.SetValueEx(state,'',0,value[1],value[0])
                                else:
                                    try:winreg.DeleteValue(state,'')
                                    except FileNotFoundError:pass
            if os.environ.get('YWD_QA_NATIVE_BROWSER')=='1':
                attempt('installed-chromium-native-handoff',installed_browser_handoff)
            else:
                limitations['installed-native-browser']='Opt-in Chromium/native-host job not requested.'
            limitations.update({
                'startup-fixture':'The marked history and add captures use intentional bridge delay during QA-only startup in an isolated profile. Real process startup is studied by the separate Windows benchmark, which does not include that delay.',
                'native-import-memory-observation':'Process tree samples surround five actual companion windows and include the short-lived child when discoverable. Release latency and RSS are descriptive only; this is not a long-run memory-leak or system-wide pressure test.',
                'native-footage':'Short regression GIFs sample the Windows window at ~7 fps. When available, end-to-end video uses 30 fps-requested desktop capture. Neither measures application frame pacing.',
                'native-scaling':'Only the hosted DPI measured below was exercised; not 125/150/200% Windows scaling.',
                'native-multi-monitor':'No multi-monitor movement, restore geometry across monitors, or Snap Layout flyout verification.',
                'accessibility':'UI Automation samples and computed contrast only; not a full screen-reader or accessibility certification.',
                'contrast-measurement':'Samples computed solid CSS colors composited through ancestors; no gradient or shadow analysis.',
                'native-inbox-invalid':'Validated browser inbox rejects malformed URLs before opening the native companion; invalid-input evidence is captured in Add URL.',
                'updater':'Update response and progress fixtures do not fetch or launch an installer.',
                'package-selection':'Only member/action and native group-checkbox behavior are exercised; the Downloads package parent is not itself a selected download.',
                'proxy':'The configured proxy screenshot uses a local-only setting and verifies persistence/revert, not a proxied connection.',
                'native-rendering':'The computed-layout file comes from the real Wails WebView. CSS font-family reports its stack, not the glyph fallback font. Fresh empty profiles are verified via native UI Automation and capture rather than the clipboard measurement hook.',
            })
            if manifest:
                manifest.environment.update(webview=observer.poll_version)
                manifest.flush()
                limitations['startup-fixture']='Clean binary only, without synthetic updater replies or delayed history bridge.'
                limitations['updater']='Ordinary Updates page captured; controlled test states and installs are not pictured.'
                limitations['native-rendering']='Computed CSS and CDP platform font records are separate. Missing platform font data is marked unavailable.'
            (out/'computed-layout.json').write_text(json.dumps(layout_samples,indent=2),encoding='utf-8')
            (out/'run-notes.json').write_text(json.dumps({'engine':'Native Windows Wails + real loopback download','dpi':captured_dpi,'screen':[desk_w,desk_h],'checks':results,'failures':failures,'functionalChecks':{k:v for k,v in results.items() if k in ['active-download-switch','failed-and-retry','native-interface-fallback','queues','browser-import-mixed-partial','browser-import-duplicate']},'visualChecks':{k:v for k,v in results.items() if k not in ['active-download-switch','failed-and-retry','native-interface-fallback']},'limitations':limitations,'images':[p.name for p in out.glob('*.png')],'recordings':[p.name for p in out.iterdir() if p.suffix in ('.gif','.mp4')]},indent=2))
            assert not failures,failures
        finally:
            subprocess.run(['taskkill','/IM',exe.name,'/F'],capture_output=True,check=False)
            server.shutdown()
            if taskbar_was_visible:ctypes.windll.user32.ShowWindow(taskbar,5)
            if current:win32api.ChangeDisplaySettings(current,0)

if __name__=='__main__': main()
