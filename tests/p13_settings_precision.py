"""Renderer fixture, not packaged Windows or physical DPI evidence."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import BASE,PHASE2
from next_traffic_schedule_ui import SCHEDULE
import os,json
OUT=Path(os.environ['P13_SETTINGS_EVIDENCE']);OUT.mkdir(parents=True,exist_ok=True)
baseline=os.getenv('P13_SETTINGS_BASELINE')=='1';results=[]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for design in ('original','v2'):
   for theme in ('classic','cinema','light','cute','matrix','black'):
    for lang,w,h in [('en',1440,900),('fa',800,560)]:
     page=browser.new_page(viewport={'width':w,'height':h})
     page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+SCHEDULE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};window.go.main.App.BrowserSetupChoices=async()=>[{{id:'edge',name:'Microsoft Edge',installed:true,installMode:'guided-local'}}];")
     page.goto(f'http://127.0.0.1:{server.server_port}/?existing');expect(page.locator('[data-id=older]')).to_be_visible()
     key=f'{design}-{theme}-{lang}-{w}'
     page.evaluate('(theme)=>theme===\'classic\'?delete document.documentElement.dataset.theme:document.documentElement.dataset.theme=theme',theme)
     page.locator('[data-view=settings]').click();page.get_by_role('tab',name='Network' if design=='v2' else 'Connection',exact=True).click()
     profile=page.locator('#next-traffic-profiles');expect(profile).to_be_visible()
     page.evaluate('(l)=>window.ywdSetLanguage(l)',lang);page.wait_for_timeout(200)
     page.screenshot(path=OUT/f'{key}-network.png')
     networkTop=profile.bounding_box()['y'];scroll=page.locator('.settings-scroll');overflow=scroll.evaluate('e=>[e.scrollWidth,e.clientWidth]');assert overflow[0]<=overflow[1]+1, (key,overflow)
     sc=page.locator('#next-traffic-schedule-apply');sc.scroll_into_view_if_needed();expect(sc).to_be_in_viewport();page.screenshot(path=OUT/f'{key}-timed.png')
     page.evaluate("window.ywdSetLanguage('en')");page.get_by_role('tab',name='General',exact=True).click();page.get_by_role('button',name='Set up in browser').click()
     d=page.locator('#browser-setup-dialog[open]');expect(d).to_be_visible();expect(d.locator('#browser-setup-status')).to_have_text('Setup required.')
     page.evaluate('(l)=>window.ywdSetLanguage(l)',lang);page.wait_for_timeout(200)
     trigger=d.locator('.select-trigger[data-browser-brand=edge]');refresh=d.locator('#browser-setup-refresh');a,b=trigger.bounding_box(),refresh.bounding_box()
     page.screenshot(path=OUT/f'{key}-browser.png')
     if not baseline:
      assert abs(a['height']-b['height'])<=1,(key,a,b)
      assert abs(a['y']-b['y'])<=1,(key,a,b)
     d.locator('#browser-setup-guide').click();page.wait_for_timeout(150)
     expect(d.locator('#browser-setup-open')).to_be_visible()
     assert d.locator('.browser-setup-footer').bounding_box()['y']+d.locator('.browser-setup-footer').bounding_box()['height']<=h
     page.screenshot(path=OUT/f'{key}-manual.png')
     page.keyboard.press('Escape');expect(d).to_be_hidden();page.keyboard.press('Control+n')
     field=page.locator('#add-dialog[open] #add-url');expect(field).to_be_focused();page.wait_for_timeout(100)
     def focus():return field.evaluate('e=>{let s=getComputedStyle(e);return {border:s.borderColor,outline:s.outlineColor,offset:s.outlineOffset,width:s.outlineWidth,shadow:s.boxShadow}}')
     keyboard=focus();page.screenshot(path=OUT/f'{key}-add-tab.png')
     field.click();page.wait_for_timeout(100);pointer=focus();page.screenshot(path=OUT/f'{key}-add-pointer.png')
     if not baseline:assert keyboard['offset']=='-1px' and keyboard['width']=='2px' and pointer['width']=='0px' and pointer['shadow']=='none',(key,keyboard,pointer)
     results.append(dict(key=key,networkTop=networkTop,selector=a,refresh=b,keyboard=keyboard,pointer=pointer));page.close()
  browser.close()
(OUT/'report.json').write_text(json.dumps(results,indent=2));print('PASS',len(results))
