"""Packaged Windows keyboard/localization smoke through native UIA only.

The first P8 run proved the production executable does not expose a CDP debug
port on the hosted runner. Do not enable DevTools or modify product bytes.
Record actual window DPI and accessible control focus; source tests separately
check CSS direction and forced-colors. No higher-DPI or physical HC assertion.
"""
import argparse,ctypes,json,os,subprocess,tempfile,time
from pathlib import Path
from pywinauto import Desktop,mouse
from pywinauto.keyboard import send_keys
import win32api
from windows_design_v2_qa import click,pick,screen_mode,wait
from windows_portable_capture import NativeManifest,require_expected_receipt,write_json
from windows_premium_compact_queue import install_fixture
from windows_next_wikimedia_qa import element_visible,native_control,focus_native
from native_uia_retry import read_uia

def run(exe,out):
 if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Hosted Windows required')
 commit,sha=require_expected_receipt(exe,(None,None))
 out.mkdir(parents=True,exist_ok=True)
 report={'commit':commit,'portable_sha256':sha,'cases':{},'method':'Actual native UIA navigation and keys with no DevTools. Window DPI measured, original Persian conventional layout and V2 RTL inspected visually. Source renderer provides DOM direction and forced-color emulation separately.'}
 u=ctypes.windll.user32;prior=screen_mode(prefer_large=True)
 def focused(w):
  def scan():
   for c in w.descendants():
    try:
     if c.is_visible() and c.element_info.element.CurrentHasKeyboardFocus:
      box=c.rectangle();return {'name':c.window_text(),'type':c.element_info.control_type,'bounds':[box.left,box.top,box.right,box.bottom]}
    except Exception:continue
   return None
  return read_uia(scan)
 def entry(w,label):
  c=element_visible(w,label,('Edit',))
  if c is None or not c.is_enabled():return None
  try:return c if c.element_info.element.CurrentHasKeyboardFocus and u.GetForegroundWindow()==w.handle else None
  except Exception:return None
 def shortcut_entry(w,toolbar_label,entry_label,case,key):
  # Focusing the top-level HWND alone does not establish keyboard focus in
  # WebView2. An actual accessibility toolbar button must own keyboard focus
  # before sending Ctrl+N, without invoking or clicking it.
  assert element_visible(w,entry_label,('Edit',)) is None,'Modal already open before shortcut'
  button=focus_native(w,toolbar_label,('Button',))
  assert button.element_info.element.CurrentHasKeyboardFocus and u.GetForegroundWindow()==w.handle,'Toolbar control did not receive actual keyboard focus'
  box=button.rectangle()
  case['steps'].append({key+'-before-shortcut':{'name':button.window_text(),'type':button.element_info.control_type,'bounds':[box.left,box.top,box.right,box.bottom],'actual_native_focus':True,'foreground_verified':True}})
  # Prove SetFocus did not accidentally open the dialog; only actual keys may
  # initiate the next state transition.
  assert element_visible(w,entry_label,('Edit',)) is None,'Toolbar focus unexpectedly activated the modal'
  send_keys('^n',pause=.1)
  field=wait(lambda:entry(w,entry_label),f'Ctrl+N from focused {toolbar_label} did not focus native {entry_label} Edit',12)
  case['steps'].append({key+'-entry':focused(w)})
  return field
 try:
  for design in ('original','v2'):
   case=report['cases'][design]={'steps':[]}
   evidence=out/design;evidence.mkdir(exist_ok=True)
   man=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact packaged Windows keyboard UIA; no debugger')
   with tempfile.TemporaryDirectory(prefix='p8-locale-',ignore_cleanup_errors=True) as temp:
    profile=Path(temp);cfg,_=install_fixture(profile)
    (cfg/'interface-design').write_text(design+'\n',encoding='ascii')
    env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
    for k in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):env.pop(k,None)
    proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
    w=None
    try:
     desk=Desktop(backend='uia')
     w=wait(lambda:next((w for w in desk.windows(title='You Want Download') if w.is_visible() and w.element_info.process_id==proc.pid),None),'App window not found',35)
     pick(w,'All downloads',('Button',),True,25)
     assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,800,560,0x04)
     case['window_dpi']=u.GetDpiForWindow(ctypes.c_void_p(w.handle));case['scaling_percent']=round(case['window_dpi']/96*100)
     p=evidence/'en-compact-held-status.png';im=w.capture_as_image().convert('RGB');assert not all(a==b for a,b in im.getextrema());im.save(p)
     man.add_window(p,w,design+' compact held status before keyboard shortcut','classic','en')
     field=shortcut_entry(w,'Add URL','Links',case,'en')
     assert field.iface_value.CurrentValue=='','Unexpected prefilled input'
     allowed={'Links','Close Add links','Cancel','Continue'}
     # The standard blank modal exposes three available controls (or the
     # disabled Continue is skipped). Require named focus on an actual modal
     # control through the Tab and backwards traversal, never background nav.
     for i in range(3):
      send_keys('{TAB}',pause=.12)
      f=wait(lambda:focused(w),'No native focused control after Tab',6)
      assert f['name'] in allowed, f
      case['steps'].append({'tab':f})
     send_keys('+{TAB}',pause=.1)
     f=wait(lambda:focused(w),'No focus after Shift+Tab',6);assert f['name'] in allowed,f
     case['steps'].append({'shift-tab':f})
     send_keys('{ESC}',pause=.1)
     wait(lambda:element_visible(w,'Links',('Edit',)) is None,'Escape did not close Add links',8)
     assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,0x04)
     click(w,'Settings',('Button',),True,8);click(w,'General',('TabItem','Button'),True,8)
     if design=='v2':
      click(w,'App language',('ComboBox','Button'),True,8);click(w,'فارسی',('ListItem','Text'),True,8)
     else:
      lang=native_control(w,'فارسی',('RadioButton','Text'),12);lang.click_input()
     # Observe actual translated navigation and use its accessibility name.
     pick(w,'همهٔ دانلودها',('Button',),True,15)
     click(w,'همهٔ دانلودها',('Button',),True,8)
     time.sleep(.5)
     possible=element_visible(w,'ذخیره و خروج',('Button',)) or element_visible(w,'Save and leave',('Button',))
     if possible:possible.click_input();time.sleep(.4)
     assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,800,560,0x04)
     p=evidence/'fa-compact-held-status.png';im=w.capture_as_image().convert('RGB');assert not all(a==b for a,b in im.getextrema());im.save(p)
     man.add_window(p,w,design+' Persian compact held status prior to keyboard','classic','fa')
     field=shortcut_entry(w,'افزودن لینک','پیوندها',case,'fa')
     r=w.rectangle();f=field.rectangle();assert r.left<=f.left<f.right<=r.right and r.top<=f.top<f.bottom<=r.bottom,(r,f)
     p=evidence/'persian-compact-add-links-focus.png';im=w.capture_as_image().convert('RGB');assert not all(a==b for a,b in im.getextrema());im.save(p)
     man.add_window(p,w,design+' Persian Add links keyboard focus','classic','fa')
     send_keys('{ESC}',pause=.1);wait(lambda:element_visible(w,'پیوندها',('Edit',)) is None,'Persian Escape failed',8)
     assert len(json.loads((cfg/'downloads.json').read_text(encoding='utf-8-sig'))['items'])==6,'Opening and canceling altered held library'
     case['status']='pass';write_json(out/'run-notes.json',report)
    except Exception as e:
     case['status']='failed';case['error']=str(e)
     if w is not None:
      try:
       p=evidence/'failure-visible-state.png';w.capture_as_image().convert('RGB').save(p);man.add_window(p,w,design+' failure state','classic','en')
      except Exception:pass
     raise
    finally:
     if proc.poll() is None:proc.terminate();proc.wait(timeout=12)
     man.flush()
 finally:
  if prior:win32api.ChangeDisplaySettings(prior,0)
  write_json(out/'run-notes.json',report)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('exe',type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();run(a.exe.resolve(),a.out.resolve())
