"""Companion renderer under Wails fixture; checks the actual native review HTML/JS."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
class Handler(SimpleHTTPRequestHandler):
 def translate_path(self,url):
  if url.split('?')[0] not in ('/','/index.html') and (ROOT/'frontend/dist'/url.lstrip('/')).exists():return str(ROOT/'frontend/dist'/url.lstrip('/'))
  return super().translate_path(url)
 def log_message(self,*_):pass
with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=ROOT/'native-review')) as http:
 Thread(target=http.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),headless=True,args=['--no-sandbox'])
  for design in ('original','v2'):
   p=b.new_page(viewport={'width':660,'height':540});p.set_default_timeout(10000);errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
   p.add_init_script("""window.calls=[];window.go={main:{NativeReviewWindow:{Review:async()=>({design:location.search.slice(1),theme:'classic',links:['https://origin.test/archive.zip'],previewNames:['archive.zip'],directory:'C:/downloads',defaultTiming:'list',queues:[{id:'q',name:'Night'}]}),Confirm:async req=>calls.push(req),Close:async()=>{},FileTypeIcon:async()=>''}}};""")
   p.goto(f'http://127.0.0.1:{http.server_port}/?{design}')
   expect(p.locator('#primary')).to_have_attribute('aria-label','Add to list')
   p.get_by_role('button',name='Choose download timing').click()
   p.get_by_role('menuitemradio',name='Download now').click()
   expect(p.locator('#primary')).to_have_attribute('aria-label','Download now')
   assert p.evaluate('calls.length')==0
   p.get_by_role('button',name='Choose download timing').click()
   p.get_by_role('menuitemradio',name='Add to list').click()
   p.locator('#primary').click();p.wait_for_function('calls.length===1')
   assert p.evaluate("calls[0].action")=='list';assert p.evaluate('calls[0].operationId.length')>=16
   assert not errors,errors;p.close()
  b.close()
  print('PASS: Original and V2 companion renderer use explicit default and menu; no admission on timing change, one list admission request')
