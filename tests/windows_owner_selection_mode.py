"""Native opt-in selection geometry and 10k-history acceptance for exact v0.6.4."""
import ctypes, hashlib, json, os, re, subprocess, tempfile, time, traceback
from pathlib import Path
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import screen_mode, wait, pick
from windows_next_wikimedia_qa import seed, element_visible
from windows_portable_capture import write_json
assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
U=ctypes.windll.user32;U.SetProcessDPIAware();screen_mode(prefer_large=True)
out=Path('selection-evidence');out.mkdir()
root=Path('release');receipt=json.loads((root/'nova-windows-receipt.json').read_text(encoding='utf-8-sig'))
assert receipt['commit']==os.environ['GITHUB_SHA'] and str(receipt['runId'])==os.environ['GITHUB_RUN_ID']
exe=(root/'You-Want-Download-0.6.4-Portable.exe').resolve()
sha=hashlib.sha256(exe.read_bytes()).hexdigest();assert sha==next(a['sha256'] for a in receipt['assets'] if a['name']==exe.name)
count=10000
report={'product_commit':receipt['commit'],'portable_sha256':sha,'fixture_history_count':count,'case':{'status':'FAIL','steps':{}}}
case=report['case']
def save():write_json(out/'result.json',report)
def snap(w,name):
 time.sleep(.25);w.capture_as_image().save(out/(name+'.png'))
def names(w):
 rows=[]
 for c in w.descendants(control_type='Text'):
  if c.is_visible() and re.fullmatch(r'History item \d{5}\.zip',c.window_text() or '') and c.rectangle().width()>0:
   rows.append(c)
 return sorted(rows,key=lambda a:a.rectangle().top)
def find_name(w,name):
 return wait(lambda:next((c for c in names(w) if c.window_text()==name),None),'Visible row missing: '+name,12)
def rect(w,name):
 r=find_name(w,name).rectangle();return [r.left,r.top,r.right,r.bottom]
def marks(w):
 return [c for c in w.descendants(control_type='CheckBox') if c.is_visible() and c.rectangle().width()>0 and re.match(r'Select History item \d{5}\.zip',c.window_text() or '')]
def count_label(w,n):
 return element_visible(w,f'{n:,} selected',('Text',),fragment=True)
def exact_button(w,label):
 return wait(lambda:element_visible(w,label,('Button',)),'Missing button '+label,12)
def modifier_click(c,key):
 send_keys('{'+key+' down}',pause=.05)
 try:c.click_input()
 finally:send_keys('{'+key+' up}',pause=.05)
with tempfile.TemporaryDirectory(prefix='ywd-selection-mode-',ignore_cleanup_errors=True) as outer:
 p=None;w=None
 try:
  profile=Path(outer);cfg,db,dest=seed(profile,'v2')
  state=json.loads(db.read_text());state['items']=[dict(id=f'bulk-{i:05d}',url=f'https://example.com/archive-{i:05d}.zip',fileName=f'History item {i:05d}.zip',directory=str(dest),target=str(dest/f'History item {i:05d}.zip'),status='paused',total=1048576,downloaded=0,createdAt='2026-12-01T10:00:00Z') for i in range(count)]
  db.write_text(json.dumps(state),encoding='utf8')
  env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
  for k in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):env.pop(k,None)
  p=subprocess.Popen([str(exe)],cwd=profile,env=env)
  w=wait(lambda:next((c for c in Desktop(backend='uia').windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==p.pid),None),'App absent',45)
  w.set_focus();U.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,800,560,4)
  wait(lambda:element_visible(w,'10,000 files',('Text',),fragment=True),'Full large history not loaded',100)
  mode=exact_button(w,'Select files')
  visible=wait(lambda:names(w) if len(names(w))>=3 else None,'Three rendered rows unavailable',18)
  a,b,c=[r.window_text() for r in visible[:3]]
  case['steps']['initial_names']=[a,b,c];case['dpi']=U.GetDpiForWindow(ctypes.c_void_p(w.handle))
  case['compact_size']=[w.rectangle().width(),w.rectangle().height()]
  assert len(marks(w))==0,'Permanent row checkboxes exposed'
  initial=rect(w,a);snap(w,'01-compact-plain')
  find_name(w,a).click_input();time.sleep(.4)
  assert not marks(w) and not element_visible(w,'Clear selection',('Button',)),'A single row click incorrectly entered bulk mode'
  assert rect(w,a)==initial,'Ordinary compact selection shifted row geometry'
  snap(w,'02-single-current')
  start=time.monotonic();exact_button(w,'Select files').click_input()
  wait(lambda:len(marks(w))>=3,'Bulk checkboxes did not appear',8)
  case['steps']['reveal_elapsed_s']=round(time.monotonic()-start,3)
  case['steps']['rendered_checkbox_count']=len(marks(w));assert 3<=len(marks(w))<200
  assert rect(w,a)==initial,'Revealing checkboxes shifted file geometry'
  snap(w,'03-checkboxes-revealed')
  # Mode preserves the previously selected row; use physical mouse modifiers.
  modifier_click(find_name(w,b),'VK_CONTROL')
  wait(lambda:count_label(w,2),'Ctrl click did not extend selection',12)
  case['steps']['ctrl_click']='PASS'
  assert rect(w,a)==initial,'Ctrl selection shifted file geometry'
  snap(w,'04-two-selected')
  # The row b remains the range anchor; Shift-click c selects b..c.
  modifier_click(find_name(w,c),'VK_SHIFT')
  wait(lambda:count_label(w,2),'Shift range did not select contiguous rows',12)
  checked={x.window_text():x.get_toggle_state() for x in marks(w)}
  assert checked.get('Select '+a)==0 and checked.get('Select '+b)==1 and checked.get('Select '+c)==1,checked
  case['steps']['shift_range']='PASS'
  start=time.monotonic();send_keys('^a',pause=.1)
  wait(lambda:count_label(w,count),'Ctrl+A did not select entire visible library',18)
  case['steps']['select_all_elapsed_s']=round(time.monotonic()-start,3)
  assert len(marks(w))<200 and rect(w,a)==initial
  snap(w,'05-all-visible-10000')
  send_keys('{ESC}',pause=.12);wait(lambda:not marks(w),'Escape did not leave bulk mode',10)
  assert rect(w,a)==initial and not element_visible(w,'Clear selection',('Button',))
  case['steps']['escape']='PASS';snap(w,'06-compact-cleared')
  assert p.poll() is None,'App exited during large selection'
  U.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,4);time.sleep(.5)
  snap(w,'07-wide-normal')
  exact_button(w,'Select files').click_input();wait(lambda:len(marks(w))>=3,'Wide mode not revealed',8)
  snap(w,'08-wide-selection-mode')
  case['status']='PASS'
 except Exception as e:
  case['error']=str(e);case['trace']=traceback.format_exc()
  if w:
   try:snap(w,'failure')
   except Exception:pass
  traceback.print_exc()
 finally:
  if p and p.poll() is None:p.terminate();p.wait(timeout=12)
  save()
assert case['status']=='PASS',case
