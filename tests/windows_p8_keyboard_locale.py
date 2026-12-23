"""Packaged Windows keyboard/localization smoke; read-only WebView observer.
Real UIA clicks and key input, real window DPI. Never simulates higher native scaling.
"""
import argparse,ctypes,json,os,subprocess,tempfile,time
from pathlib import Path
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
import win32api
from windows_design_v2_qa import click,pick,screen_mode,wait
from windows_portable_capture import NativeManifest,WebViewObserver,require_expected_receipt,write_json
from windows_premium_compact_queue import install_fixture
from native_uia_retry import read_uia

def run(exe,out):
 if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Hosted Windows required')
 commit,sha=require_expected_receipt(exe,(None,None))
 out.mkdir(parents=True,exist_ok=True)
 report={'commit':commit,'portable_sha256':sha,'cases':{},'method':'Actual native UIA navigation and keys. Read-only WebView DOM samples, not CSS scaling. Existing Original language layout is LTR; V2 Persian is RTL.'}
 u=ctypes.windll.user32;prior=screen_mode(prefer_large=True)
 def state(obs):
  return obs.observe(lambda ctx,p:p.evaluate("""()=>{const d=document.querySelector('#add-dialog'),e=document.activeElement,t=document.querySelector('#add-url'),a=d?.getBoundingClientRect();return {lang:document.documentElement.lang,dir:document.documentElement.dir,dpr:devicePixelRatio,viewport:[innerWidth,innerHeight],dialog:!!d?.open,focus:{id:e?.id,name:e?.getAttribute('aria-label')||e?.textContent?.trim().slice(0,100)||''},textarea:t?{dir:t.dir,label:t.getAttribute('aria-label'),value:t.value}:null,bounds:a?[a.left,a.top,a.right,a.bottom]:null,focusWithin:d?.contains(e),forcedColors:matchMedia('(forced-colors: active)').matches}}"""))
 try:
  for design in ('original','v2'):
   case=report['cases'][design]={'steps':[]}
   evidence=out/design;evidence.mkdir(exist_ok=True)
   man=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact packaged Windows keyboard UIA; read-only WebView observation')
   with tempfile.TemporaryDirectory(prefix='p8-locale-',ignore_cleanup_errors=True) as temp:
    profile=Path(temp);cfg,_=install_fixture(profile)
    (cfg/'interface-design').write_text(design+'\n',encoding='ascii')
    observer=WebViewObserver()
    env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'),**observer.env())
    proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
    try:
     desk=Desktop(backend='uia')
     w=wait(lambda:next((w for w in desk.windows(title='You Want Download') if w.is_visible() and w.element_info.process_id==proc.pid),None),'App window not found',35)
     pick(w,'All downloads',('Button',),True,25)
     assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,800,560,0x04)
     case['window_dpi']=u.GetDpiForWindow(ctypes.c_void_p(w.handle))
     case['native_scaling_percent']=round(case['window_dpi']/96*100)
     # Open via keyboard; no command URL to avoid any transfer.
     w.set_focus();send_keys('^n',pause=.1)
     s=wait(lambda:(v if (v:=state(observer))['dialog'] and v['focus']['id']=='add-url' else None),'Ctrl+N did not focus the native Add links textarea',12)
     case['steps'].append({'en-entry':s})
     assert s['textarea']['dir']=='ltr' and s['focusWithin']
     # Real Tab traversal must not escape the modal, even at minimum window.
     for i in range(4):
      send_keys('{TAB}',pause=.12);s=state(observer);case['steps'].append({'tab':s['focus']});assert s['focusWithin'],s
     send_keys('+{TAB}',pause=.1);assert state(observer)['focusWithin']
     # Escape must close and not create jobs.
     send_keys('{ESC}',pause=.1);wait(lambda:not state(observer)['dialog'],'Escape did not close Add links',8)
     assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,0x04)
     click(w,'Settings',('Button',),True,8);click(w,'General',('TabItem','Button'),True,8)
     if design=='v2':
      click(w,'App language',('ComboBox','Button'),True,8);click(w,'فارسی',('ListItem','Text'),True,8)
     else:
      lang=wait(lambda:next((c for c in w.descendants() if c.element_info.control_type=='RadioButton' and c.window_text()=='فارسی'),None),'Original Persian radio absent',8)
      try:lang.iface_scroll_item.ScrollIntoView()
      except Exception:pass
      lang.click_input()
     s=wait(lambda:(v if (v:=state(observer))['lang']=='fa' else None),'Persian preference did not apply',12)
     assert s['dir']==('rtl' if design=='v2' else 'ltr'),s
     # Navigate back via actual localized destination; Original may require
     # an explicit save/discard prompt. Read actual UI state and choose Save.
     click(w,'همهٔ دانلودها',('Button',),True,12)
     time.sleep(.3)
     possible=read_uia(lambda:[c for c in w.descendants() if c.element_info.control_type=='Button' and c.is_visible() and c.is_enabled() and c.window_text() in ('ذخیره و خروج','ذخیره و ادامه','ذخیره و ترک','Save and leave')])
     if possible:possible[0].click_input()
     # Use the visible Add URL localized button if Ctrl+N is not routed while focus is in preferences.
     assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,800,560,0x04)
     w.set_focus();send_keys('^n',pause=.1)
     s=wait(lambda:(v if (v:=state(observer))['lang']=='fa' and v['dialog'] and v['focus']['id']=='add-url' else None),'Persian native Add links did not open',12)
     assert s['focusWithin'] and s['textarea']['dir']=='ltr' and s['bounds'][0]>=-1 and s['bounds'][2]<=s['viewport'][0]+1,s
     p=evidence/'persian-compact-add-links-focus.png';im=w.capture_as_image().convert('RGB');assert not all(a==b for a,b in im.getextrema());im.save(p)
     man.add_window(p,w,design+' Persian Add links keyboard focus','classic','fa',css=s)
     case['steps'].append({'fa-entry':s})
     send_keys('{ESC}',pause=.1);wait(lambda:not state(observer)['dialog'],'Persian Escape failed',8)
     assert len(json.loads((cfg/'downloads.json').read_text(encoding='utf-8-sig'))['items'])==6,'Opening and canceling altered held library'
     case['status']='pass';write_json(out/'run-notes.json',report)
    finally:
     if proc.poll() is None:proc.terminate();proc.wait(timeout=12)
     man.flush()
 finally:
  if prior:win32api.ChangeDisplaySettings(prior,0)
  write_json(out/'run-notes.json',report)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('exe',type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();run(a.exe.resolve(),a.out.resolve())
