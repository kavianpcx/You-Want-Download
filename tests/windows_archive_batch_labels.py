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
ui.PAGE='https://archive.org/details/Gemini4'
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
  search=ui.native_control(w,'Search collection',('Edit',),25)
  assert not ui.read_shared_json(db)['items'] and not list(download.iterdir())
  for name in ('712-AAB.mp3','407-AAB.mp3'):
   search.click_input()
   send_keys('^a{BACKSPACE}'+name,pause=.08)
   choose=ui.native_control(w,'Select '+name,('CheckBox',),12)
   choose.click_input()
   assert choose.get_toggle_state()==1
  shot('filtered-selection')
  click('Review selected items')
  def confirm_ready():
   return next((n for n in w.descendants(control_type='Button') if n.is_visible() and n.is_enabled() and ('Download 2' in n.window_text() or 'Download both' in n.window_text())),None)
  confirm=wait(confirm_ready,'Two selected archive files did not become one explicit batch action',35)
  case['confirmation_action']=confirm.window_text()
  edit=ui.focus_native(w,'Edit 2 audio files',('Button',))
  case['edit_label']=edit.window_text()
  shot('audio-files-label')
  send_keys('{ENTER}',pause=.12)
  wait(lambda:ui.element_visible(w,'Edit output for 2 audio files',('Text','Heading','Group')), 'Bulk inspector used wrong media terminology',12)
  shot('audio-files-inspector')
  back=ui.focus_native(w,'Back',('Button',))
  send_keys('{ENTER}',pause=.12)
  confirm=wait(confirm_ready,'Batch scope or selected count changed after keyboard Edit and Back',15)
  assert not ui.read_shared_json(db)['items'] and not list(download.iterdir())
  case['jobs_before_confirmation']=0
  confirm.click_input()
  def completed():
   rows=ui.read_shared_json(db)['items']
   assert len(rows)<=2, rows
   if any(r['status']=='error' for r in rows):
    raise RuntimeError([r.get('error') for r in rows])
   return rows if len(rows)==2 and all(r['status']=='completed' for r in rows) else None
  rows=wait(completed,'Two selected publisher files did not complete',120)
  expected={'712-AAB.mp3':(24754680,'a750144039381418bc7950f2287206001cc1a448'),
            '407-AAB.mp3':(29454848,'382d76d565e4056cb2538e7a4d7c8ede1b251acc')}
  case['outputs']={}
  for row in rows:
   name=row['url'].split('/')[-1]
   assert row['url']=='https://archive.org/download/Gemini4/'+name
   file=Path(row['target'])
   assert file.is_file() and file.is_relative_to(download) and file.suffix.lower()=='.mp3'
   data=file.read_bytes()
   size,publisher=expected[name]
   assert (len(data),hashlib.sha1(data).hexdigest())==(size,publisher), name
   case['outputs'][name]={'name':file.name,'id':row['id'],'bytes':size,'publisher_sha1':publisher,'sha256':hashlib.sha256(data).hexdigest()}
  assert set(case['outputs'])==set(expected)
  assert len({r['id'] for r in rows})==2 and len({r['target'] for r in rows})==2
  assert len([p for p in download.rglob('*') if p.is_file()])==2
  shot('exact-two-completed')
  case['status']='pass'
 except Exception as e:
  case.update(status='fail',error=str(e))
  if 'w' in locals():w.capture_as_image().save(out/(key+'-failure.png'))
  traceback.print_exc()
 finally:
  if proc.poll() is None:proc.terminate();proc.wait(timeout=12)
  (out/'acceptance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
 raw=os.environ.get('YWD_ACCEPT_CASES','v2:collection;original:collection')
 for item in raw.split(';'):
  mode,labels=item.split(':',1)
  features=labels.split(',')
  for feature in features:
   p=Path(scratch)/(mode+'-'+feature);p.mkdir();run(p,mode,feature)
assert all(c['status']=='pass' for c in report['cases'].values())