"""Official public metadata only, never downloads media or runs a resolver executable."""
import ctypes, hashlib, json, os, subprocess, tempfile, time, traceback
from pathlib import Path
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
import windows_next_wikimedia_qa as ui
from windows_design_v2_qa import pick, wait, screen_mode

assert os.environ['RUNNER_ENVIRONMENT']=='github-hosted'
U=ctypes.windll.user32;U.SetProcessDPIAware();screen_mode(prefer_large=True)
exe=next(Path('release').glob('*Portable.exe')).resolve()
out=Path('provider-evidence');out.mkdir()
report={'commit':os.environ['GITHUB_SHA'],'portable_sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),'cases':{}}
# These are public provider documentation/sample links. The application opens
# official metadata only. It never clicks Download, plays media or installs tools.
source={'SoundCloud':'https://soundcloud.com/forss/flickermood',
        'Vimeo':'https://vimeo.com/76979871',
        'TikTok':'https://www.tiktok.com/@scout2015/video/6718335390845095173'}
def save(): (out/'acceptance.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
def run(profile,mode,name,url):
 cfg,db,dest=ui.seed(profile,mode)
 env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
 for k in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):env.pop(k,None)
 case=report['cases'][mode+'-'+name]={}
 proc=subprocess.Popen([str(exe)],cwd=profile,env=env)
 w=None
 try:
  desk=Desktop(backend='uia')
  w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'App absent',35)
  pick(w,'All downloads',('Button',),True,25)
  w.set_focus();U.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,4);time.sleep(.4)
  case['dpi']=int(U.GetDpiForWindow(ctypes.c_void_p(w.handle)))
  ui.native_control(w,'Add URL',('Button',),10).click_input()
  ui.PAGE=url
  ui.paste_media_link(w,db,dest,case)
  ui.open_inline_media_review(w,db,dest,case)
  def ready():
   nodes=[x for x in w.descendants() if x.is_visible() and x.element_info.control_type in ('Text','Button','Heading')]
   labels=[x.window_text() for x in nodes]
   if any(name in s for s in labels) and any('Open original source' in s or 'Retry inspection' in s or 'No verified' in s or 'Metadata' in s or 'No downloadable media' in s for s in labels):return labels
   return None
  labels=wait(ready,'Provider preview did not expose a source and honest unavailable or metadata status',30)
  case['visible_labels']=labels[-85:]
  assert not any(x.is_enabled() for x in w.descendants(control_type='Button') if x.is_visible() and x.window_text() in ('Download now','Add to queue','Add to list'))
  assert ui.read_shared_json(db)['items']==[] and not list(dest.iterdir())
  case['recognition']='PASS';case['jobs']=0;case['files']=0
  # The actual visual preview is retained. A human reviewer must distinguish
  # provider-supplied title/creator from the missing-helper placeholder.
  case['provider_metadata']='REVIEW_ACTUAL_LABELS'
  w.capture_as_image().save(out/(mode+'-'+name+'.png'))
 except Exception as exc:
  case['recognition']='FAIL';case['error']=str(exc);traceback.print_exc()
  if w:w.capture_as_image().save(out/(mode+'-'+name+'-error.png'))
 finally:
  if proc.poll() is None:proc.terminate();proc.wait(timeout=12)
  save()
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as outer:
 for name,url in source.items():
  for mode in ('v2','original'):
   folder=Path(outer)/(mode+'-'+name);folder.mkdir();run(folder,mode,name,url)
assert all(c.get('recognition')=='PASS' for c in report['cases'].values())
