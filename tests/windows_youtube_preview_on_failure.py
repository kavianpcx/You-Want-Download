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
out=Path('video-evidence');out.mkdir()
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

with tempfile.TemporaryDirectory(prefix='ywd-youtube-fallback-',ignore_cleanup_errors=True) as outer:
 for mode in ('original','v2'):
  case=report['cases'][mode]={};p=None;w=None
  profile=Path(outer)/mode;profile.mkdir()
  try:
   p,w,db,dest=locate_profile(profile,mode,True)
   case['helper_sha256']=PIN
   case['helper_version']=subprocess.check_output([str(TOOL),'--version'],text=True,timeout=10).strip()
   case['dpi']=U.GetDpiForWindow(ctypes.c_void_p(w.handle))
   paste_review(w,db,dest,YT,case)
   def public_title():
    names=visible(w)
    return names if any('One Small Step' in n['name'] for n in names) else None
   case['visible']=wait(public_title,'Public preview title missing after legitimate extractor inspection',45)
   case['download_button_enabled']=any(x.is_visible() and x.is_enabled() and x.window_text()=='Download now' for x in w.descendants(control_type='Button'))
   assert not case['download_button_enabled']
   assert any('Access required' in n['name'] or 'authorized access' in n['name'].lower() or 'sign in' in n['name'].lower() for n in case['visible']),case['visible']
   no_jobs(db,dest);case.update(status='PASS',jobs=0,files=0)
   capture(w,mode+'-public-preview-with-access-diagnostic')
  except Exception as e:
   case.update(status='FAIL',error=str(e));traceback.print_exc()
   if w:capture(w,mode+'-failure')
  finally:stop(p);save()
assert all(c['status']=='PASS' for c in report['cases'].values())
