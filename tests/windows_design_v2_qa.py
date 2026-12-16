"""Isolated Windows QA: exact production webview, real Wails bindings and local files."""
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import ctypes
from datetime import datetime, timezone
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

ARCHIVE = 'Debian workstation recovery'
FIXTURE = bytes(range(256)) * 65536
fast = Event()
requests = []

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_HEAD(self): self.respond(False)
    def do_GET(self): self.respond(True)
    def respond(self, write):
        if self.path.startswith('/missing'): self.send_error(404); return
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
                    if self.path=='/switch-proof.bin' and not fast.is_set(): time.sleep(.095)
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

def screen_mode():
    try:
        current=win32api.EnumDisplaySettings(None,win32con.ENUM_CURRENT_SETTINGS)
        if current.PelsWidth>=1460 and current.PelsHeight>=930:
            return current
        i=0
        while True:
            mode=win32api.EnumDisplaySettings(None,i);i+=1
            if (mode.PelsWidth,mode.PelsHeight,mode.BitsPerPel)==(1600,1000,32) or (mode.PelsWidth>=1600 and mode.PelsHeight>=980 and mode.BitsPerPel==32):
                if win32api.ChangeDisplaySettings(mode,0)==win32con.DISP_CHANGE_SUCCESSFUL:
                    return current
    except Exception as error:
        print(f'Could not enlarge runner desktop: {error}',flush=True)
    return None

def main():
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':
        raise RuntimeError('Native QA requires a disposable Windows GitHub runner.')
    out=Path('qa-design-v2').resolve();out.mkdir(exist_ok=True)
    exe=Path(sys.argv[1]).resolve(strict=True)
    current=screen_mode()
    results={}
    failures={}
    with tempfile.TemporaryDirectory(prefix='ywd-v2-native-',ignore_cleanup_errors=True) as temp, ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        host=f'http://127.0.0.1:{server.server_port}'
        profile=Path(temp)
        downloads=profile/'Downloads'; downloads.mkdir()
        config=profile/'AppData'/'Roaming'/'YouWantDownload';config.mkdir(parents=True)
        (config/'startup-choice-v1').write_text('dismissed\n')
        rows=[]
        for i in range(1,4):
            name=f'{ARCHIVE}.part{i:02d}.rar'
            p=downloads/name;p.write_bytes(bytes(i*3000))
            rows.append(dict(id=f'part-{i}',url=f'{host}/part{i}',fileName=name,directory=str(downloads),target=str(p),status='completed',total=i*3000,downloaded=i*3000,createdAt='2026-12-01T10:00:00Z'))
        for i,(name,status) in enumerate([('Graphics driver.exe','completed'),('Archived project notes.pdf','completed'),('Resource artwork.zip','paused'),('Conference videos.mp4','paused'),('Missing report.pdf','error')]):
            p=downloads/name
            if status=='completed':p.write_bytes(bytes(1024))
            rows.append(dict(id=f'file-{i}',url=f'{host}/archive-{i}',fileName=name,directory=str(downloads),target=str(p),status=status,total=1024,downloaded=1024 if status=='completed' else 0,error='HTTP 404' if status=='error' else '',createdAt='2026-12-01T11:00:00Z'))
        for i,row in enumerate(x for x in rows if x['id']=='file-3'):
            row.update(queueId='qa-queue',queuePosition=i+1,queueHeld=True)
        seeded=downloads/'switch-proof.bin'
        rows.append(dict(id='active-proof',url=host+'/switch-proof.bin',fileName=seeded.name,directory=str(downloads),target=str(seeded),status='queued',downloaded=0,createdAt='2026-12-01T12:00:00Z'))
        settings=dict(concurrency=3,segments=1,downloadDirectory=str(downloads),networkMode='system',interfaces=[],retries=2,autoPaste=False)
        (config/'downloads.json').write_text(json.dumps({'items':rows,'settings':settings,'queues':[{'id':'qa-queue','name':'Workstation setup','concurrency':2}]}),encoding='utf-8')
        env=dict(os.environ,APPDATA=str(config.parent),USERPROFILE=str(profile))
        desktop=Desktop(backend='uia')
        def launch():
            proc=subprocess.Popen([str(exe)],env=env,stdout=(out/'app.log').open('ab'),stderr=subprocess.STDOUT)
            return proc
        proc=launch()
        def window(old_pid=None,title='You Want Download'):
            def match():
                return next((w for w in desktop.windows(title=title) if w.is_visible() and w.element_info.process_id!=old_pid),None)
            return wait(match,f'window {title} did not open',40)
        def pic(w,name):
            w.set_focus()
            r=w.rectangle()
            mouse.move(coords=(max(0,r.left-6),max(0,r.top-6)))
            time.sleep(.45)
            img=w.capture_as_image()
            if not img or not img.getbbox():raise AssertionError('window screenshot is blank')
            img.save(out/(name+'.png'))
            print(f'CAPTURE {name} {img.width}x{img.height}',flush=True)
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
            ok=ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(w.handle),0,15,20,ww,hh,0x04)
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
                    action(w,'Back to Original design')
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
                v2=change(old,'v2')
                wait(lambda:any(start>0 and write and stop-start>32768 for name,start,stop,write in requests if name=='/switch-proof.bin'),'the transfer did not resume from partial bytes in V2',18)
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
                assert next(x for x in json.loads((config/'downloads.json').read_text())['items'] if x['id']=='file-2')['status']=='paused'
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
            def group():
                all_page();action(w,ARCHIVE)
                # The child name is part of an accessible row; avoid its checkbox.
                found=pick(w,'Select '+ARCHIVE+'.part01.rar',('DataItem',),True)
                found.click_input(coords=(110,max(4,found.rectangle().height()//2)))
                pick(w,'Close details')
                pic(w,'02-expanded-package-and-details')
                action(w,'Close details')
            attempt('expanded-archive',group)
            def add():
                all_page();action(w,'Add URL');pic(w,'03-add-url');send_keys('{ESC}')
            attempt('add-url',add)
            def review():
                inbox=config/'browser-inbox';inbox.mkdir(exist_ok=True)
                payload=json.dumps({'links':[host+'/sample.zip',host+'/logo.png',host+'/notes.pdf'],'created':datetime.now(timezone.utc).isoformat()})
                scratch=inbox/'.write';scratch.write_text(payload,encoding='utf-8');scratch.replace(inbox/'review.json')
                r=window(title='You Want Download - Review browser downloads')
                pick(r,'sample.zip',('CheckBox','Text'),True,15)
                pic(r,'04-native-browser-import')
                r.close()
            attempt('browser-import',review)
            def queues():
                action(w,'Queues');pick(w,'Workstation setup',('Button','Text'),True);pic(w,'05-queues')
            attempt('queues',queues)
            for name in ['General','Appearance','Downloads','Files','Network']:
                def settings_page(name=name):
                    action(w,'Settings');select(w,name);pic(w,'settings-'+name.lower())
                attempt('settings-'+name.lower(),settings_page)
            attempt('updates',lambda:(action(w,'Updates'),pic(w,'06-updates')))
            for theme in ['Cinema','Light','Pink','Matrix','Pure Black','Classic']:
                def palette(theme=theme):
                    action(w,'Settings');select(w,'Appearance')
                    click(w,theme,('RadioButton','Text'),prefix=True)
                    action(w,'Keep');time.sleep(.4);all_page()
                    pic(w,'theme-'+theme.lower().replace(' ','-'))
                attempt('theme-'+theme.lower(),palette)
            for width,height in [(800,560),(1024,690),(1440,900)]:
                def responsive(width=width,height=height):
                    if width+20>desk_w or height+30>desk_h:
                        raise AssertionError(f'runner desktop {desk_w}x{desk_h} cannot contain requested frame')
                    got=resize(w,width,height)
                    assert abs(got[0]-width)<=2 and abs(got[1]-height)<=2,got
                    all_page();pic(w,f'viewport-{width}x{height}')
                attempt('viewport-'+str(width),responsive)
            def rtl():
                action(w,'Settings');select(w,'General')
                combo=pick(w,'App language',('ComboBox',),True);combo.click_input()
                click(w,'فارسی',('ListItem','Text'),True)
                wait(lambda:pick(w,'همهٔ دانلودها',('Button',),True,3),'Persian navigation absent',15).click_input()
                pic(w,'rtl-persian')
            attempt('rtl',rtl)
            (out/'run-notes.json').write_text(json.dumps({'engine':'Native Windows Wails + real loopback download','dpi':ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(w.handle)),'screen':[desk_w,desk_h],'checks':results,'failures':failures,'images':[p.name for p in out.glob('*.png')]},indent=2))
            assert not failures,failures
        finally:
            subprocess.run(['taskkill','/IM',exe.name,'/F'],capture_output=True,check=False)
            server.shutdown()
            if current:win32api.ChangeDisplaySettings(current,0)

if __name__=='__main__': main()
