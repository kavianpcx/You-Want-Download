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
    def verified():
     for f in profile.rglob('yt-dlp.exe'):
      if not any(p.startswith('.install-') for p in f.parts) and digest(f)=='4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6':return f
    tool=wait(lambda:verified() if ui.element_visible(w,'Managed component verified and installed.',fragment=True) else None,'Pinned tool was not installed',185)
    version=subprocess.check_output([str(tool),'--ignore-config','--version'],env=env,text=True,timeout=20).strip()
    assert version=='2026.12.12',version
    case.update(component='installed',component_sha256=digest(tool),component_version=version)
   else:
    case.update(component='blocked by configured proxy or adapter routing')
   shot('component')
   enter('Back to link')
   enter('Edit link')
   field=ui.focus_native(w,'Links',('Edit',))
   assert field.iface_value.CurrentValue.strip()==ui.PAGE
   shot('draft')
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
