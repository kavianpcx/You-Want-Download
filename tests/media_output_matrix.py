from followup_single_media_ui import BRIDGE,NEXT_BRIDGE,PHASE2,JOBS,EXTRA,VIDEO,SPOTIFY,ART,QuietHandler
from next_generation_ui import wait_js
from playwright.sync_api import sync_playwright,expect
from http.server import ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
import os
base=Path(__file__).resolve().parents[1]
out=Path(os.environ.get('SHOTS','shots'))
out.mkdir(exist_ok=True)
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=base/'frontend/dist')) as server,sync_playwright() as pw:
 Thread(target=server.serve_forever,daemon=True).start()
 browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
 p=browser.new_page(viewport=dict(width=1360,height=866))
 p.set_default_timeout(4000)
 p.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+EXTRA+"window.go.main.App.InterfaceDesign=async()=>'v2';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{};")
 p.goto(f'http://127.0.0.1:{server.server_port}/?existing')
 expect(p.locator('[data-id=older]')).to_be_visible()
 p.evaluate('art=>fixture.art=art',ART)
 def review(url):
  p.locator('#new-download').click()
  p.locator('#add-url').fill(url)
  p.locator('#paste-start').click()
  expect(p.locator('#next-media-results')).to_be_visible()
 review(VIDEO)
 p.locator('#next-media-contents-choices').get_by_role('radio',name='Audio only').click()
 quality=p.locator('#next-media-quality-choices')
 quality.locator('input[value=Convert]').check()
 picker=p.locator('#next-media-container-choices')
 picker.select_option('processed:video1:audio-only:flac:')
 expect(p.locator('#next-media-filename-preview')).to_have_text('Fixture.flac')
 caption=picker.locator('option:checked').inner_text()
 assert 'Convert to FLAC' in caption and 'Source aac' in caption and 'h264' not in caption.lower(),caption
 p.screenshot(path=out/'audio-conversion.png')
 p.reload()
 review(SPOTIFY)
 expect(p.locator('#next-media-download')).to_have_count(0)
 expect(p.locator('#next-media-container-choices')).to_have_count(0)
 print('Spotify information only')
 modes={
  'Video + Audio':['video1']+['v'+str(h) for h in [144,240,360,480,1080,1440,2160,4320]],
  'Audio only':['audio1']+['processed:video1:audio-only:'+fmt+':' for fmt in ['mp3','m4a','aac','opus','flac','wav']],
  'Video only':['processed:video1:video-only:mp4:']
 }
 for mode,ids in modes.items():
  for expected in ids:
   p.reload()
   expect(p.locator('[data-id=older]')).to_be_visible()
   review(VIDEO)
   p.locator('#next-media-contents-choices').get_by_role('radio',name=mode,exact=True).click()
   actual=p.locator('#next-media-format option').evaluate_all('es=>es.map(e=>e.value)')
   assert sorted(actual)==sorted(ids),(actual,ids)
   if expected.startswith('v') and expected!='video1':
    quality.locator('input[value="'+expected[1:]+'p"]').check()
   if expected.startswith('processed:video1:audio-only:'):
    quality.locator('input[value=Convert]').check()
    picker.select_option(expected)
   expect(p.locator('#next-media-format')).to_have_value(expected)
   assert not p.evaluate("fixture.calls.some(c=>['confirmed-phase2-media','start-processing'].includes(c[0]))")
   p.locator('#next-media-download').click()
   expect(p.locator('#add-dialog')).not_to_be_visible()
   calls=p.evaluate("fixture.calls.filter(c=>['confirmed-phase2-media','start-processing'].includes(c[0]))")
   assert len(calls)==1,calls
   action,token,payload=calls[0][:3]
   assert token
   if expected.startswith('processed:'):
    _,source,kind,fmt,audio=expected.split(':')
    assert action=='start-processing' and (payload['formatId'],payload['mode'],payload['outputFormat'],payload.get('audioFormatId',''))==(source,kind,fmt,audio),payload
   else:assert action=='confirmed-phase2-media' and payload==expected,payload
   print('PASS binding fixture',expected,flush=True)
 browser.close()
