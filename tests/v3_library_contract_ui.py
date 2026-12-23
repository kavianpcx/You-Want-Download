"""Renderer only: logical library, exclusive waiting/paused and real V2 status."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
ROOT=Path(__file__).resolve().parents[1]
SEED=r"""
fixture.jobs=Array.from({length:52},(_,i)=>({id:'paused-'+i,fileName:'Paused '+i+'.zip',status:'paused',url:'https://fixture.example/paused/'+i,total:1000,downloaded:0,speed:0}));
fixture.jobs.push({id:'ready',fileName:'Ready.zip',status:'paused',queueHeld:true,url:'https://fixture.example/ready',total:1000,downloaded:0,speed:0},{id:'active',fileName:'Active.zip',status:'downloading',url:'https://fixture.example/active',total:1000,downloaded:10,speed:1000000},{id:'source',fileName:'temporary-source.webm',status:'completed',url:'https://fixture.example/source',total:1000,downloaded:1000,publicMedia:true,mediaIdentity:'verified-source'});
fixture.mediaJobs=[{id:'completed-parent',title:'Processed recording',destination:'/safe/Recording.mp3',state:'completed',receipt:{sizeBytes:750},children:[{id:'source',identity:'verified-source',state:'completed'}]}];
Object.assign(go.main.App,{ListMediaJobs:async()=>fixture.mediaJobs,StartDownloadFirst:async(id,force)=>{fixture.calls.push(['start-held',id,force]);const j=fixture.jobs.find(j=>j.id===id);j.queueHeld=false;j.status='downloading';fixture.emit();return true;}});
"""
def run(p,url,mode):
 p.add_init_script(BRIDGE+NEXT_BRIDGE+SEED+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{mode}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 p.goto(url+'?existing')
 expect(p.locator('#cnt-all')).to_have_text('55')
 for scope,n in [('downloading',1),('queued',1),('paused',52),('completed',1)]:expect(p.locator('#cnt-'+scope)).to_have_text(str(n))
 expect(p.locator('[data-id=source]')).to_have_count(0)
 expect(p.locator('[data-view=media]')).to_have_count(0)
 if mode=='v2':
  expect(p.locator('.v2-global-active')).to_have_text('1 active')
  expect(p.locator('.v2-global-waiting')).to_contain_text('1 queued')
  expect(p.locator('.v2-global-waiting')).to_contain_text('52 Paused')
  expect(p.locator('.v2-global-speed')).to_be_visible()
  expect(p.locator('.v2-global-speed')).not_to_contain_text('0 B/s')
  assert p.locator('#download-list').bounding_box()['y']<=145
  expect(p.locator('.v2-quiet-search')).to_be_hidden()
 p.locator('[data-view=queued]').click()
 expect(p.locator('#download-list .download-row')).to_have_count(1)
 expect(p.locator('[data-id=ready]')).to_contain_text('Ready to start')
 expect(p.locator('[data-id=ready]').get_by_role('button',name='Start Ready.zip')).to_be_visible()
 p.locator('[data-id=ready]').get_by_role('button',name='Start Ready.zip').click()
 expect(p.locator('#cnt-queued')).to_have_text('0')
 assert p.evaluate("fixture.calls.filter(c=>c[0]==='start-held')")==[['start-held','ready',False]]
 p.locator('[data-view=paused]').click();assert p.evaluate('visibleDownloads().length')==52;expect(p.locator('[data-id=paused-0]')).to_be_visible();p.locator('#download-list').evaluate('e=>{e.scrollTop=e.scrollHeight}');expect(p.locator('[data-id=paused-51]')).to_be_visible()
 p.locator('[data-view=completed]').click();expect(p.locator('#download-list .download-row')).to_have_count(1)
 expect(p.locator('[data-id="media-output:completed-parent"]')).to_be_visible()
 expect(p.locator('[data-id=source]')).to_have_count(0)
 p.locator('[data-view=error]').click()
 expect(p.get_by_role('heading',name='No failed downloads')).to_be_visible()
 expect(p.get_by_text('No other file transfers',exact=True)).to_have_count(0)
 p.keyboard.press('Control+f')
 if mode=='v2':
  expect(p.get_by_role('combobox',name='Search or paste a link')).to_be_visible()
 else:expect(p.locator('#search')).to_be_focused()
 print('PASS',mode,'55 logical outputs, exclusive paused/held slots, projected completed, one explicit same-ID Start, no source duplicate')
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for mode in ('original','v2'):
   p=b.new_page(viewport={'width':800,'height':560});run(p,f'http://127.0.0.1:{server.server_port}/',mode);p.close()
  b.close()
