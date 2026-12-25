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
  if feature=='draft':
   case['compact']=size(800,560)
   click('Add URL');ui.focus_native(w,'Links',('Edit',));ui.paste_media_link(w,db,download,case)
   ui.open_inline_media_review(w,db,download,case)
   click('Review setup');shot('popover')
   back=ui.focus_native(w,'Back to link')
   send_keys('{ENTER}',pause=.15)
   ui.native_control(w,'Review setup')
   assert not ui.element_visible(w,'Back to link',('Button',))
   click('Edit link')
   field=ui.focus_native(w,'Links',('Edit',))
   assert field.iface_value.CurrentValue.strip()==ui.PAGE
   assert not ui.read_shared_json(db)['items'] and not list(download.iterdir())
   shot('draft')
  elif feature=='settings':
   click('Settings');shot('current')
   click('Appearance')
   themes={}
   for theme in ('Cinema','Light','Pink','Matrix','Pure Black','Classic'):
    try:
     radio=pick(w,theme,('RadioButton',),True,8);radio.click_input()
     time.sleep(.35)
     try:click('Keep',('Button',))
     except AssertionError:
      # Original applies some settings through its general Save action.
      click('Save settings',('Button',))
     shot(theme.lower().replace(' ','-'));themes[theme]='clicked and captured'
    except Exception as e:
     themes[theme]='unverified '+str(e)
   case['themes']=themes
   assert all(v=='clicked and captured' for v in themes.values()),themes
  elif feature=='browser':
   click('Settings');click('General')
   click('Set up in browser')
   ui.native_control(w,'Close browser setup',('Button',),12)
   shot('integration')
  elif feature=='rtl':
   click('Settings')
   if mode=='v2':
    click('General')
    click('App language',('ComboBox',))
    click('فارسی',('ListItem','Text'))
   else:
    click('Appearance')
    click('فارسی',('RadioButton',))
    click('ذخیرهٔ تنظیمات',('Button',))
   click('همهٔ دانلودها',('Button',))
   case['compact']=size(800,560)
   click('افزودن لینک',('Button',))
   field=ui.focus_native(w,'پیوندها',('Edit',))
   ui.clipboard(w,'https://example.invalid/fixture.zip')
   send_keys('^v',pause=.10)
   assert field.iface_value.CurrentValue.strip()=='https://example.invalid/fixture.zip'
   shot('rtl-compact-draft')
   send_keys('{ESC}')
   assert not ui.read_shared_json(db)['items'] and not list(download.iterdir())
  elif feature=='palette':
   click('Search or paste a link (Ctrl+K)',('Button',))
   field=wait(lambda:next((c for c in w.descendants(control_type='Edit') if c.is_visible() and c.element_info.element.CurrentHasKeyboardFocus),None),'Palette input not focused',8)
   send_keys('settings',pause=.14);assert 'settings' in field.iface_value.CurrentValue.lower()
   shot('query');send_keys('{ESC}')
  elif feature=='queue':
   click('Queues');click('Open queue: '+QUEUE)
   before=ui.read_shared_json(db)['queues'][0]['weeklySchedule']
   field=wait(lambda:find_clock(w,'start'),'Missing queue start field',10)
   field.set_focus();send_keys('^a22:07',pause=.12)
   wait(lambda:clock_value(find_clock(w,'start'))=='22:07','Queue draft did not change',8)
   assert ui.read_shared_json(db)['queues'][0]['weeklySchedule']==before
   shot('draft')
   click('Save schedule')
   wait(lambda:ui.read_shared_json(db)['queues'][0]['weeklySchedule']['localTime']=='22:07','Schedule missing on disk',12)
   proc.terminate();proc.wait(timeout=12)
   proc=subprocess.Popen([str(exe)],cwd=profile,env=env)
   w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'No restarted app',35)
   size(1440,900)
   click('Queues');click('Open queue: '+QUEUE)
   wait(lambda:find_clock(w,'start') and clock_value(find_clock(w,'start'))=='22:07','Restarted schedule missing',10)
   shot('saved-restart')
  elif feature=='rules':
   click('Collections',('Button',));click('Smart rules',('Button',));click('New rule',('Button',))
   for name,value in [('Name','Archive ZIP files'),('File extensions (comma separated)','zip'),('Destination',str(download))]:
    item=ui.focus_native(w,name,('Edit',));ui.clipboard(w,value);send_keys('^a^v',pause=.12)
    assert item.iface_value.CurrentValue==value
   click('Save rule')
   rules=cfg/'collections.json'
   wait(lambda:rules.exists() and any(r['name']=='Archive ZIP files' for r in ui.read_shared_json(rules)['smartRules']),'Native rule not persisted',12)
   proc.terminate();proc.wait(timeout=12)
   proc=subprocess.Popen([str(exe)],cwd=profile,env=env)
   w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'No restarted app',35)
   click('Collections',('Button',));click('Smart rules',('Button',))
   wait(lambda:ui.element_visible(w,'Archive ZIP files',fragment=True),'Rule missing after restart',10)
   shot('saved-restart')
  elif feature=='mini':
   if mode=='v2':
    click('Search or paste a link (Ctrl+K)',('Button',));ui.focus_native(w,'Search or paste a link',('Edit',));send_keys('Mini Mode',pause=.12)
    send_keys('{ENTER}',pause=.12)
   else:
    click('Tools');click('Mini Mode')
   click_restore=ui.native_control(w,'Restore main window',('Button',),10)
   shot('opened');click_restore.click_input()
   wait(lambda:ui.element_visible(w,'All downloads',('Button','Heading')),'Main window not restored',10)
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
 raw=os.environ.get('YWD_ACCEPT_CASES','v2:palette,mini,queue')
 for item in raw.split(';'):
  mode,labels=item.split(':',1)
  features=labels.split(',')
  for feature in features:
   p=Path(scratch)/(mode+'-'+feature);p.mkdir();run(p,mode,feature)
assert all(c['status']=='pass' for c in report['cases'].values())
