"""Offline missing-tool path. Synthetic short link, no content acquisition."""
import os, ctypes, json, hashlib, time, tempfile, subprocess, platform, traceback
from pathlib import Path
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
import windows_next_wikimedia_qa as ui
from windows_nova_installer_upgrade import run_setup, uninstall, shutdown, EXE
from windows_design_v2_qa import wait,pick,screen_mode
assert os.environ['RUNNER_ENVIRONMENT']=='github-hosted'
ctypes.windll.user32.SetProcessDPIAware()
screen_mode(prefer_large=True)
ui.PAGE='https://youtu.be/00000000000'
out=Path('evidence');out.mkdir(exist_ok=True)
dist=Path('candidate-distribution')
portable=next(dist.glob('*Portable.exe')).resolve()
digest=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
report=dict(commit='1902eba5586a458382c71dc4ed575ff832bdeaf6',driver=os.environ['GITHUB_SHA'],system=platform.platform(),utc=time.strftime('%FT%TZ',time.gmtime()),cases={})
def exercise(exe,mode,name):
 case=report['cases'][name]={'sha256':digest(exe),'status':'started'}
 profile=root/("profile-"+name);profile.mkdir()
 cfg,db,download=ui.seed(profile,mode)
 env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
 proc=subprocess.Popen([str(exe)],cwd=profile,env=env)
 try:
  desk=Desktop(backend='uia')
  w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'No app',35)
  pick(w,'All downloads',('Button',),True,25)
  w.set_focus()
  def shot(label):
   time.sleep(.35);w.capture_as_image().save(out/(name+'-'+label+'.png'))
  def enter(label):
   ui.focus_native(w,label);send_keys('{ENTER}',pause=.12)
  enter('Add URL');ui.focus_native(w,'Links',('Edit',))
  ui.paste_media_link(w,db,download,case);ui.open_inline_media_review(w,db,download,case)
  before=False
  msg='Media metadata requires a trusted local resolver' if before else 'No verified yt-dlp is active'
  wait(lambda:ui.element_visible(w,msg,fragment=True),'Missing expected resolver state',15)
  shot('result')
  if not before:
   enter('Review setup');ui.focus_native(w,'Back to link');shot('setup')
   enter('Review install')
   def blocked():
    return any(ui.element_visible(w,x,fragment=True) for x in ('cannot bypass','configured system proxy'))
   gate=wait(lambda:'blocked' if blocked() else ('confirm' if ui.element_visible(w,'Install component',('Button',)) else None),'No publisher result',35)
   if gate=='confirm':
    enter('Install component')
    started=time.monotonic()
    deadline=started+180
    tool=None
    ui_state={}
    stage_peak=0
    while time.monotonic()<deadline:
     root_dir=cfg/'media-components'
     for q in root_dir.rglob('yt-dlp.exe'):
      try:
       stamp=q.stat()
       if any(part.startswith('.install-') for part in q.parts):
        stage_peak=max(stage_peak,stamp.st_size)
       else:
        tool=q
      except FileNotFoundError:
       continue
     for needle in ('Managed component verified and installed.','failed pinned SHA-256','component directory appeared','Access is denied','official component download unavailable','process cannot access','cannot bypass','Downloading optional component'):
      if needle not in ui_state and ui.element_visible(w,needle,fragment=True):
       ui_state[needle]=round(time.monotonic()-started,2)
     if tool is not None:
      break
     if any(k in ui_state for k in ('failed pinned SHA-256','component directory appeared','Access is denied','official component download unavailable','process cannot access','cannot bypass')):
      break
     time.sleep(.6)
    case.update(staging_peak_bytes=stage_peak,committed_file_present=bool(tool),ui_observations=ui_state)
    if tool is not None:
     pin='4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6'
     case['component_sha256']=digest(tool)
     assert case['component_sha256']==pin
     ver=subprocess.run([str(tool),'--ignore-config','--version'],env=env,capture_output=True,text=True,timeout=20)
     case.update(component_version=ver.stdout.strip(),runtime_exit=ver.returncode)
     if ui.element_visible(w,'Managed component verified and installed.',fragment=True):
      ui_state.setdefault('Managed component verified and installed.',round(time.monotonic()-started,2))
    else:
     case['component']='commit-unverified'
   else:
    case.update(component='blocked by configured proxy or adapter routing')
   shot('component')
   enter('Back to link')
   enter('Edit link')
   field=ui.focus_native(w,'Links',('Edit',))
   assert field.iface_value.CurrentValue.strip()==ui.PAGE
   shot('draft')
   case['draft_retained']=True
   if gate=='confirm':assert case.get('component_version')=='2026.12.12' and case.get('runtime_exit')==0,'Committed version not verified'
  assert ui.read_shared_json(db)['items']==[] and not list(download.iterdir())
  case.update(status='pass',jobs=0,files=0,message=msg)
 finally:
  shutdown(exe)
  (out/'results.json').write_text(json.dumps(report,indent=2))
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
 root=Path(folder)
 app=root/'Installed'
 errors=[]
 for mode,name,exe in [('original','installed',app/EXE)]:
  try:
   if name=='installed':
    run_setup(next(dist.glob('*Setup.exe')).resolve(),app,'0.6.4')
    assert digest(exe)==digest(portable)
   exercise(exe,mode,name)
  except Exception:
   errors.append(name);traceback.print_exc()
  finally:
   if name=='installed' and (app/'Uninstall.exe').exists():uninstall(app)
 assert not errors,errors
