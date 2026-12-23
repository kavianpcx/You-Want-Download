"""Focused same-session Mini Mode renderer fixture. Native geometry is a separate Windows check."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]/"frontend/dist"
HTML="""<!doctype html><meta charset=utf-8><html data-theme=classic>
<link rel=stylesheet href=/styles.css><link rel=stylesheet href=/theme-tokens.css>
<link rel=stylesheet href=/design-v2.css><link rel=stylesheet href=/application-brand.css>
<link rel=stylesheet href=/mini-mode.css>
<body><main id=ordinary>Main Downloads</main><script>
window.calls=[];window.compactCalls=[];
window.go={main:{App:{
 SetMiniMode:async(enabled,pin)=>{calls.push(['mode',enabled,pin]);return {enabled,alwaysOnTop:pin}},
 SetMiniModePin:async(pin)=>{calls.push(['pin',pin]);return {enabled:true,alwaysOnTop:pin}},
 SetMiniModeCompact:async(compact)=>{window.compactCalls.push(compact);return {enabled:true}},
 Pause:async(id)=>{calls.push(['pause',id]);fixture[0].status='paused';ywdMiniUpdate(fixture,true)},
 Resume:async(id)=>{calls.push(['resume',id]);fixture[0].status='downloading';ywdMiniUpdate(fixture,true)}
}}};
window.fixture=[{id:'one',fileName:'Film – archive with a very long name.zip',status:'downloading',total:100,downloaded:35,speed:1048576},{id:'two',fileName:'Queued in schedule',status:'paused',queueHeld:true,total:10,downloaded:0,speed:0},{id:'three',fileName:'Second download',status:'downloading',total:100,downloaded:20,speed:524288}];
</script><script src=/mini-mode.js></script></body>""".encode()
class Handler(SimpleHTTPRequestHandler):
 def do_GET(self):
  if self.path=='/mini-test':
   self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(HTML)
  else:super().do_GET()
 def log_message(self,*_):pass

def run():
 server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(ROOT)))
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  page=browser.new_page(viewport={'width':344,'height':204})
  page.goto(f'http://127.0.0.1:{server.server_port}/mini-test')
  panel=page.locator('#mini-mode-panel')
  expect(panel).to_be_hidden()
  assert page.evaluate('ywdMiniRestore()') is True
  assert page.evaluate('calls')==[]
  page.evaluate('ywdMiniUpdate(fixture,false)')
  assert page.evaluate('ywdMiniOpen()') is True
  expect(panel).to_be_visible()
  expect(page.locator('#mini-speed')).to_have_text('—')
  expect(page.locator('#mini-message')).to_contain_text('Loading')
  expect(page.locator('#mini-action')).to_be_hidden()
  page.evaluate('ywdMiniUpdate(fixture,true)')
  expect(page.locator('#mini-speed')).to_have_text('1.5 MiB/s')
  expect(page.locator('#mini-active')).to_have_text('2 active')
  expect(page.locator('#mini-percent')).to_have_text('35%')
  capture=os.environ.get('YWD_MINI_EVIDENCE')
  for design in ('original','v2'):
   for theme in ('classic','cinema','light','cute','matrix','black'):
    page.evaluate("([design,theme])=>{document.documentElement.dataset.interfaceDesign=design;document.documentElement.dataset.theme=theme}",[design,theme])
    assert page.evaluate("""() => {
     const within=e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&r.right<=innerWidth+1&&r.bottom<=innerHeight+1&&r.top>=0&&r.left>=0};
     return within(document.querySelector('#mini-restore'))&&within(document.querySelector('#mini-action'))&&
      document.querySelector('#mini-mode-panel').scrollWidth<=innerWidth&&document.querySelector('.mini-content').scrollHeight<=document.querySelector('.mini-content').clientHeight+1
    }"""),(design,theme)
    if capture:page.screenshot(path=str(Path(capture)/f'{design}-{theme}.png'))
  page.get_by_role('button',name='Pause').click()
  expect(page.get_by_role('button',name='Resume')).to_be_visible()
  expect(page.locator('#mini-active')).to_have_text('1 active')
  page.get_by_role('button',name='Resume').click()
  expect(page.get_by_role('button',name='Pause')).to_be_visible()
  page.get_by_role('button',name='Always on top').click()
  expect(page.get_by_role('button',name='Always on top')).to_have_attribute('aria-pressed','true')
  page.get_by_role('button',name='Restore main window').click()
  expect(panel).to_be_hidden()
  expect(page.locator('#ordinary')).to_be_visible()
  assert page.evaluate('calls')==[['mode',True,False],['pause','one'],['resume','one'],['pin',True],['mode',False,False]]
  assert page.evaluate('ywdMiniRestore()') is True
  assert len(page.evaluate('calls'))==5
  # A browser link may request a main-window restore while pin is pending.
  # The restore must await the native pin result, not return while tiny.
  assert page.evaluate('ywdMiniOpen()') is True
  page.evaluate("window.go.main.App.SetMiniModePin=async pin=>{calls.push(['pin',pin]);return await new Promise(resolve=>window.releasePin=()=>resolve({enabled:true,alwaysOnTop:pin}))}; true")
  page.get_by_role('button',name='Always on top').click()
  page.wait_for_function('typeof releasePin==="function"')
  page.evaluate("window.restorePromise=ywdMiniRestore(); true")
  expect(panel).to_be_visible()
  assert page.evaluate("releasePin(); restorePromise") is True
  expect(panel).to_be_hidden()
  assert page.evaluate('calls.slice(-3)')==[['mode',True,False],['pin',True],['mode',False,False]]
  # IPC may resolve before the actual job snapshot. Keep the action disabled
  # through identical updates; only the authoritative state enables Resume.
  assert page.evaluate('ywdMiniOpen()') is True
  page.evaluate("Object.assign(fixture[0],{status:'downloading',total:null,downloaded:100});ywdMiniUpdate(fixture,true)")
  expect(page.locator('#mini-progress')).to_be_visible();expect(page.locator('#mini-percent')).to_have_text('Size unknown')
  assert page.locator('#mini-progress').get_attribute('value') is None
  page.evaluate("window.go.main.App.Pause=async id=>calls.push(['delayed-pause',id]);true")
  page.get_by_role('button',name='Pause').click();expect(page.get_by_role('button',name='Pause')).to_be_disabled()
  page.evaluate("ywdMiniUpdate(fixture,true);document.getElementById('mini-action').click()")
  expect(page.get_by_role('button',name='Pause')).to_be_disabled();assert page.evaluate("calls.filter(c=>c[0]==='delayed-pause').length")==1
  page.evaluate("fixture[0].status='paused';ywdMiniUpdate(fixture,true)")
  expect(page.get_by_role('button',name='Resume')).to_be_enabled();expect(page.locator('#mini-progress')).to_be_hidden()
  assert page.evaluate('ywdMiniRestore()') is True
  # Idle should not repeat inactivity, but actual failures remain visible.
  assert page.evaluate('ywdMiniOpen()') is True
  page.evaluate("ywdMiniUpdate([],true);window.go.main.App.SetMiniModePin=async()=>{throw Error('Pin unavailable')};true")
  expect(page.locator('#mini-message')).to_be_empty()
  expect(page.locator('#mini-idle')).to_have_text('No active downloads · 0 B/s')
  expect(page.locator('.mini-summary')).to_be_hidden()
  assert page.evaluate('compactCalls')==[True]
  page.set_viewport_size({'width':344,'height':112})
  assert page.evaluate("document.querySelector('.mini-content').scrollHeight<=document.querySelector('.mini-content').clientHeight+1")
  page.evaluate("ywdMiniUpdate([],true);ywdMiniUpdate([],true)")
  assert page.evaluate('compactCalls')==[True],'No repeated geometry request for an idle progress update'
  page.get_by_role('button',name='Always on top').click()
  expect(page.locator('#mini-message')).to_be_visible()
  expect(page.locator('#mini-message')).to_have_text('Pin unavailable')
  page.evaluate("fixture[0].status='downloading';ywdMiniUpdate(fixture,true);ywdMiniUpdate(fixture,true)")
  page.wait_for_function('compactCalls.length===2')
  assert page.evaluate('compactCalls')==[True,False]
  page.set_viewport_size({'width':344,'height':204})
  expect(page.locator('#mini-action')).to_be_visible()
  assert page.evaluate('ywdMiniRestore()') is True
  browser.close()
 server.shutdown()
 print('PASS: Mini Mode explicit entry, incomplete-history status, 12 themed 344x204 layouts, scoped pause/resume, pin, restore, indeterminate active unknown-size, delayed IPC event, idempotent ordinary Add restore')
if __name__=='__main__':run()
