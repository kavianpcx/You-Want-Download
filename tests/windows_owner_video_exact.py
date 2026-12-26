"""Exact packaged video workflow: public-domain NASA speech footage via Commons;
YouTube official preview and real installed pinned resolver inspection ONLY.
No YouTube payload is retrieved, no credentials or access-control bypass.
"""
import ctypes, hashlib, json, os, re, shutil, subprocess, tempfile, time, traceback
import urllib.request, urllib.parse
from pathlib import Path
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
import windows_next_wikimedia_qa as ui
from windows_design_v2_qa import pick,wait,screen_mode
from windows_portable_capture import write_json

assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
U=ctypes.windll.user32;U.SetProcessDPIAware();screen_mode(prefer_large=True)
out=Path('video-evidence');out.mkdir()
root=Path('release');receipt=json.loads((root/'nova-windows-receipt.json').read_text(encoding='utf-8-sig'))
assert receipt['commit']=='9bbb4784b4021e28adc0f477e2b4cf39015cef71' and str(receipt['runId'])=='51883885563'
exe=(root/'You-Want-Download-0.6.4-Portable.exe').resolve()
sha=hashlib.sha256(exe.read_bytes()).hexdigest();assert sha=='6e2205f086cd7ebd9bd539ef7c7f689be31e7652f9df0bfa3e57f495eb93b04a'
YT='https://www.youtube.com/watch?v=xSdHina-fTk'
TITLE='Apollo 11 Landing - first steps on the moon.ogv'
COMMONS='https://commons.wikimedia.org/wiki/File:Apollo_11_Landing_-_first_steps_on_the_moon.ogv'
TOOL=Path('trusted/yt-dlp.exe').resolve()
PIN='4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6'
report={'product_commit':receipt['commit'],'driver_commit':os.environ['GITHUB_SHA'],'portable_sha256':sha,'cases':{},
 'sources':{'youtube':YT,'commons':COMMONS,'license':'1969 original NASA historic first steps audio/video, public domain; no music. Commons description and NASA usage guidelines; YouTube only metadata inspection.'}}
def save():write_json(out/'result.json',report)
def capture(w,key):
 time.sleep(.25);w.capture_as_image().save(out/(key+'.png'))
def no_jobs(db,download):
 assert not ui.read_shared_json(db)['items'] and not list(download.iterdir()),'Unconfirmed source created a job or file'
def visible(w):
 return [{'name':x.window_text(),'type':x.element_info.control_type} for x in w.descendants() if x.is_visible() and x.window_text()]
def choose(w,name,kinds=('Button',)):
 c=ui.native_control(w,name,kinds,15);assert c.is_enabled();c.click_input();return c
def locate_profile(profile,mode,helper=False):
 cfg,db,dest=ui.seed(profile,mode)
 if helper:
  # 'Installed' in disposable profile only: exact upstream pinned file at the
  # production app-owned path, no OS-wide package, no PATH or JS/runtime change.
  assert TOOL.is_file() and hashlib.sha256(TOOL.read_bytes()).hexdigest()==PIN
  managed=cfg/'media-components'/'yt-dlp'/'2026.12.12'/'yt-dlp.exe'
  managed.parent.mkdir(parents=True);shutil.copy2(TOOL,managed)
  assert hashlib.sha256(managed.read_bytes()).hexdigest()==PIN
 env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
 for k in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):env.pop(k,None)
 proc=subprocess.Popen([str(exe)],cwd=profile,env=env)
 w=wait(lambda:next((c for c in Desktop(backend='uia').windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'App absent',35)
 pick(w,'All downloads',('Button',),True,25);w.set_focus()
 U.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,4);time.sleep(.4)
 return proc,w,db,dest
def paste_review(w,db,dest,url,case):
 ui.PAGE=url
 choose(w,'Add URL')
 ui.paste_media_link(w,db,dest,case)
 ui.open_inline_media_review(w,db,dest,case)
 no_jobs(db,dest)
def stop(p):
 if p and p.poll() is None:p.terminate();p.wait(timeout=12)

# Read only official Commons imageinfo metadata and HEAD before app confirmation.
def publisher_metadata():
 url='https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode({'action':'query','format':'json','formatversion':'2','prop':'imageinfo','iiprop':'url|size|sha1','iilimit':'1','titles':'File:'+TITLE})
 headers={'User-Agent':'YouWantDownload/0.6.4 (https://github.com/kavianpcx/You-Want-Download)','Accept-Encoding':'identity'}
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*a,**kw):return None
 op=urllib.request.build_opener(NoRedirect())
 with op.open(urllib.request.Request(url,headers=headers),timeout=15) as rsp:
  data=rsp.read((2<<20)+1);assert len(data)<=2<<20
 page=json.loads(data)['query']['pages'][0]
 assert page['title']=='File:'+TITLE
 info=page['imageinfo'][0]
 assert info['url'].startswith('https://upload.wikimedia.org/') and 0<info['size']<10000000 and re.fullmatch('[a-f0-9]{40}',info['sha1'])
 with op.open(urllib.request.Request(info['url'],method='HEAD',headers=headers),timeout=15) as res:
  assert res.status==200 and int(res.headers['Content-Length'])==info['size']
 return dict(title=page['title'],url=info['url'],size=info['size'],sha1=info['sha1'])

with tempfile.TemporaryDirectory(prefix='ywd-video-native-',ignore_cleanup_errors=True) as outer:
 # Actual official metadata-only preview, both interfaces. One subsequent real
 # extractor inspection is sufficient; do not retry an identical blocked route.
 for mode in ('original','v2'):
  key=mode+'-youtube-official-preview';case=report['cases'][key]={}
  profile=Path(outer)/key;profile.mkdir();p=None;w=None
  try:
   p,w,db,dest=locate_profile(profile,mode)
   paste_review(w,db,dest,YT,case)
   wait(lambda:any('YouTube' in x['name'] for x in visible(w)),'YouTube source not identified',15)
   case['visible']=visible(w)[-90:];no_jobs(db,dest)
   case['title_verified']=any('One Small Step' in x['name'] for x in case['visible'])
   case['recognition']='PASS';case['acquisition']='NOT RUN — service-authorized file route not established'
   capture(w,key)
  except Exception as e:
   case['recognition']='FAIL';case['error']=str(e);traceback.print_exc()
   if w:capture(w,key+'-error')
  finally:stop(p);save()
 key='v2-youtube-managed-resolver-inspection';case=report['cases'][key]={}
 if TOOL.is_file():
  profile=Path(outer)/key;profile.mkdir();p=None;w=None
  try:
   p,w,db,dest=locate_profile(profile,'v2',True)
   case['helper_sha256']=PIN
   paste_review(w,db,dest,YT,case)
   def final_inspection():
    names=visible(w)
    if any('Identifying' in x['name'] or 'Inspecting available formats' in x['name'] for x in names):return None
    if any('YouTube' in x['name'] for x in names):return names
    return None
   case['visible']=wait(final_inspection,'Managed resolver did not finish recognition',55)[-120:]
   case['diagnostics']='Review actual native result; no source media requested for download'
   case['download_button_enabled']=any(x.is_visible() and x.is_enabled() and x.window_text()=='Download now' for x in w.descendants(control_type='Button'))
   case['acquisition']='NOT RUN — official service-authorized YouTube file route not established'
   no_jobs(db,dest);capture(w,key)
  except Exception as e:
   case['error']=str(e);traceback.print_exc()
   if w:capture(w,key+'-error')
  finally:stop(p);save()
 else:case['status']='BLOCKED — pinned helper unavailable'
 try:report['publisher']=publisher_metadata();save()
 except Exception as e:
  report['publisher']={'error':str(e),'status':'BLOCKED — official metadata or HEAD unavailable'};save()
 info=report['publisher']
 if 'size' in info:
  for mode in ('original','v2'):
   key=mode+'-commons-video';case=report['cases'][key]={}
   profile=Path(outer)/key;profile.mkdir();p=None;w=None
   try:
    p,w,db,dest=locate_profile(profile,mode)
    paste_review(w,db,dest,COMMONS,case)
    # Exact original is a real available option, not an invented resolution.
    original=wait(lambda:ui.element_visible(w,'Keep original file',('RadioButton','Button'),True),'Actual publisher original unavailable',30)
    assert 'OGV' in original.window_text(),original.window_text()
    case['original_label']=original.window_text()
    original.click_input()
    primary=ui.native_control(w,'Download now',('Button',),20)
    assert primary.is_enabled()
    capture(w,key+'-confirm')
    no_jobs(db,dest)
    primary.click_input()
    def complete():
     rows=ui.read_shared_json(db)['items'];assert len(rows)<=1
     if rows and rows[0]['status']=='error':raise RuntimeError(rows[0].get('error'))
     return rows[0] if rows and rows[0]['status']=='completed' and not rows[0].get('cleanupPending') else None
    item=wait(complete,'Actual authorized original video did not complete',85)
    file=Path(item['target']);assert file.is_relative_to(dest)
    data=file.read_bytes()
    assert len(data)==info['size'] and hashlib.sha1(data).hexdigest()==info['sha1'], 'Actual video differs from publisher original'
    case.update(status='PASS',bytes=len(data),publisher_sha1=info['sha1'],sha256=hashlib.sha256(data).hexdigest(),output_name=file.name,jobs=1)
    probe=shutil.which('ffprobe')
    if probe:
     parsed=json.loads(subprocess.check_output([probe,'-v','error','-protocol_whitelist','file','-show_entries','stream=codec_type,codec_name','-of','json','-i',str(file)],text=True,timeout=15))
     case['streams']=parsed['streams'];assert any(x['codec_type']=='video' and x['codec_name']=='theora' for x in case['streams'])
     assert any(x['codec_type']=='audio' and x['codec_name']=='vorbis' for x in case['streams'])
    else:case['stream_verification']='NOT RUN ffprobe unavailable; publisher hash still matches'
    capture(w,key+'-completed')
   except Exception as e:
    case['status']='FAIL';case['error']=str(e);traceback.print_exc()
    if w:capture(w,key+'-error')
   finally:stop(p);save()
save()
assert all(report['cases'].get(mode+'-commons-video',{}).get('status')=='PASS' for mode in ('original','v2')),'Actual authorized video acquisition gate failed; inspect receipts'
