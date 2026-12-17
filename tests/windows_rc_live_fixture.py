"""Equivalent-state native Win32 screenshots. No production changes or fake speed samples."""
import argparse, json, os, re, subprocess, tempfile, time
from pathlib import Path
from threading import Event, Lock, Thread
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import pick, wait
from windows_typography_review import seed, native_window, click_button, PACKAGE
from windows_rc_probe_details import U, REQUESTS, current, switch, metrics
from PIL import ImageGrab

HERO_ONLY=os.environ.get('YWD_VISUAL_HERO_ONLY')=='1'
MIB=1024**2
LIVE={
    'Workstation recovery media.part01.rar': 1024*MIB,
    'Windows 11 Development Environment x64.iso': 1024*MIB,
    'Workspace fundamentals and training.mp4': 1024*MIB,
}
# Controlled throughput profile. These are server delays, not fake client samples.
CHUNK=32*1024
DATA=bytes(range(256))*(CHUNK//256)
ACTIVE_DELAYS=[0.009,0.021,0.032,0.013,0.018,0.036,0.011]

@contextmanager
def local_fixture():
    counts = {}
    lock = Lock()
    stop = Event()
    started=time.monotonic()
    class Serve(BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def do_HEAD(self): self.respond(False)
        def do_GET(self): self.respond(True)
        def respond(self,write):
            from urllib.parse import unquote, urlsplit
            key=unquote(urlsplit(self.path).path.removeprefix('/'))
            if key not in LIVE:
                self.send_error(404); return
            size=LIVE[key]; lo,hi=0,size-1
            r=re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
            if r:
                lo=int(r[1]); hi=min(size-1,int(r[2])) if r[2] else size-1
                if lo>hi:
                    self.send_response(416); self.send_header('Content-Range',f'bytes */{size}');self.end_headers();return
            self.send_response(206 if r else 200)
            self.send_header('Content-Length',str(hi+1-lo))
            self.send_header('Accept-Ranges','bytes')
            self.send_header('ETag','"visual-workload-1"')
            self.send_header('Content-Type','application/octet-stream')
            if r:self.send_header('Content-Range',f'bytes {lo}-{hi}/{size}')
            self.end_headers()
            if not write:return
            with lock:
                state=counts.setdefault(key,{'requests':[],'bytes':0})
                state['requests'].append([lo,hi])
            for i in range(lo,hi+1,CHUNK):
                if stop.is_set():break
                data=DATA[:min(CHUNK,hi+1-i)]
                try:self.wfile.write(data)
                except (OSError,ConnectionError):break
                with lock:state['bytes']+=len(data)
                if hi-lo>CHUNK:
                    shift=list(LIVE).index(key)
                    stop.wait(ACTIVE_DELAYS[(int((time.monotonic()-started)/3)+shift)%len(ACTIVE_DELAYS)])
    with ThreadingHTTPServer(('127.0.0.1',0),Serve) as server:
        thread=Thread(target=server.serve_forever)
        thread.start()
        def received():
            with lock:return json.loads(json.dumps(counts))
        try:yield f'http://127.0.0.1:{server.server_port}',received
        finally:
            stop.set()
            server.shutdown()
            thread.join(5)
            assert not thread.is_alive()

def prepare(home, host, design='v2'):
    from urllib.parse import quote
    config=seed(home)
    if design=='v2':(config/'interface-design').write_text('v2\n')
    root=config/'downloads.json';state=json.loads(root.read_text(encoding='utf-8'))
    rows=state['items'];sink=home/'Downloads'
    # Hold the last members, but stream the first one from the application engine.
    first=next(x for x in rows if x['fileName']==next(iter(LIVE)))
    first.update(status='queued',downloaded=0,total=next(iter(LIVE.values())),createdAt='2026-01-02T10:00:00Z')
    Path(first['target']).unlink()
    for i,(name,size) in enumerate(list(LIVE.items())[1:]):
        rows.insert(1+i,dict(id=f'native-active-{i}',fileName=name,directory=str(sink),target=str(sink/name),
                           status='queued',total=size,downloaded=0,createdAt='2026-01-01T10:00:00Z'))
    name='Long archive - گزارش بازبینی پروژه - وثائق التدريب - multiple destinations and workstations - snapshot-2026.tar.gz'
    rows.append(dict(id='native-long-name',fileName=name,directory=str(sink),target=str(sink/name),
                     status='error',total=12*MIB,downloaded=0,error='HTTP 404: The fixture is unavailable',
                     createdAt='2026-01-01T09:00:00Z'))
    # Use this same port for all URLs, but do not attempt to retrieve initially completed/held entries.
    for row in rows:row['url']=host+'/'+quote(row['fileName'])
    for j,q in enumerate(state['queues']):
        for i in range(2):
            name=f'{q["name"]} asset - lesson {i+2}.zip'
            rows.append(dict(id=f'queue-{j}-{i}',fileName=name,url=host+'/'+quote(name),
                             directory=str(sink),target=str(sink/name),status='held',total=20*MIB,
                             queueId=q['id'],queuePosition=i+2,queueHeld=True,createdAt='2026-01-01T08:00:00Z'))
    # Explicit future occurrence; the schedule should not steal live fixture slots.
    future=datetime.now(timezone.utc)+timedelta(days=4)
    state['queues'][2]['weeklySchedule']=dict(localTime='08:30',endLocalTime='14:00',weekdays=[int(future.strftime('%w'))],timeZone='UTC',nextAt=future.isoformat())
    root.write_text(json.dumps(state),encoding='utf-8')
    return config

def render_observation(data):
    try:return json.loads((data/'latest-webview.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}

def capture(win,out,label,display,data,flow,sizes=True):
    import ctypes
    win.set_focus()
    U.GetForegroundWindow.restype=ctypes.c_void_p
    wait(lambda:U.GetForegroundWindow()==win.handle,'capture HWND not foreground: '+label,6)
    m=metrics(win,display,0,display) if sizes else {}
    r=win.rectangle()
    if sizes:
        work,frame=m['work'],m['frame']
        bounds=(max(work[0],frame[0]),max(work[1],frame[1]),min(work[2],frame[2]),min(work[3],frame[3]))
    else:bounds=(r.left,r.top,r.right,r.bottom)
    mouse.move(coords=(bounds[2]-2,bounds[3]-2))
    time.sleep(.45)
    ImageGrab.grab(bounds,all_screens=True).save(out/(label+'.png'))
    (out/(label+'.json')).write_text(json.dumps(dict(window=m,bounds=bounds,webview=render_observation(data),fixture=flow()),ensure_ascii=False,indent=2),encoding='utf-8')

def ensure_live(data,flow):
    def check():
        obs=render_observation(data)
        y=[p.rsplit(',',1)[-1] for p in obs.get('chartPoints','').split()]
        return len(y)>=5 and len(set(y))>=3 and all(flow().get(key,{}).get('bytes',0)>MIB for key in LIVE)
    wait(check,'actual changing chart and three real transfer streams not demonstrated',35)

def run(exe,out,label,host,flow,design='v2'):
    with tempfile.TemporaryDirectory(prefix='ywd-craft-live-',ignore_cleanup_errors=True) as tmp:
        home=Path(tmp);config=prepare(home,host,design)
        data=home/'proof';data.mkdir()
        env=dict(os.environ,APPDATA=str(config.parent),LOCALAPPDATA=str(home/'Local'),USERPROFILE=str(home),
                 WEBVIEW2_USER_DATA_FOLDER=str(home/'WebView2'),YWD_INDEPENDENT_VISUAL_DIR=str(data))
        env.pop('YWD_QA_SCENARIO',None)
        proc=subprocess.Popen([str(exe)],cwd=home,env=env)
        desktop=Desktop(backend='uia')
        _,initial=current()
        try:
            w=native_window(desktop,'You Want Download',lambda:{proc.pid},50)
            if design=='original':
                click_button(w,'Settings')
                click_button(w,'Appearance')
                _,actual=switch((1440,900)); U.ShowWindow(w.handle,9); U.ShowWindow(w.handle,3)
                time.sleep(2)
                capture(w,out,label+'-original-appearance',actual,data,flow)
                return
            for request in (((1440,900),) if HERO_ONLY else REQUESTS):
                result,actual=switch(request)
                if actual!=request:raise AssertionError(f'Physical display unavailable: {request}, actual {actual} ({result})')
                U.ShowWindow(w.handle,9); U.ShowWindow(w.handle,3)
                time.sleep(.8)
                here=f'{label}-{actual[0]}x{actual[1]}'
                click_button(w,'All downloads')
                ensure_live(data,flow)
                capture(w,out,here+'-live-downloads',actual,data,flow)
                click_button(w,PACKAGE)
                child=pick(w,'Select '+PACKAGE+'.part01.rar',('DataItem',),True,12)
                child.click_input(coords=(110,max(4,child.rectangle().height()//2)))
                pick(w,'Copy link',('Button',),True,12)
                time.sleep(2)
                capture(w,out,here+'-archive-and-open-details',actual,data,flow)
                if request==(1440,900) and any(x.is_visible() and x.window_text()=='Show 7 more parts' for x in w.descendants(control_type='Button')):
                    click_button(w,'Show 7 more parts')
                    pick(w,'Select '+PACKAGE+'.part07.rar',('DataItem',),True,12)
                    capture(w,out,here+'-all-archive-parts-expanded',actual,data,flow)
                    (out/(here+'-archive-disclosure.json')).write_text(json.dumps({'keyboardAccessibleButton':'Show 7 more parts','firstRevealed':PACKAGE+'.part07.rar','visibleAfterInvoke':True}))
                click_button(w,'Close details')
                click_button(w,PACKAGE)
                if request==(1440,900) and not HERO_ONLY:
                    click_button(w,'Queues');click_button(w,'Media production')
                    pick(w,'Media production',('Text','Header','Heading'),False,10)
                    capture(w,out,here+'-weekly-queues',actual,data,flow)
                    click_button(w,'Settings')
                    for tab in ['General','Appearance','Downloads','Files','Network']:
                        click_button(w,tab);time.sleep(1.7)
                        expected=tab.casefold()
                        got=render_observation(data).get('tab')
                        print('Settings requested / selected',expected,got,flush=True)
                        capture(w,out,here+'-settings-'+expected,actual,data,flow)
                    click_button(w,'Updates');time.sleep(1.5)
                    capture(w,out,here+'-updates',actual,data,flow)
            if HERO_ONLY:
                click_button(w,'Queues');click_button(w,'Media production')
                pick(w,'Media production',('Text','Header','Heading'),False,10)
                capture(w,out,here+'-weekly-queues',actual,data,flow)
                return
            _,actual=switch((1440,900)); U.ShowWindow(w.handle,9); U.ShowWindow(w.handle,3)
            here=f'{label}-{actual[0]}x{actual[1]}'
            inbox=config/'browser-inbox';inbox.mkdir(exist_ok=True)
            payload={'links':[host+f'/deployment-resource.part{i:02d}.rar' for i in range(1,14)]+[host+'/Artifact-review.pdf',host+'/Training-overview.mp4'],
                     'created':datetime.now(timezone.utc).isoformat()}
            draft=inbox/'.write';draft.write_text(json.dumps(payload),encoding='utf-8');draft.replace(inbox/'review.json')
            review=native_window(desktop,'You Want Download - Review browser downloads',lambda:{proc.pid,*[p.pid for p in __import__('psutil').Process(proc.pid).children(recursive=True)]},30)
            item=pick(review,'deployment-resource.part01.rar',('CheckBox',),True,15)
            item.click_input()
            package=pick(review,'deployment-resource.rar',('CheckBox',),True,15)
            wait(lambda:package.get_toggle_state()==2,'native group selection should be indeterminate',8)
            capture(review,out,here+'-native-import',actual,data,flow,False)
            click_button(review,'Cancel')
            def review_gone():
                return not any(x.is_visible() for x in desktop.windows(title='You Want Download - Review browser downloads'))
            try:
                wait(review_gone,'native review did not close after its actual Cancel action',6)
            except AssertionError:
                # Close the dedicated isolated test window explicitly so unrelated screens
                # cannot be captured through it. Record any Cancel observation separately.
                review.close()
                wait(review_gone,'native review still above main window after close',8)
                (out/(label+'-review-cancel-observation.json')).write_text(json.dumps({'cancelObserved':False,'closedViaWindow':True}))
            w.set_focus()
            # Capture RTL with the same long mixed-script filenames. Change through the real UI.
            _,actual=switch((1440,900)); U.ShowWindow(w.handle,9);U.ShowWindow(w.handle,3)
            for lang,translated_picker,translated_downloads,locale in (
               ('العربية','App language','كل التنزيلات','ar'),
               ('فارسی','لغة التطبيق','همهٔ دانلودها','fa')):
                if locale=='ar':
                    click_button(w,'Settings');click_button(w,'General')
                combo=pick(w,translated_picker,('ComboBox',),True,12)
                combo.click_input()
                if locale=='fa':
                    # Use the actual keyboard order of the native HTML select in RTL.
                    # Clicking an off-screen UI Automation list item can select its neighbor.
                    send_keys('{HOME}{DOWN}{ENTER}')
                else:
                    pick(w,lang,('ListItem','Text'),True,10).click_input()
                wait(lambda:render_observation(data).get('lang')==locale,'language did not commit '+locale,10)
                if locale=='ar':
                    click_button(w,translated_downloads)
                    capture(w,out,label+'-1440x900-rtl-'+locale,actual,data,flow)
                    click_button(w,'الإعدادات');click_button(w,'عام')
                else:
                    click_button(w,translated_downloads)
                    capture(w,out,label+'-1440x900-rtl-'+locale,actual,data,flow)
        finally:
            subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
            try:
                import win32api
                win32api.ChangeDisplaySettings(initial,0)
            except Exception:pass

def main():
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Only disposable native Windows QA runner')
    p=argparse.ArgumentParser()
    p.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    p.add_argument('--label',required=True)
    p.add_argument('--source-sha',required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    (a.out/'build.json').write_text(json.dumps(dict(source=a.source_sha,design='V2 optional; Original tested independently',observationOnly=True,history='synthetic local fixtures',rates='actual throttled loopback HTTP transfers; no injected speed points'),indent=2))
    if not HERO_ONLY:
        with local_fixture() as (host,flow):run(a.exe,a.out,a.label,host,flow,'original')
    with local_fixture() as (host,flow):
        try:run(a.exe,a.out,a.label,host,flow,'v2')
        finally:(a.out/'http-evidence.json').write_text(json.dumps(flow(),indent=2))
if __name__=='__main__':main()
