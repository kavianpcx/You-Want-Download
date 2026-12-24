from design_v2_dialogs import fixture,src
from everyday_ui_smoke import QuietHandler,BRIDGE
from playwright.sync_api import sync_playwright,expect
from http.server import ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
import os
d=Path(os.environ['SHOTS']);before=d.name=='before'
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=src)) as server,sync_playwright() as pw:
 Thread(target=server.serve_forever,daemon=True).start()
 b=pw.chromium.launch(executable_path=os.environ['CHROMIUM_EXECUTABLE'],args=['--no-sandbox'])
 def setup(script,w,h):
  p=b.new_page(viewport=dict(width=w,height=h),reduced_motion='reduce');p.set_default_timeout(3400)
  p.add_init_script(script);p.goto(f'http://127.0.0.1:{server.server_port}/?existing');p.evaluate('window.ywdStartupReady');return p
 def shot(label):
  p.wait_for_timeout(300);p.screenshot(path=d/(label+'.png'));print(label,flush=True)
 p=setup(BRIDGE.replace("queues:[]","queues:Array.from({length:12},(_,i)=>({id:String(i+1),name:`Queue ${i+1}`,concurrency:1}))")+"go.main.App.AssignQueue=async()=>fixture.calls.push(['assign']);go.main.App.InterfaceDesign=async()=>'v2';go.main.App.ConfirmInterfaceDesignReady=async()=>{};",800,560)
 row=p.locator('[data-id=older]').first;row.click();shot('compact-click')
 if not before:
  expect(p.locator('#details')).to_be_hidden()
  row.click(button='right')
  target=p.get_by_text('Add to queue…',exact=True).first
  target.click();drawer=p.locator('dialog.queue-context-assignment')
  expect(drawer).to_be_visible();shot('assignment')
  box=drawer.bounding_box();assert box['x']>=0 and box['y']>=0 and box['x']+box['width']<=800 and box['y']+box['height']<=560
  p.keyboard.press('Escape');expect(drawer).to_be_hidden()
  expect(row).to_be_focused()
  assert not p.evaluate("fixture.calls.some(c=>c[0]==='assign')")
  p.keyboard.press('Escape')
  row.press('Enter');expect(p.locator('#details')).to_be_visible();p.keyboard.press('Escape');expect(p.locator('#details')).to_be_hidden()
  p.set_viewport_size(dict(width=1440,height=900));row.click();expect(p.locator('#details')).to_be_visible()
  for speed in [50000,150000,300000]:
   p.wait_for_timeout(1100);p.evaluate('n=>{fixture.jobs[0].speed=n;fixture.emit()}',speed)
  shot('speed')
  assert p.locator('.daily-rate .v2-chart-line').get_attribute('d')
  p.set_viewport_size(dict(width=800,height=560));expect(p.locator('#details')).to_be_hidden();expect(row).to_have_attribute('aria-selected','true')
 p.close()
 for count in [1,2,14]:
  p=setup(fixture+f"test.queues=Array.from({{length:{count}}},(_,i)=>({{id:i?'q'+i:'q',name:'Queue '+(i+1),concurrency:2}}));",1440,900)
  p.locator('#open-named-queues').click();cards=p.locator('.queue-overview-card-open')
  expect(cards).to_have_count(count);shot('queues-'+str(count))
  if count==14:
   cards.first.click();shot('switcher')
   if not before:
    strip=p.locator('#v3-queue-strip');rect=strip.bounding_box()
    assert strip.evaluate('e=>e.scrollWidth>e.clientWidth')
    x=rect['x']+rect['width']*.7;y=rect['y']+rect['height']*.4
    p.mouse.move(x,y);p.mouse.down();p.mouse.move(x-160,y,steps=8);p.mouse.up()
    assert strip.evaluate('e=>e.scrollLeft>0')
    expect(strip.locator('button').first).to_have_attribute('aria-selected','true')
   tabs=p.locator('#v3-queue-strip button')
   tabs.first.focus()
   if not before:
    for _ in range(12):
     for key,idx in [('End',-1),('Home',0)]:
      p.keyboard.press(key)
      assert tabs.nth(idx).evaluate("e=>e===document.activeElement && e.getAttribute('aria-selected')==='true'"),key
    print('PASS 12 immediate End/Home cycles without refocusing')
   p.keyboard.press('End')
   expect(p.locator('#v3-queue-strip button').last).to_have_attribute('aria-selected','true')
   p.locator('#queue-start-enabled').check();p.locator('#queue-end-enabled').check();shot('once')
   p.locator('#queue-calendar-toggle').click();shot('calendar')
   if not before:
    p.locator('#queue-next-month').click()
    p.locator('#queue-calendar-days button').nth(3).click()
    p.locator('#queue-calendar-days button').nth(6).click()
    expect(p.locator('#queue-calendar')).to_be_hidden()
    p.locator('#queue-calendar-toggle').click();shot('range')
    expect(p.locator('#queue-calendar-days [data-range=inside]')).to_have_count(2)
    p.keyboard.press('Escape');p.locator('#queue-date-auto').click();assert not p.locator('#queue-date').input_value()
  p.close()
 b.close()
