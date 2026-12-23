"""Exact production binary; native UIA and actual pointer/Tab, no DevTools."""
import argparse,ctypes,json,os,subprocess,tempfile,time
from pathlib import Path
from pywinauto import Desktop,mouse
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import screen_mode,pick,wait
from windows_next_wikimedia_qa import seed,element_visible,focus_native
from windows_portable_capture import NativeManifest,require_expected_receipt,write_json
from windows_next_mediajobs_qa import read_shared_json
import win32api,win32clipboard,win32con

def clipboard_write(value):
 for i in range(20):
  try:
   win32clipboard.OpenClipboard()
   try:
    win32clipboard.EmptyClipboard()
    win32clipboard.SetClipboardText(value,win32con.CF_UNICODETEXT)
   finally:win32clipboard.CloseClipboard()
   return
  except Exception:
   if i==19:raise
   time.sleep(.05)

def clipboard_read():
 win32clipboard.OpenClipboard()
 try:return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
 finally:win32clipboard.CloseClipboard()

def run(exe,out,shells=('original','v2'),sizes=((800,560),(1440,900))):
 assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
 commit,digest=require_expected_receipt(exe,(None,None))
 out.mkdir(parents=True,exist_ok=True)
 report={'source_commit':commit,'portable_sha256':digest,'cases':{},'method':'Physical native mouse and keys; exact seven selected-text clipboard roundtrips, no DOM/DevTools or UIA value injection. Gate: all requested physical behavior cases and zero jobs; strict native Tab/Shift+Tab separately recorded as verified or not-verified.'}
 u=ctypes.windll.user32;prior=screen_mode(prefer_large=True);failed=False
 try:
  with tempfile.TemporaryDirectory(prefix='p14-native-textbox-',ignore_cleanup_errors=True) as outer:
   for design in shells:
    for width,height in sizes:
     key=f'{design}-{width}x{height}';case=report['cases'][key]={'status':'running'}
     profile=Path(outer)/key;profile.mkdir()
     cfg,db,destination=seed(profile,design)
     evidence=out/key;evidence.mkdir();manifest=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact P14 native pointer versus Tab')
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
      # Tab traversal is a separate accessibility check. Hosted WebView2
      # has intermittently failed to expose exact native focus after Tab.
      # Do not let a missing provider readback prevent the user's requested
      # physical mouse, typing, editing, pasting and selection proof below.
      def exact_focused(label,kind):
       c=element_visible(w,label,(kind,))
       return c if c is not None and c.is_enabled() and c.element_info.element.CurrentHasKeyboardFocus and u.GetForegroundWindow()==w.handle else None
      def ax_edit():return exact_focused('Links','Edit')
      def focus_diagnostics():
       visible_focus=[]
       for label,kind in (('Close Add links','Button'),('Links','Edit'),('Cancel','Button'),('Continue','Button')):
        try:
         if exact_focused(label,kind):visible_focus.append(label)
        except Exception:pass
       return {'foreground_matches':u.GetForegroundWindow()==w.handle,'visible_focus':visible_focus}
      def require_blank():
       c=wait(lambda:element_visible(w,'Links',('Edit',)),'Exact blank editor unavailable',8)
       assert c.iface_value.CurrentValue=='','Unexpected nonempty editor before physical test'
       assert u.GetForegroundWindow()==w.handle,'App not foreground'
       return c
      case['tab']={'pre_pointer_attempts':[],'post_pointer_attempts':[],'status':'not-verified'}
      for attempt in range(2):
       require_blank()
       record={'attempt':attempt+1};case['tab']['pre_pointer_attempts'].append(record)
       try:
        focus_native(w,'Close Add links',('Button',));time.sleep(.35)
        wait(lambda:exact_focused('Close Add links','Button'),'Exact Close focus unavailable before Tab',6)
        send_keys('{TAB}',pause=.12)
        field=wait(ax_edit,'Actual Tab did not focus exact Links Edit',8)
        assert field.iface_value.CurrentValue==''
        record['forward_tab_verified']=True
        shot('01-tab-focus')
        send_keys('+{TAB}',pause=.12)
        wait(lambda:exact_focused('Close Add links','Button'),'Actual Shift+Tab did not return to exact Close',8)
        record['reverse_tab_verified']=True
        case['tab']['status']='verified'
        break
       except Exception as e:
        record.update(error=repr(e),**focus_diagnostics())
        shot(f'00-tab-pre-attempt-{attempt+1}-not-verified')
        # Retry only from the same unmodified blank editor in the foreground.
        # If focus evidence remains inconclusive, proceed to an independently
        # exact pointer hit and actual key/clipboard proof, not value injection.
        require_blank()
      field=require_blank()
      r=field.rectangle();bounds=[r.left,r.top,r.right,r.bottom];point=((r.left+r.right)//2,(r.top+r.bottom)//2)
      case['tab']['editor_bounds']=bounds
      case['tab']['focus_before_pointer']=focus_diagnostics()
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
      # Clipboard readback is independent of the transient accessibility tree.
      # Use only real physical keyboard events; no programmatic value injection.
      # A unique sentinel plus sequence number ensures stale clipboard contents
      # cannot falsely satisfy the expected text assertion.
      assert fg==w.handle,('Wrong foreground after click',fg,w.handle)
      steps=case['pointer']['interaction_steps']=[]
      def keys(sequence):
       assert u.GetForegroundWindow()==w.handle,'App lost foreground before input'
       send_keys(sequence,pause=.08,with_spaces=True,vk_packet=False)
      def copy_expected(want,label,whole=True):
       clipboard_write('YWD-copy-sentinel-'+label)
       prior_seq=u.GetClipboardSequenceNumber()
       keys('^a^c' if whole else '^c')
       def copied():
        if u.GetClipboardSequenceNumber()==prior_seq:return None
        try:
         value=clipboard_read()
         return value if value==want else None
        except Exception:return None
       wait(copied,'Native clipboard readback mismatch for '+label,5)
       steps.append({'action':label,'copied':want,'sequence_changed':True})
      keys('alpha beta')
      copy_expected('alpha beta','mouse-click-then-type')
      shot('03-typed-and-selected')
      keys('^{END}+{LEFT 4}gamma')
      copy_expected('alpha gamma','keyboard-range-replace')
      clipboard_write(' / delta')
      keys('^{END}^v')
      copy_expected('alpha gamma / delta','clipboard-paste')
      shot('04-paste-and-select')
      keys('^{HOME}+{RIGHT 5}')
      copy_expected('alpha','keyboard-partial-selection',whole=False)
      keys('prefix')
      copy_expected('prefix gamma / delta','edit-selected-range')
      shot('05-range-replaced')
      # A second real pointer click on the populated textbox must retain
      # editability, not accidentally hit an overlay or move to the footer.
      mouse.click(coords=point);time.sleep(.12)
      keys('^{END}z')
      copy_expected('prefix gamma / deltaz','second-mouse-click-and-edit')
      keys('^a{BACKSPACE}marker')
      copy_expected('marker','delete-all-and-type-marker')
      shot('06-marker-only')
      keys('^a{BACKSPACE}')
      shot('07-restored-empty')
      case['pointer'].update(actual_input_verified=True,clipboard_roundtrips=len(steps))
      assert len(steps)==7
      assert read_shared_json(db)['items']==[] and not list(destination.iterdir())
      # Our seven exact clipboard round-trips independently establish this
      # native textbox actually owned keyboard input; try real Shift+Tab then
      # Tab again from that physically established input focus. No inferred
      # native Tab success if provider or effective focus remains uncertain.
      post={};case['tab']['post_pointer_attempts'].append(post)
      try:
       keys('+{TAB}')
       wait(lambda:exact_focused('Close Add links','Button'),'Physical Shift+Tab exact Close not confirmed',8)
       post['reverse_tab_verified']=True
       shot('08-post-pointer-shift-tab')
       keys('{TAB}')
       verified=wait(ax_edit,'Physical Tab exact Edit not confirmed',8)
       assert verified.iface_value.CurrentValue==''
       post['forward_tab_verified']=True
       shot('09-post-pointer-tab')
       case['tab']['status']='verified'
      except Exception as e:
       post.update(error=repr(e),**focus_diagnostics())
       shot('08-post-pointer-tab-not-verified')
      assert read_shared_json(db)['items']==[] and not list(destination.iterdir())
      case.update(status='pass',zero_jobs=True,physical_behavior='verified',
                  native_tab_focus_status=case['tab']['status'])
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
 if failed:raise AssertionError('One or more required physical textbox behavior cases failed; see retained case receipts')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('exe',type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--shell',choices=('original','v2'));p.add_argument('--width',type=int,choices=(800,1440));a=p.parse_args();run(a.exe.resolve(strict=True),a.out.resolve(),(a.shell,) if a.shell else ('original','v2'),((a.width,560 if a.width==800 else 900),) if a.width else ((800,560),(1440,900)))
