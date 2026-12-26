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
out=Path('dropdown-evidence');out.mkdir()
root=Path('release');receipt=json.loads((root/'nova-windows-receipt.json').read_text(encoding='utf-8-sig'))
assert receipt['commit']==os.environ['GITHUB_SHA'] and str(receipt['runId'])==os.environ['GITHUB_RUN_ID']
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


from windows_premium_compact_queue import install_fixture, QUEUE
from PIL import ImageGrab
import pywinauto.mouse as mouse

def screenshot(w,name):
 time.sleep(.4)
 ImageGrab.grab().save(out/(name+'.png'))

def open_and_close(w, label, key, option_name=''):
 item=ui.native_control(w,label,('ComboBox','Button'),12)
 rect=item.rectangle()
 screenshot(w,key+'-closed')
 item.click_input();time.sleep(.4)
 screenshot(w,key+'-open')
 send_keys('{DOWN}',pause=.16)
 screenshot(w,key+'-keyboard-active')
 def expanded():
  try:return item.iface_expand_collapse.CurrentExpandCollapseState
  except Exception:return None
 before=expanded()
 if option_name:
  matches=[(c.window_text(),str(c.rectangle())) for c in w.descendants() if c.element_info.control_type in ('ListItem','MenuItem','Text') and c.is_visible() and c.window_text()==option_name]
 else:matches=[]
 send_keys('{ESC}',pause=.16);time.sleep(.3)
 screenshot(w,key+'-escape')
 after=expanded()
 return {'trigger':label,'trigger_bounds':[rect.left,rect.top,rect.right,rect.bottom],'expanded_before_escape':before,'expanded_after_escape':after,'option_geometry':matches}

def resize(w,width,height):
 assert U.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,width,height,4)
 time.sleep(.45)

with tempfile.TemporaryDirectory(prefix='ywd-native-menu-',ignore_cleanup_errors=True) as root:
 for mode in ('original','v2'):
  for route in ('settings','rules','queue','media','traffic'):
   key=mode+'-'+route;case=report['cases'][key]={};p=None;w=None
   profile=Path(root)/key;profile.mkdir()
   try:
    if route=='queue':
     cfg,_=install_fixture(profile)
     cfg.joinpath('interface-design').write_text(mode+'\n',encoding='ascii')
     db=cfg/'downloads.json';data=json.loads(db.read_text())
     data['queues'].append({'id':'audit-other','name':'Audit second queue','concurrency':1})
     db.write_text(json.dumps(data),encoding='utf-8')
     env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
     p=subprocess.Popen([str(exe)],cwd=profile,env=env)
     w=wait(lambda:next((c for c in Desktop(backend='uia').windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==p.pid),None),'App absent',35)
     pick(w,'All downloads',('Button',),True,25)
     resize(w,1440,900)
     choose(w,'Queues');choose(w,'Open queue: '+QUEUE)
     schedule=ui.element_visible(w,'Schedule',('Button','TabItem'))
     if schedule:schedule.click_input()
     screenshot(w,key+'-schedule')
     resize(w,800,560)
     if mode=='original':
      case.update(open_and_close(w,'Select queue',key,'Audit second queue'))
      picker=ui.focus_native(w,'Select queue',('ComboBox',))
      send_keys('{ENTER}{END}{ENTER}',pause=.14)
      wait(lambda:ui.element_visible(w,'Audit second queue',('Text','Button','Group'),True),'Keyboard selection did not activate the second queue',10)
      screenshot(w,key+'-selected')
      case['keyboard_selected']='Audit second queue'
     else:case['schedule_control']='Schedule mode uses choice buttons; no corresponding dropdown in this case.'
    else:
     p,w,db,dest=locate_profile(profile,mode)
     if route=='settings':
      choose(w,'Settings')
      if mode=='v2':case.update(open_and_close(w,'App language',key,'English'))
      else:
       choose(w,'Connection',('Button','TabItem'))
       case.update(open_and_close(w,'Network routing mode',key,'System default'))
     elif route=='rules':
      choose(w,'Collections');choose(w,'Smart rules');choose(w,'New rule');resize(w,800,560)
      case.update(open_and_close(w,'Add action',key))
     elif route=='traffic':case.update(open_and_close(w,'Traffic mode',key,'Balanced'))
     else:
      paste_review(w,db,dest,COMMONS,case);resize(w,800,560)
      found=ui.element_visible(w,'Format',('ComboBox',))
      if found:case.update(open_and_close(w,'Format',key))
      else:
       case['scope']='No Format dropdown exposed by this source/mode. See actual media review.'
       screenshot(w,key+'-review')
     no_jobs(db,dest)
    case['dpi']=U.GetDpiForWindow(ctypes.c_void_p(w.handle))
    case['status']='CAPTURED'
   except Exception as e:
    case.update(status='INCOMPLETE',error=str(e));traceback.print_exc()
    if w:screenshot(w,key+'-failure')
   finally:stop(p);save()
for key in ('original-rules','v2-rules','v2-media','original-traffic','v2-traffic','original-queue'):
 c=report['cases'][key];assert c.get('status')=='CAPTURED' and c.get('expanded_before_escape')==1 and c.get('expanded_after_escape')==0,(key,c)
