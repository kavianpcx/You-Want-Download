"""Actual companion renderer: translated capture controls and user-data preservation."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,json
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
class Handler(SimpleHTTPRequestHandler):
 def log_message(self,*_):pass
 def translate_path(self,path):
  raw=path.split('?')[0];asset=ROOT/'frontend'/'dist'/raw.lstrip('/')
  if raw!='/' and asset.is_file() and '/' not in raw.lstrip('/'):return str(asset)
  return super().translate_path(path)

def check(page,url,design,lang):
 model={'captureId':'fixture','captureLength':4096,'design':design,'language':lang,'theme':'classic','links':['https://files.example/Media.zip'],'previewNames':['Media'],'directory':'C:/Collections/Waiting','queues':[{'id':'queue1','name':'Media'}]}
 page.add_init_script("window.calls=[];window.go={main:{NativeReviewWindow:{Review:async()=> ("+json.dumps(model)+"),ChooseFolder:async()=>'/new',FileTypeIcon:async()=>'',Confirm:async req=>calls.push(req),Close:async()=>calls.push('closed'),ReleaseCapture:async()=>calls.push('released')}}};")
 page.goto(url);expect(page.locator('#capture-priority-field')).to_be_visible();expect(page.locator('header h1')).not_to_have_text('Import download');
 def tx(key):return page.evaluate("([l,k])=>ywdNextLocaleCopy[l].get(k)",[lang,key])
 expect(page.locator('header h1')).to_have_text(tx('Import download'));expect(page.locator('#capture-priority')).to_have_attribute('aria-label',tx('Download priority'));expect(page.locator('#capture-priority option[value="normal"]')).to_have_text(tx('Normal'));expect(page.locator('#capture-browser-fallback')).to_have_text(tx('Use browser download manager'))
 expect(page.locator('html')).to_have_attribute('data-review-mode','single')
 for selector in ('#select-visible','.review-filters','.files-table .check-col'):
  expect(page.locator(selector).first).to_be_hidden()
 if design=='v2':expect(page.locator('#review-search')).to_be_hidden()
 expect(page.locator('.file-size')).to_have_text('4.0 KB')
 expect(page.locator('.file-name')).to_have_text('Media');expect(page.locator('#directory')).to_have_text('C:/Collections/Waiting');expect(page.locator('#queue-picker option')).to_have_text('Media')
 expect(page.locator('#capture-folder-reset')).to_be_hidden()
 page.locator('#folder').click();expect(page.locator('#directory')).to_have_text('/new');expect(page.locator('#capture-folder-reset')).to_be_visible()
 page.locator('#capture-folder-reset').click();expect(page.locator('#directory')).to_have_text('C:/Collections/Waiting');expect(page.locator('#capture-folder-reset')).to_be_hidden()
 page.locator('#capture-priority').focus();expect(page.locator('#capture-priority')).to_be_focused();page.locator('#capture-priority').select_option('high')
 assert page.evaluate('calls.length')==0
 # Verify explicit fallback causes release, never confirmation; preserve selected value.
 page.locator('#capture-browser-fallback').click();page.wait_for_function("calls.length===2");assert page.evaluate('calls')==['released','closed'];assert page.locator('#capture-priority').input_value()=='high'
 assert page.locator('footer').evaluate('e=>e.getBoundingClientRect().bottom<=innerHeight+1')
 page.reload();expect(page.locator('#primary')).to_be_enabled();page.locator('#cancel').click()
 page.wait_for_function("calls.length===1");assert page.evaluate('calls')==['closed']
 page.reload();expect(page.locator('#primary')).to_be_enabled();page.locator('#primary').click()
 page.wait_for_function("calls.length===2")
 assert page.evaluate('calls[0].picked')==[0]
 assert page.evaluate('calls[0].action')=='start'
 assert page.evaluate('calls[0].directory')==''
 assert page.evaluate('calls[1]')=='closed'
 page.reload();expect(page.locator('#primary')).to_be_enabled()
 organization=page.locator('.next-folder-organization select')
 expect(organization).to_be_hidden();page.locator('.review-folder-options>summary').click()
 expect(organization).to_be_visible()
 organization.select_option('custom')
 page.locator('.next-folder-organization input').fill('../escape')
 expect(page.locator('#primary')).to_be_disabled()
 page.locator('.next-folder-organization input').fill('Audio')
 expect(page.locator('#primary')).to_be_enabled()
 expect(page.locator('.next-folder-organization p')).to_contain_text('Audio')
 assert page.evaluate('calls.length')==0
 page.locator('#primary').click();page.wait_for_function("calls.length===2")
 assert page.evaluate('calls[0].directory').replace('\\','/')=='C:/Collections/Waiting/Audio'
 assert page.evaluate('calls[0].picked')==[0]
 print('PASS native companion renderer',design,lang,page.viewport_size)

if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=ROOT/'native-review')) as server:
  Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   try:
    for design in ['original','v2']:
     for lang in ['fa','ar','de']:
      for width,height in [(500,400),(660,540),(800,560),(1024,690)]:
       p=browser.new_page(viewport={'width':width,'height':height});check(p,url,design,lang);p.close()
   finally:browser.close()
