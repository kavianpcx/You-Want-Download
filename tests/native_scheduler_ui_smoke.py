"""Scheduler companion runs the same queue UI scripts as the app."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright

DIST=Path(__file__).resolve().parents[1]/'frontend'/'dist'
class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*_): pass
    def do_GET(self):
        if self.path!='/native-fixture':
            return super().do_GET()
        raw=(DIST/'index.html').read_text()
        raw=raw.replace('<script src="appearance.js"></script>','<link rel="stylesheet" href="queue-companion.css"><script src="queue-companion.js"></script><script src="appearance.js"></script>',1)
        self.send_response(200);self.send_header('Content-type','text/html');self.end_headers();self.wfile.write(raw.encode())

BRIDGE="""
const fixture={opened:[],closed:0,calls:[],queues:[{id:'later',name:'Later',concurrency:1}],items:[{id:'seed',fileName:'Paused file.zip',status:'paused'}]};
window.fixture=fixture;
window.runtime={EventsOn:()=>{}};
window.go={main:{App:{
  OpenQueueScheduler:async (...args)=>{fixture.opened.push(args);return true},
  State:async()=>({version:'test',items:[],settings:{segments:4,concurrency:3}}),
  WindowIsMaximised:async()=>false
},QueueSchedulerWindow:{
  Init:async()=>({queueId:'later',theme:'matrix',language:'en'}),
  Ready:async()=>{fixture.ready=true},
  Close:async()=>{fixture.closed++;document.documentElement.dataset.closed='yes'},
  Call: async (method,raw)=>{
    const args=JSON.parse(raw);
    fixture.calls.push([method,args]);
    if(method==='State')return JSON.stringify({value:{items:fixture.items,queues:fixture.queues,settings:{concurrency:3}}});
    if(method==='CreateQueue'){fixture.queues.push({name:args[0],id:'created',concurrency:args[1]});return '{"value":"created"}'}
    if(method==='AssignQueue'){fixture.items[0].queueId=args[0].queueId;fixture.items[0].queueHeld=true;return JSON.stringify({value:args[0].queueId})}
    if(method==='RemoveFromQueue'){delete fixture.items[0].queueId;return '{"value":null}'}
    if(method==='ScheduleQueueWindow'||method==='ScheduleQueueWeekly'||method==='RenameQueue'||method==='DeleteQueue'||method==='SetQueueConcurrency'||method==='SetQueueRetryLimit')return '{"value":null}'
    return '{"error":"Operation blocked"}';
  }
}}};
"""
with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=DIST)) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':860,'height':590})
        errors=[]
        page.on('pageerror',lambda e: errors.append(str(e)))
        page.add_init_script(BRIDGE)
        base=f'http://127.0.0.1:{server.server_port}'
        page.goto(base)
        page.get_by_role('button',name='Queues',exact=True).click()
        page.wait_for_function('fixture.opened.length===1')
        expect(page.locator('#queues-dialog')).not_to_be_visible()
        expect(page.locator('#downloads-screen')).to_be_visible()
        page.goto(base+'/native-fixture')
        manager=page.get_by_role('dialog',name='Queues',exact=True)
        expect(manager).to_be_visible()
        assert page.evaluate('fixture.ready && document.documentElement.dataset.theme==="matrix"')
        assert manager.bounding_box()['width']==860
        expect(page.locator('.shell')).to_be_hidden()
        manager.get_by_role('button',name='New queue').click()
        manager.get_by_role('textbox',name='Queue name').fill('Created native')
        manager.get_by_role('button',name='Create',exact=True).click()
        expect(manager.get_by_role('button',name='Created native',exact=True)).to_be_visible()
        manager.get_by_role('tab',name='Files in the queue').click()
        manager.get_by_role('button',name='Add downloads',exact=True).click()
        importer=page.get_by_role('dialog',name='Import downloads')
        importer.get_by_role('checkbox',name='Paused file.zip').check()
        importer.get_by_role('button',name='Import selected').click()
        expect(manager.get_by_role('row',name='Paused file.zip',exact=False)).to_be_visible()
        manager.get_by_role('button',name='Remove Paused file.zip from queue').click()
        expect(manager.get_by_role('row',name='Paused file.zip',exact=False)).to_have_count(0)
        manager.get_by_role('button',name='Close queues').click()
        expect(page.locator('html')).to_have_attribute('data-closed','yes')
        assert page.evaluate('fixture.closed===1')
        assert not errors,errors
    server.shutdown()
print('PASS: independent native route, reused queue UI create/import/remove, shared theme and child close')
