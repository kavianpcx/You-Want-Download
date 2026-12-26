"""Exact Windows package: real public-domain NASA spoken audio from Internet Archive."""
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
ui.PAGE='https://archive.org/details/Gemini4/712-AAB.mp3'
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
  action=wait(lambda:ui.element_visible(w,'Download now',('Button',)), 'Archive MP3 never reached native confirmation',30)
  case['visible_text']=[n.window_text() for n in w.descendants() if n.is_visible() and n.element_info.control_type in ('Text','Button','Heading','RadioButton')][-75:]
  assert any('MP3' in label.upper() for label in case['visible_text']), case['visible_text']
  assert not ui.read_shared_json(db)['items'] and not list(download.iterdir())
  shot('archive-mp3-before-confirmation')
  action.click_input()
  def completed():
   rows=ui.read_shared_json(db)['items']
   assert len(rows)<=1
   if rows and rows[0]['status']=='error':
    raise RuntimeError(rows[0].get('error'))
   return rows[0] if rows and rows[0]['status']=='completed' else None
  row=wait(completed,'Archive MP3 was not completed',100)
  file=Path(row['target'])
  assert file.parent.resolve()==download.resolve() and file.suffix.lower()=='.mp3'
  data=file.read_bytes()
  assert row['url']=='https://archive.org/download/Gemini4/712-AAB.mp3' and len(data)==24754680
  publisher_hash='a750144039381418bc7950f2287206001cc1a448'
  assert hashlib.sha1(data).hexdigest()==publisher_hash
  assert len([p for p in download.iterdir() if p.is_file()])==1
  case.update(job_id=row['id'],actual_bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),publisher_sha1=publisher_hash,admitted_jobs=1)
  shot('archive-mp3-completed')
  case['status']='pass'
 except Exception as e:
  case.update(status='fail',error=str(e))
  if 'w' in locals():w.capture_as_image().save(out/(key+'-failure.png'))
  traceback.print_exc()
 finally:
  if proc.poll() is None:proc.terminate();proc.wait(timeout=12)
  (out/'acceptance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
 raw=os.environ.get('YWD_ACCEPT_CASES','v2:archive;original:archive')
 for item in raw.split(';'):
  mode,labels=item.split(':',1)
  features=labels.split(',')
  for feature in features:
   p=Path(scratch)/(mode+'-'+feature);p.mkdir();run(p,mode,feature)
assert all(c['status']=='pass' for c in report['cases'].values())