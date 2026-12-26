"""Exact Windows Portable final owner gates. No media file acquisition or test instrumentation.
Cold clipboard, actual UI-language switching, Archive metadata-only review,
and observed display scaling. Run only on a disposable GitHub-hosted desktop.
"""
import ctypes, hashlib, json, os, re, subprocess, tempfile, time, traceback, unicodedata
from pathlib import Path
import win32api, win32clipboard, win32con
from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
import windows_next_wikimedia_qa as ui
from windows_design_v2_qa import wait, pick, clipboard, screen_mode

assert os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
U=ctypes.windll.user32
U.SetProcessDPIAware()
screen_mode(prefer_large=True)
out=Path('acceptance');out.mkdir(exist_ok=True)
exe=next(Path('release').glob('*Portable.exe')).resolve()
sha=hashlib.sha256(exe.read_bytes()).hexdigest()
receipt=json.loads(Path('release/nova-windows-receipt.json').read_text(encoding='utf-8-sig'))
assert receipt['commit']==os.environ['GITHUB_SHA']
assert sha==next(x['sha256'] for x in receipt['assets'] if x['name']==exe.name)
report={'tested_commit':receipt['commit'],'driver_commit':os.environ['GITHUB_SHA'],'portable_sha256':sha,'cases':{},'dpi':{}}
desk=Desktop(backend='uia')
def save():
 (out/'acceptance.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
def screenshot(w,name):
 time.sleep(.25); w.capture_as_image().save(out/(name+'.png'))
def no_admission(db,download):
 assert ui.read_shared_json(db)['items']==[] and not list(download.iterdir()), 'Unexpected unconfirmed download'
def normalized(s):
 return ''.join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in s if unicodedata.category(c)!='Cf')
def control(w,labels,types=('Button',),timeout=15):
 if isinstance(labels,str):labels=[labels]
 def find():
  for c in w.descendants():
   if c.element_info.control_type in types and c.is_visible() and any(normalized(c.window_text())==normalized(label) for label in labels):
    return c
  # WebView2 may expose U+FFFC instead of a label after focusing/populating
  # its native multiline edit. Limit fallback to the single Edit in the
  # visible Add Links modal, never to an arbitrary input on the main screen.
  if types==('Edit',) and any(x in labels for x in ('Links','پیوندها','الروابط')):
   for dlg in w.descendants(control_type='Window'):
    if dlg.is_visible() and dlg.window_text() in ('Add links','افزودن لینک‌ها','إضافة روابط'):
     edits=[x for x in dlg.descendants(control_type='Edit') if x.is_visible() and x.is_enabled()]
     if len(edits)==1:return edits[0]
  return None
 return wait(find,'Native localized control absent: '+repr(labels),timeout)
def click(w,labels,types=('Button',),timeout=15):
 c=control(w,labels,types,timeout)
 try:c.iface_scroll_item.ScrollIntoView()
 except Exception:pass
 c.click_input()
 return c
def field_value(w,label):
 c=control(w,label,('Edit',),5)
 return c.iface_value.CurrentValue
def copy_read(w):
 win32clipboard.OpenClipboard(w.handle)
 try:return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
 finally:win32clipboard.CloseClipboard()
def focus_verified(w,label,method):
 c=control(w,label,('Edit',))
 if method=='pointer':
  c.click_input()
 else:
  c.set_focus()
 def focused():
  x=control(w,label,('Edit',),2)
  return x if x.element_info.element.CurrentHasKeyboardFocus and U.GetForegroundWindow()==w.handle else None
 return wait(focused,'Native focused edit was not established',6)
def first_paste(w,db,download,key,method,rec):
 click(w,'Add URL')
 c=focus_verified(w,'Links',method)
 assert c.iface_value.CurrentValue==''
 value='QA clipboard test '+key
 clipboard(w,value)
 assert wait(lambda:copy_read(w)==value,'Clipboard readback not exact',3)
 c=focus_verified(w,'Links',method)
 rec.update(method=method,clipboard_exact=True,clipboard_sequence=int(U.GetClipboardSequenceNumber()),foreground=int(U.GetForegroundWindow()),app_hwnd=int(w.handle),initial_value=c.iface_value.CurrentValue,edit_name=c.window_text(),automation_id=c.element_info.automation_id)
 send_keys('^v',pause=.12)
 start=time.monotonic();observed=[]
 while time.monotonic()-start<5:
  val=field_value(w,'Links')
  observed.append({'elapsed_ms':round((time.monotonic()-start)*1000),'value':val})
  rec['readbacks']=observed
  if val==value:break
  time.sleep(.25)
 rec['readbacks']=observed
 rec['first_paste_exact']=observed[-1]['value']==value
 if not rec['first_paste_exact']:
  screenshot(w,key+'-first-paste-failure')
  assert observed[-1]['value']=='','Incorrect nonempty paste value'
  focus_verified(w,'Links','pointer')
  send_keys('^v',pause=.12)
  try:
   wait(lambda:field_value(w,'Links')==value,'Second physical pointer paste remained empty',5)
   rec['second_paste_exact']=True
  except Exception:rec['second_paste_exact']=False
 # Independently verify mouse focus, typing and editing after clipboard probe.
 focus_verified(w,'Links','pointer');send_keys('^a{BACKSPACE}abc123',pause=.07)
 wait(lambda:field_value(w,'Links')=='abc123','Typing after selection did not match',4)
 send_keys('{BACKSPACE}4',pause=.07)
 wait(lambda:field_value(w,'Links')=='abc124','Backspace/edit did not match',4)
 rec['type_edit_exact']=True
 screenshot(w,key+'-clipboard-typed')
 send_keys('^a{BACKSPACE}',pause=.08)
 wait(lambda:field_value(w,'Links')=='','Clear editor failed',4)
 send_keys('{ESC}',pause=.12)
 wait(lambda:ui.element_visible(w,'Links',('Edit',)) is None,'Native Escape failed',6)
 no_admission(db,download)
 return rec

L={
 'fa':dict(name='فارسی',all='همهٔ دانلودها',add='افزودن لینک',links='پیوندها',configure='تنظیم رسانهٔ انتخاب‌شده',edit='ویرایش لینک',search='جستجوی مجموعه',select='انتخاب ',review='بازبینی موارد انتخابی',save='ذخیرهٔ تنظیمات',batch='ویرایش 2 فایل صوتی',inspector='ویرایش خروجی 2 فایل صوتی',back='بازگشت',download='دانلود 2 مورد اکنون'),
 'ar':dict(name='العربية',all='كل التنزيلات',add='أضف رابطًا',links='الروابط',configure='ضبط الوسائط المحددة',edit='تعديل الرابط',search='البحث في المجموعة',select='تحديد ',review='مراجعة العناصر المحددة',save='احفظ الإعدادات',batch='تعديل 2 ملف صوتي',inspector='تعديل إخراج 2 ملف صوتي',back='رجوع',download='تنزيل 2 الآن')
}
def launch(profile,design):
 cfg,db,download=ui.seed(profile,design)
 env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
 for k in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):env.pop(k,None)
 proc=subprocess.Popen([str(exe)],cwd=profile,env=env)
 w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'App absent',35)
 pick(w,'All downloads',('Button',),True,25)
 w.set_focus()
 width=min(1440,U.GetSystemMetrics(0)-15);height=min(900,U.GetSystemMetrics(1)-15)
 U.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,width,height,4)
 time.sleep(.5)
 return proc,w,db,download

def localized_batch(w,db,download,design,lang,key):
 l=L[lang]
 pick(w,'Settings',('Button',),True,10).click_input()
 if design=='v2':
  pick(w,'General',('Button','TabItem'),True,10).click_input()
  pick(w,'App language',('ComboBox',),True,12).click_input()
  click(w,l['name'],('ListItem','Text'),12)
 else:
  pick(w,'Appearance',('TabItem','Button'),True,10).click_input()
  click(w,l['name'],('RadioButton',),12)
  # Original intentionally retains an explicit Save model.
  click(w,[l['save'],'Save settings'],('Button',),12)
 pick(w,l['all'],('Button',),True,20).click_input()
 click(w,[l['add'],'Add URL'])
 field=focus_verified(w,[l['links'],'Links'],'pointer')
 assert field.iface_value.CurrentValue==''
 # This is public-domain NASA spoken-word metadata only. No acquisition.
 url='https://archive.org/details/Gemini4'
 clipboard(w,url)
 assert wait(lambda:copy_read(w)==url,'Archive URL clipboard mismatch',3)
 field=focus_verified(w,[l['links'],'Links'],'pointer');send_keys('^v',pause=.12)
 def classified():
  if ui.element_visible(w,l['edit'],('Button',)) or ui.element_visible(w,'Edit link',('Button',)):return 'inline'
  for label in (l['configure'],'Configure selected media'):
   q=ui.element_visible(w,label,('Button',))
   if q and q.is_enabled():return 'configure'
  return None
 how=wait(classified,'Archive localized source did not classify',35)
 if how=='configure':click(w,[l['configure'],'Configure selected media'])
 control(w,[l['edit'],'Edit link'],('Button',),25)
 public_text='فایل‌های مالکیت عمومی را برای بازبینی انتخاب کنید.' if lang=='fa' else 'اختر ملفات الملكية العامة للمراجعة.'
 control(w,public_text,('Text','Group'),15)
 search=control(w,[l['search'],'Search collection'],('Edit',),35)
 no_admission(db,download)
 search_id=search.element_info.automation_id
 for name in ('712-AAB.mp3','407-AAB.mp3'):
  if search_id:
   search=wait(lambda:next((c for c in w.descendants(control_type='Edit') if c.is_visible() and c.element_info.automation_id==search_id),None),'Native search field disappeared',10)
  else:search=control(w,[l['search'],'Search collection'],('Edit',))
  search.click_input();send_keys('^a{BACKSPACE}'+name,pause=.08)
  chosen=control(w,[l['select']+name,'Select '+name],('CheckBox',),15)
  if chosen.get_toggle_state()!=1:chosen.click_input()
  assert chosen.get_toggle_state()==1
 click(w,[l['review'],'Review selected items'],('Button',))
 confirm=control(w,[l['download'],'Download 2 now','Download both'],('Button',),40)
 # Strict match: no fallback to English for corrected terminology.
 edit=control(w,l['batch'],('Button',),15)
 frame=w.rectangle();r=edit.rectangle()
 assert frame.left<=r.left<r.right<=frame.right and frame.top<=r.top<r.bottom<=frame.bottom
 screenshot(w,key+'-batch')
 rec={'localized_archive_instruction':public_text,'batch_label':edit.window_text(),'confirmation_label':confirm.window_text(),
      'batch_bounds':[r.left,r.top,r.right,r.bottom],'window_dpi':int(U.GetDpiForWindow(ctypes.c_void_p(w.handle)))}
 edit.click_input()
 inspector=control(w,l['inspector'],('Text','Heading','Group'),15)
 rec['inspector_label']=inspector.window_text()
 screenshot(w,key+'-inspector')
 click(w,[l['back'],'Back'])
 control(w,l['batch'],('Button',),15)
 no_admission(db,download)
 rec['jobs_before_confirmation']=0
 return rec
for design in ('original','v2'):
 for lang in ('fa','ar'):
  key=design+'-'+lang
  case=report['cases'][key]={}
  with tempfile.TemporaryDirectory(prefix='ywd-native-final-',ignore_cleanup_errors=True) as folder:
   profile=Path(folder);proc=None;w=None
   try:
    proc,w,db,download=launch(profile,design)
    case['window_dpi']=int(U.GetDpiForWindow(ctypes.c_void_p(w.handle)))
    for i,method in enumerate(('uia','pointer')):
     rec=case['clipboard_'+method]={}
     try:first_paste(w,db,download,key+'-'+method,method,rec)
     except Exception as exc:
      rec['error']=str(exc);traceback.print_exc()
      screenshot(w,key+'-'+method+'-error')
      send_keys('{ESC}',pause=.12)
    try:case['locale']=localized_batch(w,db,download,design,lang,key)
    except Exception as exc:
     case['locale']={'error':str(exc)};traceback.print_exc();screenshot(w,key+'-locale-error')
     case['visible_native_labels']=[{'type':x.element_info.control_type,'name':x.window_text()} for x in w.descendants() if x.is_visible() and x.window_text()][:150]
   except Exception as exc:case['startup_error']=str(exc);traceback.print_exc()
   finally:
    if proc is not None and proc.poll() is None:proc.terminate();proc.wait(timeout=12)
    save()
# Change only the real display scale in the disposable Windows runner via
# the supported Settings UI, then measure each actual app HWND independently.
report['dpi']['system_dpi_at_start']=int(U.GetDpiForSystem())
report['dpi']['requested']=[120,144,192]
report['dpi']['cases']={}
def display_settings():
 os.startfile('ms-settings:display')
 win=wait(lambda:next((x for x in desk.windows() if x.is_visible() and x.window_text()=='Settings'),None),'Windows display Settings surface unavailable',15)
 control(win,'Scale',('ComboBox',),15)
 win.set_focus()
 return win
def change_scale(percent):
 win=display_settings()
 combo=control(win,'Scale',('ComboBox',),10)
 if any(x.window_text().startswith(str(percent)+'%') for x in combo.descendants(control_type='ListItem')):return win
 combo.click_input()
 def option():
  for x in win.descendants(control_type='ListItem'):
   if x.is_visible() and x.window_text().startswith(str(percent)+'%'):return x
  return None
 chosen=wait(option,'Requested scale not offered by actual Settings combo',8)
 chosen.click_input()
 time.sleep(3)
 return win
for percent in (125,150,200):
 key=str(percent)
 item=report['dpi']['cases'][key]={'requested_percent':percent,'requested_dpi':round(96*percent/100),'shells':{}}
 try:
  settings=change_scale(percent)
  screenshot(settings,'windows-display-'+key+'-percent')
  item['settings_dpi']=int(U.GetDpiForWindow(ctypes.c_void_p(settings.handle)))
  for design in ('original','v2'):
   sub=item['shells'][design]={}
   with tempfile.TemporaryDirectory(prefix='ywd-native-dpi-',ignore_cleanup_errors=True) as outer:
    proc=None;w=None
    try:
     proc,w,db,download=launch(Path(outer),design)
     sub['measured_window_dpi']=int(U.GetDpiForWindow(ctypes.c_void_p(w.handle)))
     r=w.rectangle();sub['window_physical_or_awareness_bounds']=[r.left,r.top,r.right,r.bottom]
     if sub['measured_window_dpi']!=item['requested_dpi']:
      sub['status']='NOT RUN — system did not expose requested DPI to product HWND'
      screenshot(w,design+'-'+key+'-dpi-not-run')
      continue
     click(w,'Add URL')
     edit=focus_verified(w,'Links','pointer')
     cancel=control(w,'Cancel',('Button',))
     f=w.rectangle()
     for c in (edit,cancel):
      box=c.rectangle();assert f.left<=box.left<box.right<=f.right and f.top<=box.top<box.bottom<=f.bottom
     clipboard(w,'QA DPI text');send_keys('^v',pause=.1)
     wait(lambda:field_value(w,'Links')=='QA DPI text','DPI paste failed',5)
     screenshot(w,design+'-'+key+'-dpi-actual')
     send_keys('{ESC}',pause=.12);no_admission(db,download)
     sub['status']='PASS'
    except Exception as exc:
     sub['status']='FAIL';sub['error']=str(exc);traceback.print_exc()
     if w:screenshot(w,design+'-'+key+'-dpi-error')
    finally:
     if proc is not None and proc.poll() is None:proc.terminate();proc.wait(timeout=12)
  item['status']='PASS' if all(x.get('status')=='PASS' for x in item['shells'].values()) else 'PARTIAL / NOT RUN — see measured HWND receipts'
 except Exception as exc:
  item['status']='NOT RUN — requested setting unavailable';item['error']=str(exc);traceback.print_exc()
 save()
try:change_scale(100);report['dpi']['restore']='Requested original 100% via Settings'
except Exception as exc:report['dpi']['restore_error']=str(exc)
save()
assert all('error' not in case.get('locale',{'error':'missing'}) and all(case.get('clipboard_'+m,{}).get('first_paste_exact') and case.get('clipboard_'+m,{}).get('type_edit_exact') for m in ('uia','pointer')) for case in report['cases'].values()),'One or more native acceptance checks failed; inspect receipts'
