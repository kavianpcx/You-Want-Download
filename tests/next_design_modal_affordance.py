"""Actual Next preset/rule dialogs in renderer; no native Windows/DPI claim."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,json,re
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
ROOT=Path(os.environ.get('YWD_NEXT_TEST_ROOT',Path(__file__).resolve().parents[1]))
CAP=Path(os.environ.get('YWD_NEXT_SCREENSHOTS','next-modal-affordance-evidence'));CAP.mkdir(parents=True,exist_ok=True)
def rgb(s):
    v=[float(x) for x in re.findall(r'[\d.]+',s)]
    return [x*255 for x in v[:3]] if s.startswith('color(srgb') else v[:3]
def lum(s):
    a=[x/255 for x in rgb(s)]
    return sum(k*(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4) for k,x in zip([.2126,.7152,.0722],a))
def contrast(a,b):
    v=sorted([lum(a),lum(b)])
    return (v[1]+.05)/(v[0]+.05)
results=[]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
    for design in ('original','v2'):
      p=browser.new_page(viewport={'width':1440,'height':900})
      p.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
      p.goto(f'http://127.0.0.1:{server.server_port}/?existing')
      expect(p.locator('[data-id=older]')).to_be_visible()
      for modal in ['preset','rule']:
       if modal=='preset':
        p.locator('.nav-btn[data-view=settings]').click();p.locator('[data-settings-tab=downloads]').click();presets=p.locator('#next-media-presets');presets.locator('summary').click();presets.get_by_role('button',name='New preset').click()
       else:
        p.locator('[data-view=collections]').click();p.get_by_role('button',name='Smart rules').click();p.locator('#next-rules-panel').get_by_role('button',name='New rule').click()
       d=p.locator('dialog.next-dialog[open]');expect(d).to_be_visible()
       if modal=='rule':
        d.get_by_role('combobox',name='Add condition').select_option('minimum');d.get_by_role('combobox',name='Add condition').select_option('maximum');d.get_by_role('combobox',name='Add action').select_option('priority')
       elif modal=='preset': d.locator('summary',has_text='Edit naming').click()
       for t in ['classic','cinema','light','cute','matrix','black']:
        p.evaluate("(t)=>document.documentElement.dataset.theme=t",t)
        p.wait_for_timeout(350)
        for w,h in [(1440,900),(800,560)]:
         p.set_viewport_size({'width':w,'height':h})
         # Record unfocused geometry and actual computed colors for every
         # visible editable field, not disabled/hidden/toggle controls.
         d.get_by_role('button',name='Cancel').focus();p.mouse.move(1,1);d.locator('h2').evaluate("e=>e.scrollIntoView({block:'start'})")
         obs=d.evaluate('''d=>{
          const canvas=document.createElement('canvas');canvas.width=canvas.height=1;const ctx=canvas.getContext('2d',{willReadFrequently:true});const convert=c=>{ctx.clearRect(0,0,1,1);ctx.fillStyle=c;ctx.fillRect(0,0,1,1);const a=ctx.getImageData(0,0,1,1).data;return 'rgb('+[...a].slice(0,3).join(',')+')'};const rect=e=>{const r=e.getBoundingClientRect();return {left:r.left,right:r.right,width:r.width,top:r.top,bottom:r.bottom}};
          return {dialog:rect(d), fields:[...d.querySelectorAll('input:not([type=hidden],[type=checkbox],[type=radio],[type=range],[type=button],[type=submit],[type=reset]),select,textarea')].filter(e=>e.getClientRects().length&&!e.disabled).map(e=>{
            const s=getComputedStyle(e);const ancestors=[];for(let a=e.parentElement;a;a=a.parentElement){let b=getComputedStyle(a).backgroundColor;if(b!=='rgba(0, 0, 0, 0)')ancestors.push(convert(b));if(a===d)break;}
            return {tag:e.tagName,name:e.getAttribute('aria-label')||e.name||e.closest('label')?.textContent?.trim().slice(0,60)||'',border:convert(s.borderTopColor),width:s.borderTopWidth,style:s.borderTopStyle,background:convert(s.backgroundColor),text:convert(s.color),ancestors,rect:rect(e)};})}
         }''')
         assert obs['fields'],(design,modal,t)
         ratios=[]
         for f in obs['fields']:
          r=[contrast(f['border'],f['background'])]+[contrast(f['border'],a) for a in f['ancestors']]
          assert f['width']=='1px' and f['style']=='solid' and min(r)>=3,(design,modal,t,w,f,r)
          assert contrast(f['text'],f['background'])>=4.5,(design,modal,t,w,f)
          assert f['rect']['left']>=obs['dialog']['left']-1 and f['rect']['right']<=obs['dialog']['right']+1,(design,modal,t,w,f)
          ratios.extend(r)
         p.screenshot(path=CAP/f'{design}-{modal}-{t}-{w}.png')
         # Focus via real keyboard and verify editable input still responds.
         f=d.get_by_role('textbox').first;f.click();p.keyboard.press('Tab');p.keyboard.press('Shift+Tab')
         expect(f).to_be_focused();assert f.evaluate("e=>getComputedStyle(e).outlineStyle==='solid'"),(design,modal,t,w)
         results.append({'design':design,'modal':modal,'theme':t,'width':w,'minimumBoundary':min(ratios),'fields':len(obs['fields'])})
       p.keyboard.press('Escape');expect(d).to_have_count(0)
      p.close()
    browser.close()
(CAP/'results.json').write_text(json.dumps(results,indent=2))
print('PASS',len(results),'modal/theme/interface/viewport combinations; fields',sum(r['fields'] for r in results),'minimum boundary',min(r['minimumBoundary'] for r in results))
