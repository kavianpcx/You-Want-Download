"""Actual packaged native provider preview QA and one explicitly publisher-authorized
non-music speech transfer. No protected audio, stream ripping, credentials,
provider restrictions bypass, or assertion that a direct NASA file is a provider download."""
import ctypes, hashlib, json, os, shutil, subprocess, tempfile, time, traceback
import urllib.request, urllib.parse
from pathlib import Path
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
import windows_next_wikimedia_qa as ui
from windows_design_v2_qa import pick, wait, screen_mode, clipboard
from windows_portable_capture import write_json

assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
U=ctypes.windll.user32;U.SetProcessDPIAware();screen_mode(prefer_large=True)
out=Path('provider-evidence');out.mkdir()
root=Path('release');receipt=json.loads((root/'nova-windows-receipt.json').read_text(encoding='utf-8-sig'))
assert receipt['commit']==os.environ['GITHUB_SHA'] and str(receipt['runId'])==os.environ['GITHUB_RUN_ID']
exe=(root/'You-Want-Download-0.6.4-Portable.exe').resolve()
sha=hashlib.sha256(exe.read_bytes()).hexdigest();assert sha==next(a['sha256'] for a in receipt['assets'] if a['name']==exe.name)
tool=Path('trusted/yt-dlp.exe').resolve()
pin='4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6'
helper=tool.is_file() and hashlib.sha256(tool.read_bytes()).hexdigest()==pin
sources={
 'SoundCloud':('https://soundcloud.com/nasa/apollo-11-thats-one-small-step-for-a-man','small step'),
 'Vimeo':('https://vimeo.com/82715826','earthrise'),
 'Spotify':('https://open.spotify.com/playlist/5c5F1ujsRgHCROntIVu3Wp','')
}
speech='https://www.nasa.gov/wp-content/uploads/2015/01/590331main_ringtone_smallStep.mp3'
report={'product_commit':receipt['commit'],'portable_sha256':sha,'verified_helper':helper,'cases':{},
 'sources':sources,'speech_source':speech,'publisher_page':'https://www.nasa.gov/historical-sounds/',
 'scope':'Official public metadata for providers, independent actual download of NASA public-domain astronaut speech only. This is not YouTube, Spotify, SoundCloud or Vimeo payload acceptance.'}
def save():write_json(out/'result.json',report)
def labels(w):return [x.window_text() for x in w.descendants() if x.is_visible() and x.element_info.control_type in ('Text','Button','Heading')]
def capture(w,name):time.sleep(.25);w.capture_as_image().save(out/(name+'.png'))
def run(profile,mode,name,url,expected=''):
 case=report['cases'][mode+'-'+name]={'status':'FAIL'}
 cfg,db,dest=ui.seed(profile,mode)
 if helper and name in ('SoundCloud','Vimeo'):
  managed=cfg/'media-components'/'yt-dlp'/'2026.12.12'/'yt-dlp.exe'
  managed.parent.mkdir(parents=True);shutil.copy2(tool,managed)
  assert hashlib.sha256(managed.read_bytes()).hexdigest()==pin
 env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
 for k in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):env.pop(k,None)
 proc=subprocess.Popen([str(exe)],cwd=profile,env=env);w=None
 try:
  w=wait(lambda:next((c for c in Desktop(backend='uia').windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'App absent',35)
  pick(w,'All downloads',('Button',),True,25);w.set_focus()
  U.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,4);time.sleep(.4)
  case['dpi']=int(U.GetDpiForWindow(ctypes.c_void_p(w.handle)))
  ui.native_control(w,'Add URL',('Button',),10).click_input()
  if name=='NASA-direct':
   edit=wait(lambda:next((c for c in w.descendants(control_type='Edit') if c.is_visible() and c.is_enabled() and (c.element_info.automation_id=='add-url' or c.window_text()=='Links')),None),'Direct link editor missing',15)
   edit.click_input();clipboard(w,url);send_keys('^v',pause=.1)
   btn=wait(lambda:ui.element_visible(w,'Download now',('Button',)),'Direct link review missing',30)
   assert btn.is_enabled() and not ui.read_shared_json(db)['items']
   capture(w,mode+'-NASA-direct-review');btn.click_input()
   def done():
    rows=ui.read_shared_json(db)['items']
    assert len(rows)<=1,'Unexpected duplicate records'
    if not rows:return None
    if rows[0]['status']=='error':raise RuntimeError(rows[0].get('error'))
    return rows[0] if rows[0]['status']=='completed' and not rows[0].get('cleanupPending') else None
   row=wait(done,'Publisher speech not durably completed',70);path=Path(row['target'])
   assert path.is_relative_to(dest) and path.is_file()
   actual=hashlib.sha256(path.read_bytes()).hexdigest()
   assert actual==report['speech_preflight']['sha256'] and path.stat().st_size==report['speech_preflight']['bytes']
   case.update(status='PASS',bytes=path.stat().st_size,sha256=actual,origin='NASA publisher direct file, not any streaming service')
   capture(w,mode+'-NASA-direct-completed')
  else:
   ui.PAGE=url
   ui.paste_media_link(w,db,dest,case);ui.open_inline_media_review(w,db,dest,case)
   def ready():
    ls=labels(w)
    return ls if any(name.lower() in s.lower() for s in ls) and any(t in ' '.join(ls).lower() for t in ('open original source','retry inspection','metadata','access required','format','download now','no verified','no downloadable media')) else None
   ls=wait(ready,'Provider preview did not expose a source and honest state',45)
   case['visible_labels']=ls[-90:]
   assert ui.read_shared_json(db)['items']==[] and not list(dest.iterdir())
   enabled=any(x.is_enabled() for x in w.descendants(control_type='Button') if x.is_visible() and x.window_text() in ('Download now','Add to queue','Add to list'))
   if name=='Spotify':assert not enabled,'Spotify audio must not be presented as downloadable'
   case.update(status=('PASS' if (expected and expected.lower() in ' '.join(ls).lower()) else 'REVIEW_METADATA'),metadata_expected=expected,download_enabled=enabled,download_test='BLOCKED: No verified service-authorized original-file acquisition route; no download invoked',jobs=0,files=0)
   capture(w,mode+'-'+name)
 except Exception as exc:
  case['error']=str(exc);traceback.print_exc()
  if w:capture(w,mode+'-'+name+'-diagnostic')
 finally:
  if proc.poll() is None:proc.terminate();proc.wait(timeout=12)
  save()
try:
 req=urllib.request.Request(speech,headers={'User-Agent':'YouWantDownload/0.6.4 public-domain NASA speech QA'})
 with urllib.request.urlopen(req,timeout=25) as response:
  assert urllib.parse.urlparse(response.geturl()).hostname in ('www.nasa.gov','nasa.gov')
  assert response.status==200 and response.headers.get_content_type() in ('audio/mpeg','audio/mp3','application/octet-stream')
  body=response.read(1024*1024+1)
  assert 0<len(body)<=1024*1024
  report['speech_preflight']={'status':'PASS','bytes':len(body),'sha256':hashlib.sha256(body).hexdigest(),'url':response.geturl()}
except Exception as exc:report['speech_preflight']={'status':'BLOCKED','error':str(exc)}
save()
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as outer:
 for mode in ('v2','original'):
  for name,(url,expected) in sources.items():
   folder=Path(outer)/(mode+'-'+name);folder.mkdir();run(folder,mode,name,url,expected)
  if report['speech_preflight']['status']=='PASS':
   folder=Path(outer)/(mode+'-NASA-direct');folder.mkdir();run(folder,mode,'NASA-direct',speech)
assert all(c['status']!='FAIL' for c in report['cases'].values())
