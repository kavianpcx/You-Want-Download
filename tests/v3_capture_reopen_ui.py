"""Renderer capture lifecycle: deterministic same-tick close/reopen and replay."""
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
   p=b.new_page(viewport={'width':1000,'height':660});p.set_default_timeout(10000);errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
   p.add_init_script(r"""window.cancelled=[];window.confirmed=[];window.runtime={EventsOn:()=>{}};window.go={main:{App:{InterfaceDesign:async()=>DESIGN,State:async()=>({version:'test',settings:{segments:8,autoPaste:false,downloadDirectory:'/downloads'},items:[],queues:[]}),WindowIsMaximised:async()=>false,ReviewPastedLinks:async t=>t.split(/\s+/).filter(Boolean).map(url=>({url,status:'valid'})),AddReviewedDownloads:async req=>['job-id'],CancelBrowserCapture:async id=>{cancelled.push(id);return {state:'cancelled'}},ConfirmBrowserCapture:async (id,options)=>{confirmed.push(id);return {state:'desktop'}},Clipboard:async()=>''}}};window.capture=(id)=>({requestId:id,links:['https://files.example/'+id+'.zip']});""".replace('DESIGN',repr(design)))
   p.goto(f'http://127.0.0.1:{http.server_port}')
   p.evaluate('window.ywdStartupReady')
   if design=='v2':expect(p.locator('.v2-rail-shell')).to_be_visible()
   d=p.locator('#add-dialog')
   p.evaluate("window.openYwdCapturedLink(capture('first'))")
   expect(d).to_be_visible()
   # queued separate browser handoff; repetition must not create another pending item
   p.evaluate("window.openYwdCapturedLink(capture('pending'))")
   p.evaluate("window.openYwdCapturedLink(capture('pending'))")
   expect(d.get_by_text('1 browser import waiting separately.',exact=False)).to_be_visible()
   # Native close posts an asynchronous close event; open a different draft in the same JavaScript turn.
   p.evaluate("""async()=>{document.querySelector('#add-dialog').close();await window.openPastedDownloads(false);await window.openYwdCapturedLink(capture('first'));}""")
   expect(d.get_by_role('heading',name='Add links')).to_be_visible()
   expect(d.get_by_text('1 browser import waiting separately.',exact=False)).to_be_visible()
   assert p.evaluate('cancelled')==['first'] and not p.evaluate('confirmed')
   p.evaluate("document.querySelector('#add-dialog').close()")
   p.get_by_role('button',name='1 browser import waiting — Review').click()
   expect(d.get_by_role('heading',name='Import download')).to_be_visible()
   expect(d.locator('#paste-rows bdi[title="https://files.example/pending.zip"]')).to_have_text('https://files.example/pending.zip')
   d.locator('#paste-start').click();expect(d).not_to_be_visible()
   p.evaluate("window.openYwdCapturedLink(capture('pending'))");expect(d).not_to_be_visible()
   assert p.evaluate('cancelled')==['first'] and p.evaluate('confirmed')==['pending']
   assert not errors,errors;p.close()
   print('PASS',design)
  b.close()
