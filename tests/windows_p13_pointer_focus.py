"""Exact production binary; native UIA and actual pointer/Tab, no DevTools."""
import argparse,ctypes,json,os,subprocess,tempfile,time
from pathlib import Path
from pywinauto import Desktop,mouse
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import screen_mode,pick,wait
from windows_next_wikimedia_qa import seed,element_visible,focus_native
from windows_portable_capture import NativeManifest,require_expected_receipt,write_json
from windows_next_mediajobs_qa import read_shared_json
import win32api

def run(exe,out):
 assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
 commit,digest=require_expected_receipt(exe,(None,None))
 out.mkdir(parents=True,exist_ok=True)
 report={'source_commit':commit,'portable_sha256':digest,'cases':{},'method':'Actual physical native pointer and keyboard focus; true editable key readback; actual screenshots before typing. No DOM/DevTools.'}
 u=ctypes.windll.user32;prior=screen_mode(prefer_large=True);failed=False
 try:
  with tempfile.TemporaryDirectory(prefix='p13-native-focus-',ignore_cleanup_errors=True) as outer:
   for design in ('original','v2'):
    for width,height in ((800,560),(1440,900)):
     key=f'{design}-{width}x{height}';case=report['cases'][key]={'status':'running'}
     profile=Path(outer)/key;profile.mkdir()
     cfg,db,destination=seed(profile,design)
     evidence=out/key;evidence.mkdir();manifest=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact P13 native pointer versus Tab')
     env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
     for k in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):env.pop(k,None)
     proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT);w=None
     try:
      w=wait(lambda:next((x for x in Desktop(backend='uia').windows(title='You Want Download') if x.is_visible() and x.element_info.process_id==proc.pid),None),'Native app window absent',35)
      pick(w,'All downloads',('Button',),True,25)
      assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,width,height,0x04)
      wait(lambda:abs(w.rectangle().width()-width)<=2 and abs(w.rectangle().height()-height)<=2,'Native size did not settle',8)
      def shot(name):
       path=evidence/(name+'.png');im=w.capture_as_image().convert('RGB');assert not all(a==b for a,b in im.getextrema()),'Blank capture';im.save(path);manifest.add_window(path,w,key+' '+name,'classic','en')
      button=focus_native(w,'Add URL',('Button',),15)
      assert button.element_info.element.CurrentHasKeyboardFocus
      send_keys('{ENTER}',pause=.12)
      field=wait(lambda:element_visible(w,'Links',('Edit',)),'Add URL editor not exposed',12)
      # Move real keyboard focus to Close and then Tab to the editor.
      focus_native(w,'Close Add links',('Button',))
      send_keys('{TAB}',pause=.12)
      def ax_edit():
       c=element_visible(w,'Links',('Edit',))
       return c if c is not None and c.element_info.element.CurrentHasKeyboardFocus else None
      field=wait(ax_edit,'Actual Tab did not focus exact Links Edit',8)
      assert field.iface_value.CurrentValue==''
      r=field.rectangle();bounds=[r.left,r.top,r.right,r.bottom];point=((r.left+r.right)//2,(r.top+r.bottom)//2)
      case['tab']={'bounds':bounds,'native_focused_leaf':True,'value':''};shot('01-tab-focus')
      send_keys('+{TAB}',pause=.12)
      wait(lambda:(x:=element_visible(w,'Close Add links',('Button',))) and x.element_info.element.CurrentHasKeyboardFocus,'Shift+Tab did not return to exact close',8)
      def point_edit():
       try:
        hit=Desktop(backend='uia').from_point(*point)
        for _ in range(8):
         if hit is None:break
         if hit.element_info.control_type=='Edit' and hit.window_text()=='Links':return hit
         hit=hit.parent()
       except Exception:pass
       return None
      hit=wait(point_edit,'Physical point is not exact Links Edit',8)
      assert hit.iface_value.CurrentValue==''
      mouse.click(coords=point);time.sleep(.30)
      # Capture the actual pointer state before typing can affect focus-visible.
      shot('02-pointer-focus')
      fg=u.GetForegroundWindow()
      case['pointer']={'hit_before':'Links/Edit','point':point,'cursor':list(win32api.GetCursorPos()),'foreground_hwnd':int(fg),'app_hwnd':int(w.handle),'screenshot':'02-pointer-focus.png'}
      # Reacquire from actual screen location, not root descendant tree that
      # briefly disappears on some hosted WebView2 pointer transitions.
      def current_edit():
       return point_edit() or element_visible(w,'Links',('Edit',))
      live=wait(current_edit,'Exact editable control unavailable after actual pointer',10)
      actual=live.rectangle();assert [actual.left,actual.top,actual.right,actual.bottom]==bounds,('Pointer geometry moved',bounds,str(actual))
      case['pointer']['uia_focus_leaf']=bool(live.element_info.element.CurrentHasKeyboardFocus)
      assert live.iface_value.CurrentValue==''
      send_keys('x',pause=.12)
      def exact_value(want):
       c=current_edit()
       try:return c is not None and c.iface_value.CurrentValue==want
       except Exception:return False
      wait(lambda:exact_value('x'),'Physical pointer failed real key readback in exact Links Edit',8)
      send_keys('^a{BACKSPACE}',pause=.12);wait(lambda:exact_value(''),'Physical Edit failed to restore blank',8)
      case['pointer'].update(actual_key_readback='x',restored_empty=True)
      assert read_shared_json(db)['items']==[] and not list(destination.iterdir())
      case.update(status='pass',zero_jobs=True)
     except Exception as e:
      failed=True;case.update(status='failed',error=repr(e))
      if w:
       try:shot('failure-visible-state')
       except Exception:pass
     finally:
      if proc.poll() is None:proc.terminate();proc.wait(timeout=15)
      manifest.flush();write_json(out/'run-notes.json',report)
 finally:
  if prior:win32api.ChangeDisplaySettings(prior,0)
  write_json(out/'run-notes.json',report)
 if failed:raise AssertionError('One or more exact native pointer cases failed; see retained case receipts')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('exe',type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();run(a.exe.resolve(strict=True),a.out.resolve())
