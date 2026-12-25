"""Offline missing-tool path. Synthetic short link, no content acquisition."""
import os, ctypes, json, hashlib, time, tempfile, subprocess, platform, traceback
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import windows_nova_installer_lifecycle as lifecycle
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
report=dict(commit=os.environ.get('YWD_PACKAGE_COMMIT',os.environ['GITHUB_SHA']),driver=os.environ['GITHUB_SHA'],system=platform.platform(),utc=time.strftime('%FT%TZ',time.gmtime()),cases={})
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
   if name=='installed':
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
   else:
    send_keys('{ESC}')
   if name!='installed':
    enter('Retry inspection')
    ui.native_control(w,'Review setup')
   enter('Edit link')
   field=ui.focus_native(w,'Links',('Edit',))
   assert field.iface_value.CurrentValue.strip()==ui.PAGE
   shot('draft')
   send_keys('{ESC}')
   if name=='installed' and case.get('component')!='blocked by configured proxy or adapter routing':
    assert case.get('component_version')=='2026.12.12' and case.get('runtime_exit')==0
   shot('home')
  assert ui.read_shared_json(db)['items']==[] and not list(download.iterdir())
  case.update(status='pass',jobs=0,files=0,message=msg)
 finally:
  shutdown(exe)
  (out/'results.json').write_text(json.dumps(report,indent=2))
def exercise_search(exe,mode,name,server):
 profile=root/('search-'+name);profile.mkdir()
 cfg,db,download=ui.seed(profile,mode)
 data=ui.read_shared_json(db)
 def job(id,filename,status):
  return dict(id=id,fileName=filename,url=f'http://127.0.0.1:{server.server_port}/'+filename,
              directory=str(download),target=str(download/filename),status=status,
              total=32*1024*1024,downloaded=0,createdAt='2025-01-01T00:00:00Z')
 data['items']=[job('live-fixture','Active-test.bin','queued'),job('paused-fixture','Paused-test.bin','paused')]
 db.write_text(json.dumps(data),encoding='utf-8')
 env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
 proc=subprocess.Popen([str(exe)],cwd=profile,env=env)
 def shown(w,text):
  return next((c for c in w.descendants() if c.is_visible() and c.window_text()==text and c.rectangle().width()>0),None)
 try:
  desk=Desktop(backend='uia')
  w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'No app',35)
  pick(w,'All downloads',('Button',),True,25)
  assert ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(w.handle),0,20,20,800,560,4)
  wait(lambda:server.active[mode]>0,'Real active transfer did not start',20)
  def enter(text):
   field=ui.focus_native(w,'Search downloads',('Edit',))
   send_keys('^a'+text,pause=.09)
   assert field.iface_value.CurrentValue==text
  for query,found,other in [('Active','Active-test.bin','Paused-test.bin'),('Paused','Paused-test.bin','Active-test.bin')]:
   enter(query);wait(lambda:shown(w,found) and not shown(w,other),'Scoped row did not match',12)
   w.capture_as_image().save(out/(name+'-search-'+query+'.png'))
  enter('no-match')
  wait(lambda:shown(w,'No matching downloads') and not shown(w,'Paste a link to get started.'),'Filtered empty copy',12)
  w.capture_as_image().save(out/(name+'-search-empty.png'))
  clear=next((x for x in w.descendants(control_type='Button') if 'Clear search'==x.window_text() and x.is_visible()),None)
  assert clear is not None
  clear.click_input()
  wait(lambda:shown(w,'Paused-test.bin') and shown(w,'Active-test.bin'),'Clear did not restore both rows',12)
  assert ui.focus_native(w,'Search downloads',('Edit',)).iface_value.CurrentValue==''
  report['cases'][name]['active_and_paused_search']='pass'
 finally:shutdown(exe)

class LoopbackFile(BaseHTTPRequestHandler):
 def do_HEAD(self):
  self.send_response(200);self.send_header('Content-Length',str(32*1024*1024));self.end_headers()
 def do_GET(self):
  self.do_HEAD()
  for _ in range(512):
   try:self.wfile.write(bytes(65536));self.wfile.flush()
   except OSError:return
   self.server.active[self.server.mode]+=65536
   time.sleep(.10)
 def log_message(self,*args):pass

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, ThreadingHTTPServer(('127.0.0.1',0),LoopbackFile) as server:
 root=Path(folder)
 app=root/'Installed'
 errors=[]
 server.active={'original':0,'v2':0}
 thread=Thread(target=server.serve_forever);thread.start()
 installer_report={'checks':{},'screenshots':[],'progress':{},'videos':[]}
 lifecycle.VERSION='0.6.4'
 try:
  for mode,name,exe in [('v2','portable',portable)]:
   try:
    server.mode=mode
    if name=='installed':
     setup=next(dist.glob('*Setup.exe')).resolve()
     lifecycle.setup_scenario(setup,app,out,installer_report,'candidate-current')
     assert digest(exe)==digest(portable)
    report['cases'][name]={'sha256':digest(exe),'status':'search-only'}
    exercise_search(exe,mode,name,server)
   except Exception:
    errors.append(name);traceback.print_exc()
   finally:
    if name=='installed' and (app/'Uninstall.exe').exists():
     try:lifecycle.ui_uninstall(app,out,installer_report)
     except Exception:
      errors.append('uninstall');traceback.print_exc()
      if (app/'Uninstall.exe').exists():uninstall(app)
    (out/'results.json').write_text(json.dumps(report,indent=2))
    (out/'installer-results.json').write_text(json.dumps(installer_report,indent=2))
 finally:
  server.shutdown();thread.join()
 assert not errors,errors
