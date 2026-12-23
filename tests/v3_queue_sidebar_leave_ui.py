from functools import partial
from http.server import ThreadingHTTPServer
from threading import Thread
from pathlib import Path
import os,json
from playwright.sync_api import sync_playwright,expect
from design_v2_dialogs import root, fixture, Handler
with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=root/'frontend'/'dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  br=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for mode in ('original','v2'):
   page=br.new_page(viewport={'width':800,'height':560},reduced_motion='reduce')
   page.add_init_script(fixture+"""
   app.InterfaceDesign=async()=>'original';
   test.items=[...Array.from({length:6},(_,i)=>({...test.items[0],id:'dense-'+i,fileName:'File '+(i+1)+'.zip',queueId:'q',queuePosition:i+1,status:'paused',queueHeld:true}))];
   test.queues[0].weeklySchedule={localTime:'08:30',endLocalTime:'14:00',weekdays:[5],timeZone:'UTC'};
   """.replace("'original'", repr(mode)))
   page.goto(f'http://127.0.0.1:{server.server_port}/');page.evaluate('window.ywdStartupReady')
   page.locator('#open-named-queues').click();page.locator('.queue-overview-card-open').first.click()
   page.get_by_role('tab',name='Schedule').click()
   start=page.get_by_role('textbox',name='Start time',exact=True)
   start.fill('23:15')
   prompt=page.locator('#v3-queue-leave-prompt')
   sidebar=page.locator('.nav-btn[data-view=all]')
   sidebar.click()
   expect(prompt).to_be_visible()
   prompt.get_by_role('button',name='Cancel').click()
   expect(prompt).to_be_hidden();expect(start).to_have_value('23:15')
   sidebar.click();expect(prompt).to_be_visible()
   prompt.get_by_role('button',name='Discard').click()
   expect(page.locator('#downloads-screen')).to_be_visible()
   assert page.evaluate("!test.calls.some(c=>['weekly','window'].includes(c[0]))")
   page.locator('#open-named-queues').click();page.locator('.queue-overview-card-open').first.click()
   page.get_by_role('tab',name='Schedule').click();expect(start).to_have_value('08:30')
   start.fill('10:15');sidebar.click();expect(prompt).to_be_visible()
   prompt.get_by_role('button',name='Save schedule').click()
   expect(page.locator('#downloads-screen')).to_be_visible()
   assert page.evaluate("test.calls.at(-1)[0]==='weekly' && test.calls.at(-1)[1]==='q' && test.calls.at(-1)[2].localTime==='10:15'")
   print(mode,'PASS direct sidebar navigation: Cancel preserves draft, Discard leaves without mutation, Save persists exact selected queue before navigation')
   page.close()
  br.close()
