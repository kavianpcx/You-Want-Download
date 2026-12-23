"""Renderer only: actual traffic fields in Original, native input editing and focus."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,json,re,tempfile
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
ROOT=Path(os.environ.get('YWD_NEXT_TEST_ROOT',Path(__file__).resolve().parents[1]))
CAP=Path(os.environ.get('YWD_NEXT_SCREENSHOTS') or tempfile.mkdtemp(prefix='ywd-renderer-fields-'))
CAP.mkdir(parents=True,exist_ok=True)
def rgb(s):
    v=[float(x) for x in re.findall(r'[\d.]+',s)]
    if s.startswith('color(srgb'):return [x*255 for x in v[:3]]
    return v[:3]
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
    browser=pw.chromium.launch(executable_path=os.environ['CHROMIUM_EXECUTABLE'],args=['--no-sandbox'])
    p=browser.new_page(viewport={'width':1440,'height':900})
    p.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+"\nwindow.go.main.App.InterfaceDesign=async()=>'original';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{};")
    p.goto(f'http://127.0.0.1:{server.server_port}/?existing')
    expect(p.locator('[data-id=older]')).to_be_visible()
    p.locator('[data-view=settings]').click();p.get_by_role('tab',name='Connection',exact=True).click()
    field=p.locator('#next-traffic-profiles .next-profile input[type=number]').first
    expect(field).to_be_visible()
    for theme in ['classic','cinema','light','cute','matrix','black']:
     p.evaluate("(t)=>document.documentElement.dataset.theme=t",theme)
     for w,h in [(1440,900),(800,560)]:
      p.set_viewport_size({'width':w,'height':h})
      field.scroll_into_view_if_needed()
      s=field.evaluate('''e=>{const s=getComputedStyle(e);const r=e.getBoundingClientRect();const ancestors=[];for(let a=e.parentElement;a;a=a.parentElement){let b=getComputedStyle(a).backgroundColor;if(b!=='rgba(0, 0, 0, 0)')ancestors.push(b)}return {width:s.borderTopWidth,color:s.borderTopColor,style:s.borderTopStyle,background:s.backgroundColor,text:s.color,ancestors,rect:{left:r.left,right:r.right,width:r.width}};}''')
      ratios=[contrast(s['color'],s['background'])]+[contrast(s['color'],x) for x in s['ancestors']]
      assert s['width']=='1px' and s['style']=='solid' and min(ratios)>=3,(theme,w,s,ratios)
      assert contrast(s['text'],s['background'])>=4.5
      assert s['rect']['left']>=0 and s['rect']['right']<=w,(theme,w,s)
      p.screenshot(path=CAP/f'{theme}-{w}-idle.png')
      field.focus();p.keyboard.press('Tab');p.keyboard.press('Shift+Tab')
      assert field.evaluate("e=>e===document.activeElement && getComputedStyle(e).outlineStyle==='solid'"),theme
      p.screenshot(path=CAP/f'{theme}-{w}-focus.png')
      p.keyboard.press('Tab')
      results.append({'theme':theme,'width':w,'controlContrast':min(ratios),'textContrast':contrast(s['text'],s['background']), 'style':s})
    browser.close()
(CAP/'results.json').write_text(json.dumps(results,indent=2))
print('PASS',len(results),'theme/width cases; minimum control contrast',min(r['controlContrast'] for r in results))
