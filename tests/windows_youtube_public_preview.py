"""Targeted exact Windows package acceptance. No actual provider requests."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import traceback

from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
import windows_next_wikimedia_qa as ui
from windows_design_v2_qa import pick, wait, screen_mode
from windows_premium_compact_queue import install_fixture, QUEUE
from windows_queue_clock_controls import find_clock, clock_value

assert os.environ['RUNNER_ENVIRONMENT']=='github-hosted'
ctypes.windll.user32.SetProcessDPIAware()
screen_mode(prefer_large=True)
ui.PAGE='https://youtu.be/_1GxDbRzHOo?is=olY4dWCcCMG0XGYh'
exe=next(Path('release').glob('*Portable.exe')).resolve()
out=Path('acceptance');out.mkdir()
report={'source_commit':os.environ['YWD_PACKAGE_COMMIT'],'driver_commit':os.environ['GITHUB_SHA'],
        'portable_sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),'cases':{}}

def run(profile,mode,feature):
 if feature=='queue':
  cfg,_=install_fixture(profile);db=cfg/'downloads.json';download=profile/'Downloads'
 else:
  cfg,db,download=ui.seed(profile,mode)
 env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
 key=mode+'-'+feature
 case=report['cases'][key]={}
 proc=subprocess.Popen([str(exe)],cwd=profile,env=env)
 try:
  desk=Desktop(backend='uia')
  w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'No app',35)
  def click(label,kinds=('Button','TabItem','MenuItem','Text','RadioButton','Group')):
   item=ui.native_control(w,label,kinds,12)
   item.click_input()
   return item
  def shot(label):
   time.sleep(.35)
   w.capture_as_image().save(out/(key+'-'+label+'.png'))
  def size(width,height):
   assert ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(w.handle),0,10,10,width,height,4)
   time.sleep(.35)
   r=w.rectangle()
   return {'requested':[width,height],'actual':[r.width(),r.height()],'dpi':ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(w.handle))}
  pick(w,'All downloads',('Button',),True,25)
  w.set_focus()
  case['desktop']=size(1440,900)
  import shutil
  assert shutil.which('yt-dlp') is None, 'Recognition-only profile must not have an extractor'
  click('Add URL');ui.focus_native(w,'Links',('Edit',))
  ui.paste_media_link(w,db,download,case)
  ui.open_inline_media_review(w,db,download,case)
  wait(lambda:ui.element_visible(w,'yt-dlp',fragment=True) or ui.element_visible(w,'Retry inspection',('Button',)),'Recognition-only resolver status missing',20)
  case['visible_text']=[node.window_text() for node in w.descendants() if node.is_visible() and node.element_info.control_type in ('Text','Button','Heading')][-65:]
  assert any('بفرماییدشام' in label for label in case['visible_text']), case['visible_text']
  case['provider_metadata']='official public oEmbed title; no external extractor enabled'
  assert not ui.element_visible(w,'Download now',('Button',)) or not ui.element_visible(w,'Download now',('Button',)).is_enabled()
  assert not ui.read_shared_json(db)['items'] and not list(download.iterdir())
  case['admitted_jobs']=0
  case['output_files']=0
  shot('youtube-public-preview')
  case['status']='pass'
 except Exception as e:
  case.update(status='fail',error=str(e))
  if 'w' in locals():w.capture_as_image().save(out/(key+'-failure.png'))
  traceback.print_exc()
 finally:
  if proc.poll() is None:proc.terminate();proc.wait(timeout=12)
  (out/'acceptance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
 raw=os.environ.get('YWD_ACCEPT_CASES','v2:youtube;original:youtube')
 for item in raw.split(';'):
  mode,labels=item.split(':',1)
  features=labels.split(',')
  for feature in features:
   p=Path(scratch)/(mode+'-'+feature);p.mkdir();run(p,mode,feature)
assert all(c['status']=='pass' for c in report['cases'].values())