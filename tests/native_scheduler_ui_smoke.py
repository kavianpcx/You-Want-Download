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
const fixture={concurrency:5,opened:[],closed:0,calls:[],resizes:[],queues:[],items:[{id:'seed',fileName:'Paused file.zip',status:'paused'}]};
window.fixture=fixture;
window.runtime={EventsOn:()=>{}};
window.go={main:{App:{
  OpenQueueScheduler:async (...args)=>{fixture.opened.push(args);return true},
  State:async()=>({version:'test',items:[],settings:{segments:4,concurrency:3}}),
  WindowIsMaximised:async()=>false
},QueueSchedulerWindow:{
  Init:async()=>({queueId:'',theme:'matrix',language:'en',compact:true}),
  SetCompact:async next=>fixture.resizes.push(next),
  Ready:async()=>{fixture.ready=true},
  Close:async()=>{fixture.closed++;document.documentElement.dataset.closed='yes'},
  Call: async (method,raw)=>{
    const args=JSON.parse(raw);
    fixture.calls.push([method,args]);
    if(method==='State')return JSON.stringify({value:{items:fixture.items.filter(job=>job.queueId),queues:fixture.queues,settings:{concurrency:fixture.concurrency}}});
    if(method==='QueueImportPage'){
      const [query,page]=args;
      const total=50000;
      const sample=fixture.items.filter(j=>j.status!=='completed'&&j.fileName.toLowerCase().includes(query));
      await new Promise(resolve=>setTimeout(resolve,130));
      if(query)return JSON.stringify({value:{items:sample,total:sample.length}});
      const items=Array.from({length:50},(_,i)=>({id:'extra-'+(page*50+i),fileName:'Archive-'+(page*50+i)+'.zip',status:'paused'}));
      if(!page&&sample.length)items[0]=sample[0];
      return JSON.stringify({value:{items,total}});
    }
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
        page.evaluate("window.openYwdQueues()")
        page.wait_for_function('fixture.opened.length===1')
        expect(page.locator('#queues-dialog')).not_to_be_visible()
        expect(page.locator('#downloads-screen')).to_be_visible()
        page.set_viewport_size({'width':416,'height':212})
        page.goto(base+'/native-fixture')
        manager=page.get_by_role('dialog',name='Queues',exact=True)
        expect(manager).to_be_visible()
        assert page.evaluate('fixture.ready && document.documentElement.dataset.theme==="matrix"')
        assert manager.bounding_box()['width']==416
        expect(manager.get_by_role('heading',name='No queues yet')).to_be_visible()
        expect(manager.get_by_role('button',name='New queue')).to_be_focused()
        assert page.evaluate('fixture.resizes.length===0')
        empty_capture=os.environ.get('QUEUE_EMPTY_SCREENSHOT')
        if empty_capture:
            manager.screenshot(path=empty_capture,animations='disabled')
        page.set_viewport_size({'width':310,'height':198})
        page.evaluate("window.ywdSetLanguage('fa')")
        expect(page.locator('#queues-dialog').get_by_role('heading',name='هنوز صفی ندارید')).to_be_visible()
        expect(page.locator('#queues-dialog').get_by_role('button',name='صف جدید')).to_be_visible()
        page.evaluate("window.ywdSetLanguage('en')")
        expect(page.locator('.shell')).to_be_hidden()
        manager.get_by_role('button',name='New queue').click()
        create_name=manager.get_by_role('textbox',name='Queue name')
        expect(create_name).to_be_focused()
        create_button=manager.get_by_role('button',name='Create',exact=True)
        assert create_button.bounding_box()['y']+create_button.bounding_box()['height']<=198
        create_name.fill('Created native')
        manager.get_by_role('button',name='Create',exact=True).click()
        expect(manager.get_by_role('button',name='Created native',exact=True)).to_be_visible()
        expect(manager.get_by_role('heading',name='No queues yet')).not_to_be_visible()
        page.wait_for_function('JSON.stringify(fixture.resizes)==="[false]"')
        page.set_viewport_size({'width':900,'height':650})
        manager.get_by_role('tab',name='Files in the queue').click()
        expect(manager.locator('#queue-global-limit')).to_have_text('App-wide limit: 5 simultaneous downloads.')
        page.evaluate("fixture.queues[0].concurrency=0;window.dispatchEvent(new Event('focus'))")
        expect(manager.locator('#queue-limit')).to_have_value('5')
        page.evaluate("fixture.concurrency=2;window.dispatchEvent(new Event('focus'))")
        expect(manager.locator('#queue-global-limit')).to_have_text('App-wide limit: 2 simultaneous downloads.')
        expect(manager.locator('#queue-limit')).to_have_value('2')
        manager.locator('#queue-limit').fill('6')
        expect(manager.locator('#queue-global-cap')).to_be_visible()
        page.evaluate("fixture.concurrency=4;window.dispatchEvent(new Event('focus'))")
        expect(manager.locator('#queue-global-limit')).to_have_text('App-wide limit: 4 simultaneous downloads.')
        expect(manager.locator('#queue-limit')).to_have_value('6')
        expect(manager.locator('#queue-save-limit')).to_be_enabled()
        manager.get_by_role('button',name='Add downloads',exact=True).click()
        importer=page.get_by_role('dialog',name='Import downloads')
        expect(importer.get_by_text('Loading downloads…')).to_be_visible()
        expect(importer.locator('#queue-existing-list li')).to_have_count(50)
        expect(importer.get_by_text('1 / 1000',exact=True)).to_be_visible()
        importer.get_by_role('button',name='Next page').click()
        expect(importer.get_by_role('checkbox',name='Archive-50.zip',exact=True)).to_be_visible()
        find=importer.get_by_role('searchbox',name='Find downloads')
        find.fill('no match')
        expect(importer.get_by_text('No matching downloads.')).to_be_visible()
        find.fill('paused file')
        expect(importer.locator('#queue-existing-list li')).to_have_count(1)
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
