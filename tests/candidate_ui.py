"""Focused production renderer checks with existing fixture bridges."""
from p13_media_focus_ui import BRIDGE,NEXT_BRIDGE,PHASE2,JOBS,FIXTURE,WIKI,ART,QuietHandler
from p13_playlist_context_ui import FIXTURE as BATCH, SCRIPT
from next_generation_ui import wait_js
from design_v2_dialogs import fixture
from playwright.sync_api import sync_playwright,expect
from http.server import ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
import os
ROOT=Path(__file__).resolve().parents[1]
out=Path(os.environ.get('SHOTS','shots'))
out.mkdir(exist_ok=True)
before=os.getenv('BASELINE')
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server,sync_playwright() as pw:
 Thread(target=server.serve_forever,daemon=True).start()
 browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
 for design,w,h,lang,theme in [('v2',1360,866,'en','classic'),('original',800,560,'fa','light'),('original',1360,866,'en','cinema'),('v2',800,560,'fa','matrix')]:
  for kind in os.getenv('KINDS','media,queue').split(','):
   p=browser.new_page(viewport=dict(width=w,height=h),reduced_motion='reduce')
   errors=[]
   p.on('pageerror',lambda e:errors.append(str(e)))
   p.set_default_timeout(4500)
   config=f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};"
   data=BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+FIXTURE+"""
const resolveSample=fixture.resolve;
fixture.resolve=(raw,token)=>{
 const reply=resolveSample(raw,token);
 reply.result.creator='Fixture creator';
 for(const f of reply.result.formats)if(f.extension==='webm'){f.videoCodec='VP9';f.audioCodec='Opus'}
 return reply;
};
""" if kind=='media' else fixture+"""
test.queues=[{id:'q0',name:'Night transfers',concurrency:1,weeklySchedule:{localTime:'22:00',endLocalTime:'06:00',weekdays:[1,2,3,4,5],timeZone:'UTC'}}];
test.items=[{...test.items[0],id:'file-0',fileName:'Sample.zip',queueId:'q0',queuePosition:1,status:'held',queueHeld:true}];
"""
   if kind=='playlist':data=BRIDGE+NEXT_BRIDGE+PHASE2+BATCH+SCRIPT
   p.add_init_script(data+config)
   p.goto(f'http://127.0.0.1:{server.server_port}/?existing')
   p.evaluate('window.ywdStartupReady')
   p.evaluate("([l,t])=>{document.documentElement.dataset.theme=t;window.ywdSetLanguage(l)}",[lang,theme])
   if kind=='playlist':
    expect(p.locator('[data-id=older]')).to_be_visible()
    p.locator('#new-download').click()
    p.locator('#add-url').fill('https://www.youtube.com/playlist?list=10')
    p.locator('#paste-start').click()
    expect(p.locator('.next-batch-row')).to_have_count(10)
    edit=p.locator('.next-batch-playlist-selection button:visible').last
    edit.click()
    scope='#add-dialog'
    if before:p.locator('.next-batch-inspector .next-batch-options:visible summary').first.click()
   elif kind=='media':
    expect(p.locator('[data-id=older]')).to_be_visible()
    p.evaluate('art=>fixture.art=art',ART)
    p.locator('#new-download').click()
    p.locator('#add-url').fill(WIKI)
    p.locator('#paste-start').click()
    expect(p.locator('#next-media-results')).to_be_visible()
    scope='#add-dialog'
   else:
    p.locator('#open-named-queues').click()
    p.locator('.queue-overview-card-open').first.click()
    if p.locator('#queue-tab-schedule').is_visible():
     p.locator('#queue-tab-schedule').click()
     p.keyboard.press('Escape')
     expect(p.locator('#queue-files-panel')).to_be_visible()
     p.locator('#queue-tab-schedule').click()
    expect(p.locator('#queue-timeline')).to_be_visible()
    scope='#queues-dialog'
   p.wait_for_timeout(300)
   label=f'{design}-{kind}-{lang}-{w}'
   p.screenshot(path=out/(label+'.png'))
   print(label,p.locator(scope).evaluate("e=>[e.clientWidth,e.scrollWidth,e.clientHeight,e.scrollHeight]"),errors,flush=True)
   assert not errors
   assert p.locator(scope).evaluate("e=>e.scrollWidth<=e.clientWidth+1&&e.getBoundingClientRect().bottom<=innerHeight+1")
   if not before:
    if kind=='playlist':
     radios=p.locator('[name=batch-quality]')
     expect(radios).to_have_count(6)
     p.locator('[name=batch-type][value=audio-only]').check()
     expect(p.locator('[name=batch-quality][value=strict1080]')).to_be_disabled()
     p.locator('[name=batch-type][value=video-audio]').check()
     p.locator('[name=batch-quality][value=strict1080]').check()
     wait_js(p,'fixture.requests.at(-1)?.req.exactHeight===1080')
     assert not p.evaluate('fixture.confirmed.length')
    elif kind=='media':
     quality=p.locator('#next-media-quality-choices')
     picker=p.locator('#next-media-container-choices')
     expect(picker).to_have_value('webm480')
     expect(quality.locator('input')).to_have_count(2)
     quality.locator('input[value="240p"]').check()
     expect(p.locator('#next-media-format')).to_have_value('low')
     expect(picker).to_be_hidden()
     quality.locator('input[value="480p"]').check()
     picker.select_option('original')
     expect(p.locator('#next-media-format')).to_have_value('original')
     expect(p.locator('#next-media-filename-preview')).to_have_text('Controlled.ogv')
     p.locator('#next-media-contents-choices [role=radio]').last.click()
     expect(p.locator('#next-media-format')).to_have_value('audio1')
     p.locator('#next-media-contents-choices [role=radio]').first.click()
     expect(picker).to_have_value('original')
     assert not p.evaluate("fixture.calls.some(c=>c[0]==='confirmed-phase2-media')")
     p.locator('#next-media-download').click()
     wait_js(p,"fixture.calls.some(c=>c[0]==='confirmed-phase2-media'&&c[2]==='original')")
    else:
     expect(p.locator('.scheduler-weekdays input')).to_have_count(7)
     presets=p.locator('.queue-day-presets button')
     presets.last.click()
     expect(p.locator('.scheduler-weekdays input:checked')).to_have_count(7)
     presets.nth(1).click()
     assert p.locator('.scheduler-weekdays input:checked').evaluate_all('es=>es.map(e=>e.value)')==['0','6']
     handle=p.locator('.queue-timeline-marker[data-event=start]')
     handle.press('Shift+ArrowRight')
     if design=='v2':
      expect(handle).to_be_focused()
      expect(handle).to_be_in_viewport()
      p.screenshot(path=out/(label+'-focused.png'))
     expect(handle).to_have_attribute('aria-valuenow','1335')
     expect(p.locator('#queue-set')).to_be_enabled()
     p.screenshot(path=out/(label+'-draft.png'))
     if design=='v2':
      scroll=p.locator('.v2-queue-schedule-scroll')
      scroll.focus()
      scroll.press('End')
      p.wait_for_timeout(400)
      assert scroll.evaluate("e=>e.scrollHeight-e.scrollTop-e.clientHeight<=2 && e.getBoundingClientRect().bottom<=document.querySelector('#queue-schedule-actions').getBoundingClientRect().top+1")
      p.locator('#queue-set').focus()
      expect(p.locator('#queue-set')).to_be_in_viewport()
      p.screenshot(path=out/(label+'-end.png'))
     p.locator('#queue-set').press('Enter')
     wait_js(p,"test.calls.some(c=>c[0]==='weekly'&&c[2].localTime==='22:15'&&c[2].weekdays.join()==='0,6')")
    assert not errors,errors
   p.close()
 browser.close()
