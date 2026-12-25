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
ui.PAGE='https://youtu.be/00000000000'
exe=next(Path('candidate-distribution').glob('*Portable.exe')).resolve()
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
  case['compact']=size(800,560)
  def open_palette():
   click('Search or paste a link (Ctrl+K)',('Button',))
   # The palette screenshot shows the active text caret and outline. Let actual
   # keyboard entry and clipboard readback establish focus without UIA metadata.
   time.sleep(.4)
  def type_and_copy(value):
   send_keys('^a'+value,pause=.10,with_spaces=True)
   send_keys('^a^c',pause=.10)
   import win32clipboard
   def copied():
    win32clipboard.OpenClipboard()
    try:return win32clipboard.GetClipboardData()
    finally:win32clipboard.CloseClipboard()
   assert wait(lambda:copied()==value,'Actual typed text not copied',4)
   return value
  open_palette()
  case['keyboard_query']=type_and_copy('Mini Modx')
  send_keys('{END}{BACKSPACE}e',pause=.12)
  send_keys('^a^c')
  import win32clipboard
  win32clipboard.OpenClipboard()
  try:assert win32clipboard.GetClipboardData()=='Mini Mode'
  finally:win32clipboard.CloseClipboard()
  shot('edited-query')
  send_keys('{ENTER}',pause=.15)
  restore=ui.native_control(w,'Restore main window',('Button',),12)
  shot('mini-keyboard')
  restore.click_input()
  ui.native_control(w,'Search or paste a link (Ctrl+K)')
  open_palette()
  r=w.rectangle();mouse.click(coords=(r.left+int(r.width()*.3),r.top+int(r.height()*.28)))
  case['pointer_query']=type_and_copy('Mini Mode')
  choices=[c for c in w.descendants() if c.is_visible() and c.window_text()=='Mini Mode' and c.element_info.control_type not in ('Edit','ComboBox') and c.rectangle().width()>0]
  shot('pointer-query')
  if choices:
   choices[-1].click_input()
  else:
   r=w.rectangle();mouse.click(coords=(r.left+int(r.width()*.28),r.top+int(r.height()*.36)))
  restore=ui.native_control(w,'Restore main window',('Button',),12)
  shot('mini-pointer')
  restore.click_input();ui.native_control(w,'Search or paste a link (Ctrl+K)')
  shot('restored')
  case['status']='pass'
 except Exception as e:
  case.update(status='fail',error=str(e))
  if 'w' in locals():w.capture_as_image().save(out/(key+'-failure.png'))
  traceback.print_exc()
 finally:
  if proc.poll() is None:proc.terminate();proc.wait(timeout=12)
  (out/'acceptance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
 raw=os.environ.get('YWD_ACCEPT_CASES','v2:palette')
 for item in raw.split(';'):
  mode,labels=item.split(':',1)
  features=labels.split(',')
  for feature in features:
   p=Path(scratch)/(mode+'-'+feature);p.mkdir();run(p,mode,feature)
assert all(c['status']=='pass' for c in report['cases'].values())
