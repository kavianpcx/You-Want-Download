"""Exercise the same asset overlay and narrow native bridge as Properties."""
import json
import os
from functools import partial
from pathlib import Path
from http.server import ThreadingHTTPServer
from threading import Thread

from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import QuietHandler, BRIDGE

ROOT = Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
ERROR = 'Transfer error: ' + ('signedURL%2F' * 170)
EXAMPLE = {'id':'fixture','fileName':'test.zip', 'directory':'/downloads',
           'url':'https://example.test/test.zip','error':ERROR,'status':'error','downloaded':0}
BOOT = """
const example = %s;
window.go={main:{QueueSchedulerWindow:{
Init:async()=>({propertyId:'fixture',theme:'matrix',language:'en'}),
Ready:async()=>{},
Call:async(method,args)=> {
 if(method==='State') return JSON.stringify({value:{items:[example]}});
 if(method==='EditDownload'){
  const [id,edit]=JSON.parse(args);
  if(id!=='fixture') throw new Error('wrong id');
  window.savedName=edit.fileName;
  return JSON.stringify({value:id});
 }
 throw new Error('unexpected operation');
},
ChoosePropertyDirectory:async()=>'/new-folder',
Close:async()=>{window.didClose=true}
}}};""" % json.dumps(EXAMPLE)

def fits(element):
    expect(element).to_be_visible()
    assert element.evaluate('el => el.scrollWidth <= el.clientWidth + 1')

def run(browser, url):
    page = browser.new_page(viewport={'width':790,'height':500})
    errors=[]
    page.on('pageerror', lambda error:errors.append(str(error)))
    page.add_init_script(BRIDGE)
    page.goto(url+'?existing')
    page.evaluate('(message)=>{fixture.jobs.find(j=>j.id==="failed").error=message;fixture.emit()}', ERROR)
    page.get_by_text('Failed.zip',exact=True).click()
    fits(page.locator('#detail-error'))
    assert page.locator('#details').evaluate('el=>el.scrollWidth <= el.clientWidth+1')
    page.locator('#detail-properties').click()
    window=page.locator('#download-properties')
    assert window.evaluate("el=>el.open&&!el.matches(':modal')")
    fits(window.locator('#properties-last-error'))
    page.keyboard.press('Escape')
    expect(window).not_to_be_visible()
    assert not errors,errors
    page.close()

    page = browser.new_page(viewport={'width':350,'height':450})
    errors=[]
    page.on('pageerror', lambda error:errors.append(str(error)))
    page.add_init_script(BOOT)
    header='<script src="appearance.js"></script>'
    html=(ROOT/'index.html').read_text().replace(header,
        '<link rel="stylesheet" href="properties-companion.css"><script src="properties-companion.js"></script>'+header,1)
    for script in ('updates','browser-setup','paste','queues','startup-prompt'):
        html=html.replace(f'<script defer src="{script}.js"></script>','')
    page.route(url,lambda request:request.fulfill(body=html,content_type='text/html'))
    page.goto(url)
    window=page.locator('#download-properties')
    expect(window).to_be_visible()
    assert page.locator('html').get_attribute('data-theme')=='matrix'
    fits(window)
    fits(window.locator('#properties-last-error'))
    expect(page.locator('.app-menu')).to_be_hidden()
    css_drag=lambda element: element.evaluate("el=>getComputedStyle(el).getPropertyValue('--wails-draggable').trim()")
    assert css_drag(page.locator('#properties-form .dialog-head'))=='drag'
    assert css_drag(page.locator('#properties-close'))=='no-drag'
    page.locator('#properties-browse').click()
    expect(page.locator('#properties-folder')).to_have_value('/new-folder')
    page.locator('#properties-name').fill('new-name.zip')
    page.locator('#properties-save').click()
    page.wait_for_function('window.didClose===true&&window.savedName==="new-name.zip"')
    assert not errors,errors
    page.close()

if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            run(browser,f'http://127.0.0.1:{server.server_port}/')
            browser.close()
    print('PASS: Properties modeless fallback, wrapped diagnostics, and isolated companion edit/close')
