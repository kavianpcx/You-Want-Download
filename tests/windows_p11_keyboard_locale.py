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
from pywinauto.uia_defines import IUIA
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
 def resize_compact_and_settle(w,names,case,key):
  # SetWindowPos returns before WebView applies the resize. Wait for actual
  # row action geometry inside the compact viewport, stable over two
  # consecutive observations, instead of capturing stale wide-layout pixels.
  start=time.monotonic()
  assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,800,560,0x04)
  previous=None
  def settled():
   nonlocal previous
   bounds=w.rectangle()
   actions=[]
   for control in read_uia(lambda:w.descendants()):
    if control.element_info.control_type!='Button' or not control.is_visible():continue
    label=control.window_text()
    if not any(n in label for n in names):continue
    if not (label.startswith('More actions for') or label.startswith('عملیات بیشتر برای')):continue
    r=control.rectangle()
    if r.bottom<=bounds.top or r.top>=bounds.bottom:continue
    if not (bounds.left<=r.left<r.right<=bounds.right):
     previous=None;return None
    actions.append((label,r.left,r.top,r.right,r.bottom))
   snapshot=sorted(actions)
   stable=bool(snapshot) and snapshot==previous
   previous=snapshot
   return snapshot if stable else None
  actions=wait(settled,'Compact layout row action geometry did not settle inside viewport',10)
  case['steps'].append({key+'-compact-resize':{'elapsed_ms':round((time.monotonic()-start)*1000),'row_action_bounds':actions,'viewport':[w.rectangle().left,w.rectangle().top,w.rectangle().right,w.rectangle().bottom]}})
 def focused(w):
  # UIA reports both the WebView host Pane and its keyboard-focused
  # descendant as CurrentHasKeyboardFocus. Prefer the actual COM focused
  # element. If it is only a provider ancestor, accept only an independently
  # confirmed unique focused, enabled Button/Edit leaf in the app.
  fg=u.GetForegroundWindow()
  if fg!=w.handle and not (fg and (u.GetAncestor(fg,2)==w.handle or u.GetAncestor(fg,3)==w.handle)):return None
  def scan():
   raw=IUIA().iuia.GetFocusedElement()
   if raw is None:return None
   type_id=int(raw.CurrentControlType)
   r=raw.CurrentBoundingRectangle
   direct={'name':raw.CurrentName,'type':{50000:'Button',50004:'Edit',50033:'Pane'}.get(type_id,str(type_id)),
           'bounds':[r.left,r.top,r.right,r.bottom]}
   leaves=[]
   for c in w.descendants():
    try:
     k=c.element_info.control_type
     if k not in ('Button','Edit') or not c.is_visible() or not c.is_enabled():continue
     if not c.element_info.element.CurrentHasKeyboardFocus:continue
     box=c.rectangle()
     leaves.append({'name':c.window_text(),'type':k,'bounds':[box.left,box.top,box.right,box.bottom]})
    except Exception:continue
   if len(leaves)!=1:return {'name':None,'type':'Ambiguous','direct':direct,'leaves':leaves}
   leaf=leaves[0]
   if type_id in (50000,50004):
    # The focused COM leaf must agree with the focused descendant.
    if any(direct[k]!=leaf[k] for k in ('name','type','bounds')):
     return {'name':None,'type':'Ambiguous','direct':direct,'leaves':leaves}
    method='GetFocusedElement + CurrentHasKeyboardFocus'
   elif type_id in (50025,50026,50030,50032,50033):
    # Group, Window, Pane or Document can report focus for WebView2.
    # Require that the focused leaf is actually contained in its bounds.
    l,t,r,b=leaf['bounds'];L,T,R,B=direct['bounds']
    if not (L<=l<r<=R and T<=t<b<=B):
     return {'name':None,'type':'Ambiguous','direct':direct,'leaves':leaves}
    method='Unique focused native leaf inside focused UIA ancestor'
   else:return {'name':None,'type':'Unsupported','direct':direct,'leaves':leaves}
   return dict(leaf,focus_method=method,raw_uia_focus=direct)
  return read_uia(scan)
 def wait_modal_focus(w,entry_label,expected,case,step):
  # Focus providers can briefly return an ancestor/stale leaf after a key.
  # Wait for the specific next documented modal control, not just any
  # allowable target. Record observations on timeout rather than treating
  # an unexpected background leaf as success.
  last=None
  def check():
   nonlocal last
   if element_visible(w,entry_label,('Edit',)) is None:return None
   last=focused(w)
   return last if last and last['name']==expected else None
  try:f=wait(check,'Actual native modal focus did not reach '+expected,6)
  except Exception:
   case['steps'].append({step+'-focus-failure':last,'expected':expected})
   raise
  case['steps'].append({step:f})
  return f
 def tab_cycle(w,labels,case,key):
  # DOM order: header Close, Links Edit, Cancel; blank Continue is
  # disabled. From Links, forward through Cancel, Close and Links;
  # reverse to Close. The exact sequence proves a wrap without escape.
  close,links,cancel=labels
  for i,expected in enumerate((cancel,close,links)):
   send_keys('{TAB}',pause=.12)
   wait_modal_focus(w,links,expected,case,key+'-tab-'+str(i+1))
  send_keys('+{TAB}',pause=.12)
  wait_modal_focus(w,links,close,case,key+'-shift-tab')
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
  wait_modal_focus(w,entry_label,entry_label,case,key+'-entry')
  return field

 def theme_switch(w,design,label,language,case):
  assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,0x04)
  if language=='fa':
   settings,appearance,save,keep,downloads='تنظیمات','ظاهر','ذخیرهٔ تنظیمات','نگه‌داشتن','همهٔ دانلودها'
  else:
   settings,appearance,save,keep,downloads='Settings','Appearance','Save settings','Keep','All downloads'
  click(w,settings,('Button',),True,8);click(w,appearance,('TabItem','Button'),True,8)
  radio=pick(w,label,('RadioButton',),True,15)
  try:radio.iface_scroll_item.ScrollIntoView()
  except Exception:pass
  try:radio.iface_selection_item.Select()
  except Exception:radio.click_input()
  def radio_selected():
   r=element_visible(w,label,('RadioButton',),True)
   if r is None:return False
   try:return r.iface_selection_item.CurrentIsSelected
   except Exception:return r.iface_toggle.CurrentToggleState==1
  wait(radio_selected,'Actual theme radio did not become selected',8)
  action=keep if design=='v2' else save
  commit=native_control(w,action,('Button',),15)
  assert commit.is_enabled(),'Selected theme still missing save/keep action'
  commit.click_input()
  wait(lambda:element_visible(w,'تنظیمات ذخیره شد.' if language=='fa' else 'Settings saved.',('Text','Group')) or element_visible(w,'Settings saved.',('Text','Group')) or design=='v2' and (element_visible(w,'ذخیره شد' if language=='fa' else 'Saved',('Text','Group')) and element_visible(w,keep,('Button',)) is None),'Theme did not show a real persisted result',12)
  click(w,downloads,('Button',),True,8)
  assert element_visible(w,'Save and leave',('Button',)) is None and element_visible(w,'ذخیره و خروج',('Button',)) is None,'Theme change still unsaved'
  case['steps'].append({'theme_commit':label,'language':language,'action':action,'selection_and_save_verified':True})

 def capture_entry_matrix(w,design,language,theme,sizes,case,man,evidence):
  toolbar,field_label,close,cancel=('Add URL','Links','Close Add links','Cancel') if language=='en' else ('افزودن لینک','پیوندها','بستن افزودن لینک‌ها','لغو')
  for width,height in sizes:
   assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,width,height,0x04)
   wait(lambda:abs(w.rectangle().width()-width)<=2 and abs(w.rectangle().height()-height)<=2,'Native window size did not settle',8)
   time.sleep(.25)
   key=f'{language}-{theme}-{width}x{height}'
   field=shortcut_entry(w,toolbar,field_label,case,key)
   assert field.iface_value.CurrentValue=='','Blank editor was populated before intent'
   f=field.rectangle();r=w.rectangle()
   assert r.left<=f.left<f.right<=r.right and r.top<=f.top<f.bottom<=r.bottom,(key,f,r)
   p=evidence/(key+'-entry-focus.png');im=w.capture_as_image().convert('RGB');assert not all(a==b for a,b in im.getextrema())
   im.save(p);man.add_window(p,w,design+' '+key+' blank editor native focus',theme,language)
   tab_cycle(w,(close,field_label,cancel),case,key)
   if width in (800,1440):
    send_keys('{TAB}',pause=.12)
    tab_focus=wait_modal_focus(w,field_label,field_label,case,key+'-actual-tab-editor')
    p=evidence/(key+'-tab-editor-focus.png');w.capture_as_image().convert('RGB').save(p);man.add_window(p,w,design+' '+key+' actual Tab editor focus',theme,language)
    send_keys('+{TAB}',pause=.12);wait_modal_focus(w,field_label,close,case,key+'-before-pointer')
    c=element_visible(w,field_label,('Edit',));assert c is not None
    r2=c.rectangle();point=((r2.left+r2.right)//2,(r2.top+r2.bottom)//2)
    # The hosted run showed the correct one-pixel pointer frame but
    # foreground-window equality returned None after the physical click.
    # Prove the physical hit and the exact native editable value after
    # a real harmless key, without SetFocus or invoking the editor.
    hit=Desktop(backend='uia').from_point(*point)
    for _ in range(6):
     if hit is None or hit.element_info.control_type=='Edit' and hit.window_text()==field_label:break
     hit=hit.parent()
    assert hit is not None and hit.element_info.control_type=='Edit' and hit.window_text()==field_label,'Pointer did not hit intended edit'
    mouse.click(coords=point);time.sleep(.20)
    live=element_visible(w,field_label,('Edit',));assert live is not None
    r3=live.rectangle();assert [r3.left,r3.top,r3.right,r3.bottom]==tab_focus['bounds']
    fg=u.GetForegroundWindow()
    p=evidence/(key+'-pointer-editor-focus.png');w.capture_as_image().convert('RGB').save(p);man.add_window(p,w,design+' '+key+' actual pointer editor focus',theme,language)
    assert live.iface_value.CurrentValue=='','Pointer unexpectedly changed editor text'
    send_keys('x',pause=.12)
    def typed():
     c=element_visible(w,field_label,('Edit',))
     return c if c is not None and c.iface_value.CurrentValue=='x' else None
    wait(typed,'Physical pointer focus did not permit actual key in the exact editor',8)
    send_keys('^a{BACKSPACE}',pause=.12)
    wait(lambda:element_visible(w,field_label,('Edit',)) is not None and element_visible(w,field_label,('Edit',)).iface_value.CurrentValue=='','Could not restore empty input after pointer readback',8)
    case['steps'].append({key+'-actual-pointer-editor':{'hit_name':hit.window_text(),'hit_type':'Edit','point':point,'bounds':tab_focus['bounds'],'foreground_hwnd':int(fg),'app_hwnd':int(w.handle),'actual_key_readback':'x','restored_empty':True}})
   send_keys('{ESC}',pause=.12);wait(lambda:element_visible(w,field_label,('Edit',)) is None,'Escape did not dismiss at '+key,8)
   wait(lambda:focused(w) and focused(w)['name']==toolbar,'Native focus did not return to exact Add links opener after closing '+key,8)
   case['steps'].append({'entry_matrix':key,'actual_window':[r.width(),r.height()],'entry_bounds':[f.left,f.top,f.right,f.bottom],'blank':True,'escaped':True})
 try:
  for design in ('original','v2'):
   case=report['cases'][design]={'steps':[]}
   evidence=out/design;evidence.mkdir(exist_ok=True)
   man=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact packaged Windows keyboard UIA; no debugger')
   with tempfile.TemporaryDirectory(prefix='p8-locale-',ignore_cleanup_errors=True) as temp:
    profile=Path(temp);cfg,names=install_fixture(profile)
    (cfg/'interface-design').write_text(design+'\n',encoding='ascii')
    env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
    for k in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):env.pop(k,None)
    proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
    w=None
    try:
     desk=Desktop(backend='uia')
     w=wait(lambda:next((w for w in desk.windows(title='You Want Download') if w.is_visible() and w.element_info.process_id==proc.pid),None),'App window not found',35)
     pick(w,'All downloads',('Button',),True,25)
     resize_compact_and_settle(w,names,case,'en')
     case['window_dpi']=u.GetDpiForWindow(ctypes.c_void_p(w.handle));case['scaling_percent']=round(case['window_dpi']/96*100)
     p=evidence/'en-compact-held-status.png';im=w.capture_as_image().convert('RGB');assert not all(a==b for a,b in im.getextrema());im.save(p)
     man.add_window(p,w,design+' compact held status before keyboard shortcut','classic','en')
     field=shortcut_entry(w,'Add URL','Links',case,'en')
     assert field.iface_value.CurrentValue=='','Unexpected prefilled input'
     tab_cycle(w,('Close Add links','Links','Cancel'),case,'en')
     send_keys('{ESC}',pause=.1)
     wait(lambda:element_visible(w,'Links',('Edit',)) is None,'Escape did not close Add links',8)
     capture_entry_matrix(w,design,'en','classic',((800,560),(1010,660),(1440,900)),case,man,evidence)
     for label,theme in (('Cinema','cinema'),('Pink','pink'),('Matrix','matrix'),('Pure Black','pure-black'),('Light','light')):
      theme_switch(w,design,label,'en',case)
      capture_entry_matrix(w,design,'en',theme,((800,560),(1010,660),(1440,900)) if theme=='light' else ((1010,660),),case,man,evidence)
     assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,0x04)
     click(w,'Settings',('Button',),True,8)
     if design=='v2':
      # Premium V2 exposes an immediately applied language selector in General.
      click(w,'General',('TabItem','Button'),True,8)
      combo=click(w,'App language',('ComboBox',),True,12)
      click(w,'فارسی',('ListItem','Text'),True,12)
      case['steps'].append({'language-navigation':'Settings > General > App language > فارسی (ComboBox)'})
     else:
      # Original keeps language radios in the Appearance category, not
      # General. This is a genuine preview and requires explicit Save.
      click(w,'Appearance',('TabItem','Button'),True,8)
      lang=native_control(w,'فارسی',('RadioButton',),15);lang.click_input()
      case['steps'].append({'language-navigation':'Settings > Appearance > فارسی (RadioButton)'})
     # Observe actual translated sidebar labels; wait for the real save
     # result rather than accepting a localized preview as persisted.
     pick(w,'همهٔ دانلودها',('Button',),True,15)
     if design=='original':
      save=pick(w,'ذخیرهٔ تنظیمات',('Button',),False,12)
      assert save.is_enabled(),'Language preview did not enable explicit Save settings'
      save.click_input()
     saved=wait(lambda:element_visible(w,'تنظیمات ذخیره شد.',('Text','Group')) or element_visible(w,'Settings saved.',('Text','Group')),'Language save result not exposed',12)
     case['steps'].append({'language-save-result':saved.window_text(),'explicit-save':design=='original'})
     if design=='original':
      wait(lambda:not pick(w,'ذخیرهٔ تنظیمات',('Button',),False,3).is_enabled(),'Saved language still marked as unsaved',8)
     click(w,'همهٔ دانلودها',('Button',),True,8)
     assert element_visible(w,'ذخیره و خروج',('Button',)) is None and element_visible(w,'Save and leave',('Button',)) is None,'Unexpected unsaved settings dialog after confirmed language save'
     wait(lambda:element_visible(w,'همهٔ دانلودها',('Text','Heading')) or element_visible(w,'افزودن لینک',('Button',)),'Localized downloads page not reached',12)
     resize_compact_and_settle(w,names,case,'fa')
     p=evidence/'fa-compact-held-status.png';im=w.capture_as_image().convert('RGB');assert not all(a==b for a,b in im.getextrema());im.save(p)
     man.add_window(p,w,design+' Persian compact held status prior to keyboard','light','fa')
     field=shortcut_entry(w,'افزودن لینک','پیوندها',case,'fa')
     r=w.rectangle();f=field.rectangle();assert r.left<=f.left<f.right<=r.right and r.top<=f.top<f.bottom<=r.bottom,(r,f)
     p=evidence/'persian-compact-add-links-focus.png';im=w.capture_as_image().convert('RGB');assert not all(a==b for a,b in im.getextrema());im.save(p)
     man.add_window(p,w,design+' Persian Add links keyboard focus','light','fa')
     tab_cycle(w,('بستن افزودن لینک‌ها','پیوندها','لغو'),case,'fa')
     send_keys('{ESC}',pause=.1);wait(lambda:element_visible(w,'پیوندها',('Edit',)) is None,'Persian Escape failed',8)
     capture_entry_matrix(w,design,'fa','light',((800,560),(1010,660),(1440,900)),case,man,evidence)
     theme_switch(w,design,'کلاسیک','fa',case)
     capture_entry_matrix(w,design,'fa','classic',((800,560),(1010,660),(1440,900)),case,man,evidence)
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
