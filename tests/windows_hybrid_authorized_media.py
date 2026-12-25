"""Exact Windows acceptance of public metadata and publisher-authorized Commons speech."""
import ctypes
import urllib.request
import urllib.parse
import shutil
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
ui.PAGE='https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC'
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
  sources={'track':'https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC','playlist':'https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M','speech':'https://commons.wikimedia.org/wiki/File:Phrase_de_Neil_Armstrong.oga'}
  ui.PAGE=sources[feature]
  case['url']=ui.PAGE
  if feature=='speech':
   query='https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode({'action':'query','format':'json','formatversion':'2','prop':'imageinfo','iiprop':'url|size|sha1','titles':'File:Phrase de Neil Armstrong.oga'})
   req=urllib.request.Request(query,headers={'User-Agent':'YouWantDownloadQA/0.6.4 (https://github.com/kavianpcx/You-Want-Download)'})
   with urllib.request.urlopen(req,timeout=15) as response:publisher=json.load(response)['query']['pages'][0]['imageinfo'][0]
   official=urllib.parse.urlsplit(publisher['url'])
   assert official.scheme=='https' and official.netloc=='upload.wikimedia.org' and official.path=='/wikipedia/commons/e/e0/Phrase_de_Neil_Armstrong.oga' and publisher['size']==135547 and publisher['sha1']=='13212d57d9f58efb1f9ed581ba476e6aea8bc809'
   assert all(k in ('utm_source','utm_campaign','utm_content') for k,_ in urllib.parse.parse_qsl(official.query))
   publisher['url']=urllib.parse.urlunsplit((official.scheme,official.netloc,official.path,'',''))
   case['publisher']={k:publisher[k] for k in ('url','sha1','size')}
  click('Add URL');ui.focus_native(w,'Links',('Edit',))
  ui.paste_media_link(w,db,download,case)
  ui.open_inline_media_review(w,db,download,case)
  def messages():
   return [node.window_text() for node in w.descendants() if node.is_visible() and node.element_info.control_type in ('Text','Heading','Button')][-65:]
  if feature!='speech':
   wait(lambda:any('audio downloading is not supported' in item.lower() for item in messages()),'Spotify no-audio disclosure missing',22)
   case['visible_text']=messages()
   case['provider_metadata']='unavailable' if any('metadata temporarily unavailable' in item.lower() or 'details unavailable' in item.lower() for item in case['visible_text']) else 'inspect actual native title'
   assert not ui.element_visible(w,'Download now',('Button',)) or not ui.element_visible(w,'Download now',('Button',)).is_enabled()
   assert not ui.read_shared_json(db)['items'] and not list(download.iterdir())
   case.update(admitted_jobs=0,output_files=0)
   shot('spotify-metadata-only')
  else:
   wait(lambda:any('Phrase de Neil Armstrong' in m for m in messages()),'Expected Commons source title not shown',20)
   button=ui.native_control(w,'Download now',('Button',),12)
   case['preview']=messages()
   shot('speech-preview-before-confirmation')
   w.set_focus()
   assert ctypes.windll.user32.GetForegroundWindow()==w.handle
   r=button.rectangle();point=(r.left+r.width()//2,r.top+r.height()//2)
   hit=desk.from_point(*point)
   assert 'download now' in hit.window_text().lower() or 'download now' in hit.parent().window_text().lower()
   mouse.click(coords=point)
   def completed():
    rows=ui.read_shared_json(db)['items']
    return rows[0] if len(rows)==1 and rows[0]['status']=='completed' else None
   try:row=wait(completed,'One authorized speech job did not complete',35)
   finally:
    case['jobs']=[{k:r.get(k) for k in ('status','error','downloaded','total')} for r in ui.read_shared_json(db)['items']]
    case['post_confirmation']=messages()
   payload=Path(row['target']);data=payload.read_bytes()
   case['output']={'sha256':hashlib.sha256(data).hexdigest(),'sha1':hashlib.sha1(data).hexdigest(),'bytes':len(data),'records':1,'filename':payload.name}
   assert payload.parent.resolve()==download.resolve() and payload.is_file(), 'Output not in explicit test destination'
   assert row['url']==publisher['url'], 'Persisted representation differs from publisher URL'
   assert len(data)==publisher['size'] and case['output']['sha1']==publisher['sha1'], 'Publisher bytes or digest mismatch'
   # The transfer engine deliberately leaves the shared .ywd-cache directory
   # (not the job's owned temporary files) and runs bounded asynchronous cleanup.
   # Wait for the durable cleanup receipt to clear and inspect the actual tree.
   def cleaned():
    persisted=ui.read_shared_json(db)
    rows=persisted['items']
    if len(rows)!=1 or rows[0]['status']!='completed':return False
    entries=list(download.iterdir())
    cache=download/'.ywd-cache'
    case['destination_entries']=[str(p.relative_to(download)) for p in entries]
    case['cache_entries']=[p.name for p in cache.iterdir()] if cache.is_dir() else []
    case['pending_receipts']=len(persisted.get('temporaryCleanup',[]))
    return (set(entries)<= {payload,cache} and payload in entries and
            (not cache.exists() or (cache.is_dir() and not case['cache_entries'])) and
            not case['pending_receipts'])
   wait(cleaned,'Unexpected file or owned temporary data remained after completion',20)
   case['cleanup']='verified; shared empty cache directory permitted'
   ff=shutil.which('ffprobe')
   if ff:
    probe=json.loads(subprocess.check_output([ff,'-v','error','-protocol_whitelist','file','-show_entries','stream=codec_name,codec_type:format=duration','-of','json',str(payload)],timeout=20))
    assert [(x['codec_type'],x['codec_name']) for x in probe['streams']]==[('audio','vorbis')]
    case['ffprobe']=probe
   else:case['ffprobe']='not installed on runner'
   shot('speech-completed')
  case['status']='pass'
 except Exception as e:
  case.update(status='fail',error=str(e))
  if 'w' in locals():w.capture_as_image().save(out/(key+'-failure.png'))
  traceback.print_exc()
 finally:
  if proc.poll() is None:proc.terminate();proc.wait(timeout=12)
  (out/'acceptance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
 raw=os.environ.get('YWD_ACCEPT_CASES','v2:speech;original:speech')
 for item in raw.split(';'):
  mode,labels=item.split(':',1)
  features=labels.split(',')
  for feature in features:
   p=Path(scratch)/(mode+'-'+feature);p.mkdir();run(p,mode,feature)
assert all(c['status']=='pass' for c in report['cases'].values())