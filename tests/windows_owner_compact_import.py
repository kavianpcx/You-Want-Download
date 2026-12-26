"""Exact packaged video workflow: public-domain NASA speech footage via Commons;
YouTube official preview and real installed pinned resolver inspection ONLY.
No YouTube payload is retrieved, no credentials or access-control bypass.
"""
import ctypes, hashlib, json, os, re, shutil, subprocess, tempfile, time, traceback
import urllib.request, urllib.parse
from pathlib import Path
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
import windows_next_wikimedia_qa as ui
from windows_design_v2_qa import pick,wait,screen_mode
from windows_portable_capture import write_json

assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
U=ctypes.windll.user32;U.SetProcessDPIAware();screen_mode(prefer_large=True)
out=Path('gallery-scenes');out.mkdir()
root=Path('release');receipt=json.loads((root/'nova-windows-receipt.json').read_text(encoding='utf-8-sig'))
assert receipt['commit']==os.environ['CANDIDATE'] and str(receipt['runId'])==os.environ['SOURCE_RUN']
exe=(root/'You-Want-Download-0.6.4-Portable.exe').resolve()
sha=hashlib.sha256(exe.read_bytes()).hexdigest();assert sha==next(a['sha256'] for a in receipt['assets'] if a['name']==exe.name)
YT='https://www.youtube.com/watch?v=xSdHina-fTk'
TITLE='Apollo 11 Landing - first steps on the moon.ogv'
COMMONS='https://commons.wikimedia.org/wiki/File:Apollo_11_Landing_-_first_steps_on_the_moon.ogv'
TOOL=Path('trusted/yt-dlp.exe').resolve()
PIN='4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6'
report={'product_commit':receipt['commit'],'driver_commit':os.environ['GITHUB_SHA'],'portable_sha256':sha,'cases':{},
 'sources':{'youtube':YT,'commons':COMMONS,'license':'1969 original NASA historic first steps audio/video, public domain; no music. Commons description and NASA usage guidelines; YouTube only metadata inspection.'}}
def save():write_json(out/'result.json',report)
def capture(w,key):
 time.sleep(.25);w.capture_as_image().save(out/(key+'.png'))
def no_jobs(db,download):
 assert not ui.read_shared_json(db)['items'] and not list(download.iterdir()),'Unconfirmed source created a job or file'
def visible(w):
 return [{'name':x.window_text(),'type':x.element_info.control_type} for x in w.descendants() if x.is_visible() and x.window_text()]
def choose(w,name,kinds=('Button',)):
 c=ui.native_control(w,name,kinds,15);assert c.is_enabled();c.click_input();return c
def locate_profile(profile,mode,helper=False):
 cfg,db,dest=ui.seed(profile,mode)
 if helper:
  # 'Installed' in disposable profile only: exact upstream pinned file at the
  # production app-owned path, no OS-wide package, no PATH or JS/runtime change.
  assert TOOL.is_file() and hashlib.sha256(TOOL.read_bytes()).hexdigest()==PIN
  managed=cfg/'media-components'/'yt-dlp'/'2026.12.12'/'yt-dlp.exe'
  managed.parent.mkdir(parents=True);shutil.copy2(TOOL,managed)
  assert hashlib.sha256(managed.read_bytes()).hexdigest()==PIN
 env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
 for k in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):env.pop(k,None)
 proc=subprocess.Popen([str(exe)],cwd=profile,env=env)
 w=wait(lambda:next((c for c in Desktop(backend='uia').windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'App absent',35)
 pick(w,'All downloads',('Button',),True,25);w.set_focus()
 U.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,4);time.sleep(.4)
 return proc,w,db,dest
def paste_review(w,db,dest,url,case):
 ui.PAGE=url
 choose(w,'Add URL')
 ui.paste_media_link(w,db,dest,case)
 ui.open_inline_media_review(w,db,dest,case)
 no_jobs(db,dest)
def stop(p):
 if p and p.poll() is None:p.terminate();p.wait(timeout=12)



from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from threading import Thread
from windows_design_v2_qa import Handler
from PIL import ImageGrab

def inbox_review(cfg, desk, origin):
 inbox=cfg/'browser-inbox';inbox.mkdir(exist_ok=True)
 tmp=inbox/'new-review.json'
 tmp.write_text(json.dumps({'links':[origin+'/sample.zip',origin+'/notes.pdf'],'created':datetime.now(timezone.utc).isoformat()}),encoding='utf8')
 tmp.replace(inbox/'review.json')
 title='You Want Download - Review browser downloads'
 return wait(lambda:next((x for x in desk.windows(title=title) if x.is_visible()),None),'Native Import did not open',25)

def size(w,width,height):
 assert U.SetWindowPos(ctypes.c_void_p(w.handle),0,14,14,width,height,4)
 time.sleep(.35)

def keypress(w,key='^n'):
 w.set_focus()
 send_keys(key,pause=.12)

def desktop_scene(kind):
 with tempfile.TemporaryDirectory(prefix='ywd-gallery-short-',ignore_cleanup_errors=True) as tmp:
  profile=Path(tmp);p=None;w=None;server=None;serving=None
  try:
   p,w,db,dest=locate_profile(profile,'v2')
   case=report['cases'][kind]={}
   if kind in ('audio','collection'):
    ui.PAGE={'audio':'https://archive.org/details/Gemini4/712-AAB.mp3','collection':'https://archive.org/details/Gemini4'}[kind]
    paste_review(w,db,dest,ui.PAGE,case)
    if kind=='audio':size(w,800,560)
    expect='Audio only' if kind=='audio' else 'Search collection'
    kinds=('Text','RadioButton','Heading') if kind=='audio' else ('Edit',)
    wait(lambda:ui.element_visible(w,expect,kinds,fragment=True),'Ready native '+kind+' review missing',30)
    no_jobs(db,dest);capture(w,kind)
   elif kind=='advanced':
    paste_review(w,db,dest,COMMONS,case)
    ui.native_control(w,'More options',('Button','Group','TreeItem'),12).click_input()
    choose(w,'Choose exact stream')
    def focused_stream():
     c=ui.element_visible(w,'Exact stream',('ComboBox',))
     return c if c and c.element_info.element.CurrentHasKeyboardFocus else None
    select=wait(focused_stream,'The visible exact stream trigger did not receive native focus',12)
    send_keys('{ENTER}',pause=.15)
    assert select.iface_expand_collapse.CurrentExpandCollapseState==1
    capture(w,'exact-stream-open')
    send_keys('{ESC}',pause=.15)
    assert select.iface_expand_collapse.CurrentExpandCollapseState==0 and select.element_info.element.CurrentHasKeyboardFocus
    no_jobs(db,dest);case.update(keyboard_focus=True,escape='popup closed')
   elif kind=='mixed':
    choose(w,'Add URL')
    ui.clipboard(w,'https://archive.org/details/Gemini4/712-AAB.mp3\nhttps://loremfile.dev/pdf/sample.pdf')
    ui.focus_native(w,'Links',('Edit',));send_keys('^v',pause=.12)
    button=wait(lambda:ui.element_visible(w,'Review files and media',('Button',)),'Mixed review affordance missing',25)
    button.click_input()
    wait(lambda:ui.element_visible(w,'Filter batch results',('Edit',)) or ui.element_visible(w,'Back to links',('Button',)),'Mixed review did not open',30)
    wait(lambda:ui.element_visible(w,'Filter batch results',('Edit',)) and not ui.element_visible(w,'Cancel batch analysis',('Button',)),'Mixed review did not settle',35)
    select_all=wait(lambda:(c if (c:=ui.element_visible(w,'Select all available',('CheckBox',),True)) and c.is_enabled() else None),'Mixed review selection unavailable',10)
    if select_all.get_toggle_state()!=1:select_all.click_input()
    wait(lambda:ui.element_visible(w,'Download 2 now',('Button',)),'Two selected links did not reach actionable review',18)
    no_jobs(db,dest);case['selected_items']=2;case['jobs']=0;capture(w,kind)
   elif kind=='collections':
    choose(w,'Collections');capture(w,kind)
   elif kind=='import':
    cfg=db.parent
    data=ui.read_shared_json(db)
    data['queues']=[{'id':'daily','name':'Daily queues','concurrency':1},{'id':'owner','name':'Owner review queue','concurrency':1}]
    stop(p);p=None
    db.write_text(json.dumps(data),encoding='utf-8')
    env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
    p=subprocess.Popen([str(exe)],cwd=profile,env=env)
    desk=Desktop(backend='uia')
    wait(lambda:next((x for x in desk.windows(title='You Want Download') if x.is_visible() and x.element_info.process_id==p.pid),None),'App absent',30)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    serving=Thread(target=server.serve_forever,daemon=True);serving.start()
    view=inbox_review(cfg,desk,'http://127.0.0.1:'+str(server.server_port));w=view;size(view,580,450)
    # Preserve the import UI's real counts; do not depend on a localized or stale confirmation label.
    all_links=wait(lambda:(c if (c:=ui.element_visible(view,'Select all visible',('CheckBox',))) and c.is_enabled() else None),'Import selectable rows did not become ready',20)
    all_links.click_input()
    choose(view,'Choose download timing')
    choose(view,'Add to queue',('MenuItem','RadioButton','Button','Custom','MenuItemRadio'))
    if not ui.element_visible(view,'Queue',('ComboBox',)):
     choose(view,'Import settings')
    # Fresh locator and actual pointer first; base-select uses native picker semantics.
    picker=ui.native_control(view,'Queue',('ComboBox',),10);picker.click_input();time.sleep(.35)
    rect=view.rectangle();ImageGrab.grab((rect.left,rect.top,rect.right,rect.bottom)).save(out/'compact-import-mouse-open.png')
    case['after_mouse']=visible(view)
    def opened():
     c=ui.element_visible(view,'Queue',('ComboBox',))
     o=ui.element_visible(view,'Owner review queue',('ListItem','Text','MenuItem','DataItem','TreeItem','Button'))
     if o and o.is_visible():return True
     try:return c is not None and c.iface_expand_collapse.CurrentExpandCollapseState==1
     except Exception:return False
    wait(opened,'Mouse did not open an accessible queue picker',4)
    option=ui.element_visible(view,'Owner review queue',('ListItem','Text','MenuItem','DataItem','TreeItem','Button'))
    if option and option.is_visible():option.click_input()
    else:send_keys('{END}{ENTER}',pause=.15)
    wait(lambda:any('Owner review queue' in x.window_text() for x in view.descendants(control_type='Button') if x.is_visible()),'Explicit Import queue value did not reach the action',8)
    capture(view,'compact-import-selected')
    picker=ui.focus_native(view,'Queue',('ComboBox',));send_keys('{SPACE}',pause=.15)
    time.sleep(.25);ImageGrab.grab((rect.left,rect.top,rect.right,rect.bottom)).save(out/'compact-import-keyboard-open.png')
    case['after_keyboard']=visible(view);wait(opened,'Space did not open the queue picker',4)
    send_keys('{ESC}',pause=.15);time.sleep(.25)
    assert view.is_visible() and ui.element_visible(view,'Queue',('ComboBox',)) and not opened(),'Escape dismissed the settings panel or failed to close only the picker'
    no_jobs(db,dest);case.update(queue='Owner review queue',mouse='opened',keyboard='Space opened',escape='dismissed picker only',jobs=0)
   elif kind=='rtl-light':
    choose(w,'Settings');choose(w,'Appearance',('TabItem','Button'))
    light=pick(w,'Light',('RadioButton','Button'),True,12);light.click_input()
    capture(w,'light-appearance')
    choose(w,'General',('TabItem','Button'))
    choose(w,'App language',('ComboBox',))
    choose(w,'فارسی',('ListItem','Text','DataItem'))
    wait(lambda:ui.element_visible(w,'همهٔ دانلودها',('Button',),True),'Persian interface not active',15)
    label=next(c for c in w.descendants(control_type='ComboBox') if c.is_visible() and 'زبان' in c.window_text())
    label.click_input();send_keys('{DOWN}',pause=.12)
    capture(w,'persian-light-language-open')
    send_keys('{ESC}',pause=.12)
    assert label.iface_expand_collapse.CurrentExpandCollapseState==0
   case.update(status='PASS',dpi=U.GetDpiForWindow(ctypes.c_void_p(w.handle)))
  except Exception as e:
   report['cases'].setdefault(kind,{}).update(status='INCOMPLETE',error=str(e))
   if w:
    try:capture(w,kind+'-diagnostic')
    except Exception:pass
   traceback.print_exc()
  finally:
   stop(p)
   if server:
    server.shutdown();server.server_close();serving.join(timeout=4)
   save()
def setup_stills():
 from windows_nova_installer_upgrade import run_setup, uninstall, shutdown, EXE
 setup=(root/'You-Want-Download-0.6.4-x64-Setup.exe').resolve(strict=True)
 expected=next(a['sha256'] for a in receipt['assets'] if a['name']==setup.name)
 assert hashlib.sha256(setup.read_bytes()).hexdigest()==expected
 desk=Desktop(backend='uia')
 with tempfile.TemporaryDirectory(prefix='ywd-gallery-setup-',ignore_cleanup_errors=True) as tmp:
  install=Path(tmp)/'Fresh gallery'
  first=None
  try:
   first=subprocess.Popen([str(setup)])
   w=wait(lambda:next((x for x in desk.windows() if x.is_visible() and 'You Want Download' in x.window_text() and ('setup' in x.window_text().lower() or x.element_info.process_id==first.pid)),None),'Setup window unavailable',25)
   capture(w,'installer-welcome')
   case=report['cases']['installer']={'status':'CAPTURED','dpi':U.GetDpiForWindow(ctypes.c_void_p(w.handle))}
   stop(first); first=None
   run_setup(setup,install,'0.6.4')
   shutdown(install/EXE)
   uninstaller=install/'Uninstall.exe'
   first=subprocess.Popen([str(uninstaller)])
   w=wait(lambda:next((x for x in desk.windows() if x.is_visible() and 'You Want Download' in x.window_text() and 'uninstall' in x.window_text().lower()),None),'Uninstaller window unavailable',25)
   capture(w,'uninstaller-confirmation')
   report['cases']['uninstaller']={'status':'CAPTURED','dpi':U.GetDpiForWindow(ctypes.c_void_p(w.handle))}
  except Exception as e:report['cases']['setup-limit']={'status':'INCOMPLETE','error':str(e)}
  finally:
   stop(first)
   if (install/'Uninstall.exe').exists():uninstall(install)
   save()

lane=os.environ['SCENE']
if lane=='setup':
 setup_stills()
else:
 for kind in lane.split(','):
  desktop_scene(kind)
assert any(x['status'] in ('PASS','CAPTURED') for x in report['cases'].values()),report['cases']
