"""Renderer geometry and draft isolation; packaged native tests run separately."""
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
  page=br.new_page(viewport={'width':800,'height':560},reduced_motion='reduce')
  page.add_init_script(fixture+"""
  app.InterfaceDesign=async()=>'original';
  test.items=[...Array.from({length:6},(_,i)=>({...test.items[0],id:'dense-'+i,fileName:'File '+(i+1)+'.zip',queueId:'q',queuePosition:i+1,status:'paused',queueHeld:true}))];
  test.queues[0].weeklySchedule={localTime:'08:30',endLocalTime:'14:00',weekdays:[5],timeZone:'UTC'};
  """)
  page.goto(f'http://127.0.0.1:{server.server_port}/');page.evaluate('window.ywdStartupReady')
  page.locator('#open-named-queues').click();page.locator('.queue-overview-card-open').first.click()
  page.get_by_role('tab',name='Files in the queue').click()
  geometry=page.evaluate("""()=>{const clip=document.querySelector('.scheduler-grid').getBoundingClientRect(), footer=document.querySelector('.scheduler-footer').getBoundingClientRect(), rows=[...document.querySelectorAll('#queue-jobs tr[data-queue-member]')].map(e=>{const r=e.getBoundingClientRect();return [r.y,r.bottom]});return {clip:[clip.y,clip.bottom],footer:footer.y,rows,complete:rows.filter(r=>r[0]>=clip.y&&r[1]<=Math.min(clip.bottom,footer.y)+.5).length}}""");print(json.dumps(geometry));assert geometry['complete']>=5
  path=os.getenv('YWD_QUEUE_DENSITY_SCREENSHOT')
  if path:page.screenshot(path=path)
  page.get_by_role('tab',name='Schedule').click()
  start=page.get_by_role('textbox',name='Start time',exact=True)
  start.fill('23:15')
  expect(start).to_have_value('23:15');expect(page.locator('#queue-draft-status')).to_have_text('Unsaved schedule changes')
  picker=page.get_by_role('combobox',name='Select queue',exact=True)
  prompt=page.locator('#v3-queue-leave-prompt')
  picker.select_option('office');expect(prompt).to_be_visible();expect(picker).to_have_value('q')
  prompt.get_by_role('button',name='Cancel').click();expect(picker).to_be_focused()
  expect(start).to_have_value('23:15');expect(page.locator('.queue-saved-value')).to_contain_text('08:30')
  assert page.evaluate("!test.calls.some(c=>['weekly','window'].includes(c[0]))")
  picker.select_option('office');expect(prompt).to_be_visible()
  prompt.get_by_role('button',name='Discard').click();expect(picker).to_have_value('office')
  picker.select_option('q');expect(picker).to_have_value('q')
  expect(start).to_have_value('08:30');expect(page.locator('.queue-saved-value')).to_contain_text('08:30')
  start.fill('25:99');expect(page.locator('#queue-set')).to_be_disabled()
  start.fill('22:00');start.press('Shift+ArrowUp');expect(start).to_have_value('22:15')
  page.locator('#queue-start-enabled').uncheck();page.locator('#queue-end-enabled').uncheck()
  expect(page.locator('#queue-set')).to_be_enabled()
  page.locator('#queue-set').click()
  expect(page.locator('.queue-saved-value')).to_have_text('Manual')
  assert page.evaluate("test.calls.at(-1).join('|')==='window|q||' && test.items.every(i=>i.queueHeld)")
  print('PASS queue draft isolation, invalid time, exact HH:mm keyboard adjustment, both-off true clear and held jobs unchanged')
  br.close()
