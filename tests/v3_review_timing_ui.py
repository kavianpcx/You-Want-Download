"""Exact renderer assets, simulated Wails bridge only. Backend transfer tested separately."""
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
  p=b.new_page(viewport={'width':800,'height':560});p.set_default_timeout(10000);errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
  p.add_init_script(r"""window.calls=[];window.runtime={EventsOn:()=>{}};window.go={main:{App:{State:async()=>({version:'test',settings:{segments:8,autoPaste:false,downloadDirectory:'/downloads'},items:[],queues:[{id:'q',name:'Night'}]}),WindowIsMaximised:async()=>false,ReviewPastedLinks:async t=>t.split(/\s+/).filter(Boolean).map(url=>({url,status:'valid'})),AddReviewedDownloads:async req=>{calls.push(req);return ['job-id']},SaveBatch:async()=>{throw Error('obsolete')},Clipboard:async()=>''}}};""")
  p.goto(f'http://127.0.0.1:{http.server_port}')
  p.keyboard.press('Control+n')
  d=p.locator('#add-dialog');expect(d).to_be_visible()
  field=p.locator('#add-url');field.fill('https://files.example/one.zip')
  face=p.locator('#paste-start');expect(face).to_have_text('Download now')
  p.locator('.ywd-review-timing-arrow').click();p.get_by_role('menuitemradio',name='Add to list').click()
  expect(face).to_have_text('Add to list')
  assert p.evaluate('calls.length')==0
  assert p.evaluate("window.ywdOpenExplicitLink('https://files.example/other.zip')")==False
  expect(field).to_have_value('https://files.example/one.zip')
  face.click();expect(d).not_to_be_visible()
  req=p.evaluate('calls[0]');assert req['hold'] and len(req['operationId'])>=16 and req['urls']==['https://files.example/one.zip']
  p.keyboard.press('Control+n');field.fill('https://files.example/two.zip');expect(face).to_have_text('Download now')
  p.locator('.ywd-review-timing-arrow').click();p.get_by_role('menuitemradio',name='Add to queue').click()
  expect(face).to_have_text('Add 1 to Night')
  face.click();expect(d).not_to_be_visible();assert p.evaluate('calls.at(-1).queueId')=='q'
  assert not errors,errors
  b.close()
  print('PASS: actual renderer timing menu, no admission on mode change, preserve draft, Add to list payload, reset mode, Add to queue payload')
