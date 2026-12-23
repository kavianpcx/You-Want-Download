"""Renderer-only check of progressive rule/setup/preferences, no real external setup."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,json
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('YWD_NEXT_SCREENSHOTS','/tmp/ywd-v3-progressive'));OUT.mkdir(parents=True,exist_ok=True)
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for design in ('original','v2'):
   p=b.new_page(viewport={'width':800,'height':560})
   p.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+f"""
   window.go.main.App.InterfaceDesign=async()=>'{design}';
   window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};
   window.go.main.App.BrowserSetupChoices=async()=>[{{id:'edge',name:'Microsoft Edge',installed:true,installMode:'guided-local',page:'edge://extensions'}}];
   window.go.main.App.SetupBrowserExtension=async()=>{{window.prepared=true;return {{state:'manual-required',directory:'/fixture/'+'long-path-'.repeat(30),page:'edge://extensions',nativeHandoff:true}}}};
   window.go.main.App.BrowserSetupStatus=async()=>({{registered:!!window.prepared,connected:false}});
   """)
   p.goto(f'http://127.0.0.1:{server.server_port}/?existing')
   expect(p.locator('[data-id=older]')).to_be_visible()
   p.locator('[data-view=settings]').click();p.locator('[data-settings-tab=downloads]').click()
   timing=p.locator('#v3-default-download-timing');expect(timing).to_have_value('now')
   for width,height in ((1440,900),(800,560)):
    p.set_viewport_size({'width':width,'height':height})
    r=timing.bounding_box();assert r['width']>=145 and r['x']+r['width']<=width+1,(design,width,r)
    p.screenshot(path=str(OUT/f'{design}-timing-{width}.png'))
    for theme in ('classic','cinema','light','cute','matrix','black'):
     # Scope: real renderer CSS per theme, not a native Windows or persisted theme claim.
     p.evaluate("(theme)=>document.documentElement.dataset.theme=theme",theme)
     p.wait_for_timeout(350)
     style=timing.evaluate("""el=>{
       const s=getComputedStyle(el),lum=rgb=>rgb.match(/[0-9.]+/g).slice(0,3).map(Number)
        .map(n=>n/255).map(n=>n<=.04045?n/12.92:((n+.055)/1.055)**2.4)
        .reduce((sum,n,i)=>sum+n*[.2126,.7152,.0722][i],0);
       const colors=[lum(s.color),lum(s.backgroundColor)].sort((a,b)=>a-b);
       return {color:s.color,background:s.backgroundColor,scheme:s.colorScheme,
               contrast:(colors[1]+.05)/(colors[0]+.05)}
     }""")
     print('TIMING-CONTRAST',design,theme,width,style,flush=True)
     p.screenshot(path=str(OUT/f'{design}-timing-{theme}-{width}.png'))
     assert style['contrast']>=4.5,(design,theme,width,style)
     if theme=='light':assert style['scheme']=='light',(design,theme,width,style)
    p.evaluate("delete document.documentElement.dataset.theme")
   timing.select_option('list')
   assert p.evaluate("localStorage.getItem('ywd.v3.defaultDownloadTiming')")=='list'
   p.reload();expect(p.locator('[data-id=older]')).to_be_visible()
   p.locator('[data-view=settings]').click();p.locator('[data-settings-tab=downloads]').click();expect(timing).to_have_value('list')
   timing.select_option('now')
   p.locator('[data-settings-tab=general]').click();p.get_by_role('button',name='Set up in browser').click()
   d=p.locator('#browser-setup-dialog')
   # Explicit manual expansion on prepared fixture; never claim connection.
   d.get_by_role('button',name='Manual setup',exact=True).click()
   d.get_by_role('button',name='Set up extension').click()
   expect(d.locator('#browser-setup-directory')).to_have_value('/fixture/'+'long-path-'*30)
   expect(d.locator('#browser-setup-directory')).to_have_attribute('title','/fixture/'+'long-path-'*30)
   body=d.locator('.browser-setup-body');button=d.locator('#browser-setup-open');expect(button).to_be_visible()
   for height in (560,440):
    p.set_viewport_size({'width':800,'height':height})
    body.evaluate('e=>e.scrollTop=e.scrollHeight')
    rect=button.bounding_box();print(design,height,rect,d.bounding_box(),body.bounding_box(),d.locator('.browser-setup-content').evaluate("e=>({height:getComputedStyle(e).height,maxHeight:getComputedStyle(e).maxHeight,minHeight:getComputedStyle(e).minHeight,display:getComputedStyle(e).display,box:getComputedStyle(e).boxSizing})"),body.evaluate("e=>({flex:getComputedStyle(e).flex,minHeight:getComputedStyle(e).minHeight})"),flush=True);assert rect['y']+rect['height']<=height+1
    assert button.evaluate('e=>{const r=e.getBoundingClientRect();return e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))}')
    p.screenshot(path=str(OUT/f'{design}-expanded-{height}.png'))
   assert 'verified' not in d.locator('#browser-setup-status').inner_text().lower() or 'not yet verified' in d.locator('#browser-setup-status').inner_text().lower()
   p.close();print('PASS',design,'timing preference restart, manual setup footer hittable')
  b.close()
