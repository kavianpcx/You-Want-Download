"""Exact packaged Windows daily-user journey, no seeded downloads or renderer injection."""
import ctypes, hashlib, json, os, re, subprocess, tempfile, time, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from pathlib import Path
from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import screen_mode, wait, pick, clipboard
from windows_next_wikimedia_qa import seed, native_control, element_visible
from windows_next_mediajobs_qa import read_shared_json
from windows_portable_capture import write_json

assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
U=ctypes.windll.user32;U.SetProcessDPIAware();screen_mode(prefer_large=True)
out=Path('daily-evidence');out.mkdir()
root=Path('release');receipt=json.loads((root/'nova-windows-receipt.json').read_text(encoding='utf-8-sig'))
assert receipt['commit']==os.environ['GITHUB_SHA'] and str(receipt['runId'])==os.environ['GITHUB_RUN_ID']
exe=(root/'You-Want-Download-0.6.4-Portable.exe').resolve()
sha=hashlib.sha256(exe.read_bytes()).hexdigest()
assert sha==next(a['sha256'] for a in receipt['assets'] if a['name']==exe.name)
payload=bytes(range(256))*98304
digest=hashlib.sha256(payload).hexdigest()
filename='daily-check.bin'
report={'product_commit':receipt['commit'],'driver_commit':os.environ['GITHUB_SHA'],'portable_sha256':sha,'expected_payload_bytes':len(payload),'expected_payload_sha256':digest,'cases':{}}
lock=Lock()
events=[]

class Fixture(BaseHTTPRequestHandler):
 def log_message(self,*_): pass
 def do_HEAD(self):self.answer(False)
 def do_GET(self):self.answer(True)
 def answer(self,body):
  if self.path!='/'+filename:self.send_error(404);return
  first,last=0,len(payload)-1;status=200
  raw=self.headers.get('Range','')
  if raw:
   m=re.fullmatch(r'bytes=(\d+)-(\d*)',raw)
   if not m:self.send_error(416);return
   first=int(m[1]);last=min(int(m[2]),len(payload)-1) if m[2] else len(payload)-1
   if first>last:self.send_error(416);return
   status=206
  self.send_response(status)
  self.send_header('Content-Type','application/octet-stream')
  self.send_header('Accept-Ranges','bytes')
  self.send_header('ETag','"daily-check-immutable-v1"')
  self.send_header('Last-Modified','Thu, 01 Jan 2026 00:00:00 GMT')
  self.send_header('Content-Length',str(last-first+1))
  if status==206:self.send_header('Content-Range',f'bytes {first}-{last}/{len(payload)}')
  self.end_headers()
  entry=dict(method=self.command,first=first,last=last,status=status,sent=0)
  with lock:events.append(entry)
  if not body:return
  try:
   for off in range(first,last+1,32768):
    chunk=payload[off:min(off+32768,last+1)]
    self.wfile.write(chunk);self.wfile.flush()
    with lock:entry['sent']+=len(chunk)
    if last>first:time.sleep(.035)
  except (OSError,ConnectionError):pass

def snapshot():
 with lock:return [e.copy() for e in events]
def traffic_once(w):
 choices=[c for c in w.descendants(control_type='ComboBox') if c.is_visible() and c.rectangle().width()>0 and c.window_text()=='Traffic mode']
 assert len(choices)==1, 'Expected one visible Traffic mode combo, got '+str(len(choices))
 return choices[0]
def snap(w,mode,label):
 time.sleep(.2)
 p=out/(mode+'-'+label+'.png');im=w.capture_as_image().convert('RGB')
 assert not all(a==b for a,b in im.getextrema()),'Blank actual application capture'
 im.save(p)
def click(w,name,kinds=('Button',),prefix=False):
 c=pick(w,name,kinds,prefix,15)
 assert c.is_enabled(),name
 c.click_input()
 return c
def field(w,id,labels):
 def locate():
  for c in w.descendants(control_type='Edit'):
   if c.is_visible() and c.is_enabled() and (c.element_info.automation_id==id or c.window_text() in labels):return c
  return None
 return wait(locate,'Native editor absent: '+id,10)
def set_text(w,id,labels,value):
 x=field(w,id,labels);x.click_input()
 wait(lambda:field(w,id,labels).element_info.element.CurrentHasKeyboardFocus,'Physical edit focus absent',6)
 send_keys('^a{BACKSPACE}',pause=.05)
 if value:
  clipboard(w,value);send_keys('^v',pause=.1)
 wait(lambda:field(w,id,labels).iface_value.CurrentValue==value,'Native input does not match expected value',6)
def current(db):
 items=read_shared_json(db).get('items',[])
 assert len(items)<=1,'Unexpected duplicate records'
 return items[0] if items else None
def row(w):
 return wait(lambda:next((c for c in w.descendants() if c.is_visible() and c.window_text()==filename and c.rectangle().width()>0),None),'Actual download row missing',12)
def context(w,name):
 row(w).right_click_input()
 return click(w,name,('MenuItem','Button'))
def no_row(w):return not any(c.is_visible() and c.window_text()==filename for c in w.descendants())
def launch(profile,env):
 p=subprocess.Popen([str(exe)],cwd=profile,env=env)
 w=wait(lambda:next((c for c in Desktop(backend='uia').windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==p.pid),None),'App absent',35)
 pick(w,'All downloads',('Button',),True,25)
 w.set_focus();U.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,4)
 time.sleep(.4);return p,w
def stop(p):
 if p and p.poll() is None:p.terminate();p.wait(timeout=12)
def save():write_json(out/'result.json',report)
with ThreadingHTTPServer(('127.0.0.1',0),Fixture) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with tempfile.TemporaryDirectory(prefix='ywd-user-daily-',ignore_cleanup_errors=True) as outer:
  for mode in ('v2',):
   case=report['cases'][mode]={'status':'FAIL','steps':{}}
   with lock:events.clear()
   profile=Path(outer)/mode;profile.mkdir()
   cfg,db,dest=seed(profile,mode)
   env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
   for k in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):env.pop(k,None)
   p=None;w=None
   try:
    p,w=launch(profile,env)
    case['window_dpi']=int(U.GetDpiForWindow(ctypes.c_void_p(w.handle)))
    traffic_once(w);snap(w,mode,'01-empty')
    click(w,'Add URL')
    url=f'http://127.0.0.1:{server.server_port}/{filename}'
    # Use the actual keyboard editor and address; no seeded history.
    x=field(w,'add-url',('Links',));x.click_input();send_keys(url,with_spaces=True,pause=.01)
    primary=wait(lambda:element_visible(w,'Download now',('Button',)),'Direct link review missing',20)
    assert primary.is_enabled()
    snap(w,mode,'02-reviewed-direct')
    assert current(db) is None and not snapshot(),'Download or probe before confirmation'
    case['steps']['preconfirmation']='PASS'
    primary.click_input()
    # Durable history is not a real-time progress feed. Verify actual network
    # bytes and the native enabled row control instead of polling checkpointed
    # JSON for transient progress.
    def active():
     sent=sum(e['sent'] for e in snapshot() if e['last']>e['first'])
     pause=element_visible(w,'Pause '+filename,('Button',))
     return sent if sent>=512*1024 and pause is not None and pause.is_enabled() else None
    case['steps']['active_server_bytes']=wait(active,'No active UI progress after confirmation',20)
    initial=current(db) or {}
    case['steps']['initial_durable_snapshot']={'status':initial.get('status'),'downloaded':initial.get('downloaded')}
    time.sleep(2.2);traffic_once(w);snap(w,mode,'03-active')
    click(w,'Pause '+filename)
    paused=wait(lambda:(x if (x:=current(db)) and x['status']=='paused' and 0<x.get('downloaded',0)<len(payload) else None),'Paused partial bytes did not persist',15)
    assert 0<paused.get('downloaded',0)<len(payload),paused
    case['steps']['paused_bytes']=paused['downloaded']
    snap(w,mode,'04-paused')
    # Search scoped to the current download list; restore after zero results.
    set_text(w,'search',('Search downloads','Search files'),'no-such-fixture')
    wait(lambda:no_row(w),'Search did not hide nonmatching row',8)
    traffic_once(w);snap(w,mode,'05-no-search-result')
    set_text(w,'search',('Search downloads','Search files'),'daily-check')
    row(w);snap(w,mode,'06-search-match')
    set_text(w,'search',('Search downloads','Search files'),'')
    case['steps']['search']='PASS'
    U.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,800,560,4);time.sleep(.5)
    frame=w.rectangle();case['compact_size']=[frame.width(),frame.height()]
    row(w).click_input();time.sleep(.35)
    row(w);traffic_once(w);snap(w,mode,'07-compact-selection')
    # Explicit contextual details are expected instead of an automatic fullscreen overlay.
    context(w,'Show details')
    snap(w,mode,'08-explicit-details')
    send_keys('{ESC}',pause=.12);time.sleep(.3)
    if no_row(w):
     # An explicit inspector close action is allowed; do not guess unrelated buttons.
     q=element_visible(w,'Close details',('Button',)) or element_visible(w,'Close download details',('Button',))
     if q:q.click_input()
    row(w);case['steps']['compact_details_roundtrip']='PASS'
    U.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,4);time.sleep(.35)
    click(w,'Resume '+filename)
    def complete():
     item=current(db)
     if item and item['status']=='error':raise AssertionError(item.get('error'))
     return item if item and item['status']=='completed' and not item.get('cleanupPending') else None
    item=wait(complete,'Resumed transfer did not reach durable completion',70)
    target=Path(item['target'])
    assert target.is_relative_to(dest) and target.is_file()
    assert target.stat().st_size==len(payload) and hashlib.sha256(target.read_bytes()).hexdigest()==digest
    assert item['downloaded']==len(payload)
    cache=dest/'.ywd-cache';assert not cache.exists() or not list(cache.rglob('*')) or not any(x.is_file() for x in cache.rglob('*'))
    traffic_once(w);snap(w,mode,'09-completed')
    row(w).right_click_input();time.sleep(.25)
    menus=[c.window_text() for c in w.descendants(control_type='MenuItem') if c.is_visible()]
    assert not any(c.startswith('Pause') for c in menus),menus
    snap(w,mode,'10-completed-actions')
    send_keys('{ESC}',pause=.1)
    case['steps']['final_integrity']='PASS'
    case['steps']['completed_menu']=menus
    case['actual_sha256']=digest;case['actual_bytes']=target.stat().st_size
    case['network']=snapshot()
    case['job_id']=item['id']
    stop(p);p=None
    p,w=launch(profile,env)
    persisted=current(db);assert persisted and persisted['id']==case['job_id'] and persisted['status']=='completed'
    row(w);snap(w,mode,'11-relaunch-preserved')
    case['steps']['relaunch']='PASS'
    case['status']='PASS'
   except Exception as e:
    case['error']=str(e);case['trace']=traceback.format_exc()
    case['network']=snapshot();traceback.print_exc()
    if w:
     try:snap(w,mode,'failure')
     except Exception:pass
     try:case['visible_labels']=[dict(name=c.window_text(),type=c.element_info.control_type) for c in w.descendants() if c.is_visible() and c.window_text()][:150]
     except Exception:pass
   finally:stop(p);save()
 server.shutdown()
assert all(c['status']=='PASS' for c in report['cases'].values())
