"""Packaged renderer assets and local fixture: initial/single direct layout in both designs."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*_): pass
with ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=ROOT/'frontend/dist')) as http:
 Thread(target=http.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),headless=True,args=['--no-sandbox'])
  for design in ['original','v2']:
   p=b.new_page(viewport={'width':800,'height':560});p.set_default_timeout(10000);errors=[];remote=[];base=f'http://127.0.0.1:{http.server_port}'
   p.on('pageerror',lambda e:errors.append(str(e)));p.on('request',lambda r:remote.append(r.url) if not r.url.startswith(base) else None)
   p.add_init_script(r"""window.calls=[];window.runtime={EventsOn:()=>{}};window.go={main:{App:{InterfaceDesign:async()=>DESIGN,State:async()=>({version:'test',settings:{segments:8,autoPaste:false,downloadDirectory:'/downloads'},items:[],queues:[]}),WindowIsMaximised:async()=>false,ReviewPastedLinks:async t=>t.split(/\s+/).filter(Boolean).map(url=>({url,status:'valid'})),AddReviewedDownloads:async req=>{calls.push(req);return ['job-id']},SaveBatch:async()=>{throw Error('obsolete')},Clipboard:async()=>''}}};""".replace('DESIGN',repr(design)))
   p.goto(base)
   if design=='v2':expect(p.locator('.v2-rail-shell')).to_be_visible()
   p.keyboard.press('Control+n')
   d=p.locator('#add-dialog');expect(d).to_be_visible();field=p.locator('#add-url');expect(field).to_be_focused()
   expect(d.locator('#add-directory')).to_be_hidden()
   assert d.bounding_box()['width']<=560
   field.fill('https://files.example/folder/one%20file.zip?token=sample')
   expect(d.locator('.paste-direct-name')).to_have_text('one file.zip')
   expect(d.locator('.paste-direct-host')).to_have_text('files.example')
   expect(d.locator('.paste-direct-label')).to_have_attribute('title','https://files.example/folder/one%20file.zip?token=sample')
   expect(d.locator('#add-directory')).to_be_visible()
   face=d.locator('#paste-start');expect(face).to_be_enabled()
   assert face.evaluate('e=>e.getBoundingClientRect().bottom<=innerHeight')
   assert d.evaluate('e=>e.scrollWidth<=e.clientWidth')
   print(design,d.bounding_box(),flush=True)
   if os.getenv('YWD_SCREENSHOTS'):p.screenshot(path=Path(os.environ['YWD_SCREENSHOTS'])/f'p1-direct-{design}.png')
   assert p.evaluate('calls.length')==0 and not remote
   face.click();expect(d).not_to_be_visible();assert p.evaluate('calls[0].urls[0]')=='https://files.example/folder/one%20file.zip?token=sample'
   assert not errors,errors;p.close()
  b.close()
