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
report=dict(commit=os.environ['GITHUB_SHA'],driver=os.environ['GITHUB_SHA'],system=platform.platform(),utc=time.strftime('%FT%TZ',time.gmtime()),cases={})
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
   send_keys('{ESC}')
   enter('Retry inspection')
   ui.native_control(w,'Review setup')
   enter('Edit link')
   field=ui.focus_native(w,'Links',('Edit',))
   assert field.iface_value.CurrentValue.strip()==ui.PAGE
   shot('draft')
   send_keys('{ESC}')
   if mode=='v2':
    find=ui.focus_native(w,'Search downloads',('Edit',))
    send_keys('archive',pause=.10)
    assert find.iface_value.CurrentValue=='archive'
    shot('local-search')
    ui.focus_native(w,'Clear search')
    send_keys('{ENTER}')
    find=ui.focus_native(w,'Search downloads',('Edit',))
    assert find.iface_value.CurrentValue==''
  assert ui.read_shared_json(db)['items']==[] and not list(download.iterdir())
  case.update(status='pass',jobs=0,files=0,message=msg)
 finally:
  shutdown(exe)
  (out/'results.json').write_text(json.dumps(report,indent=2))
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
 root=Path(folder)
 app=root/'Installed'
 errors=[]
 for mode,name,exe in [('original','installed',app/EXE),('v2','portable',portable)]:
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
