"""Targeted settings typography and accent readability, source renderer only."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os, json, tempfile, re
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
ROOT = Path(os.environ.get('YWD_NEXT_TEST_ROOT', Path(__file__).resolve().parents[1]))
CAP = Path(os.environ.get('YWD_NEXT_SCREENSHOTS') or tempfile.mkdtemp(prefix='v061-settings-polish-')); CAP.mkdir(parents=True,exist_ok=True)
BASELINE = os.environ.get('YWD_CAPTURE_BASELINE') == '1'

def srgb(s):
 return [float(x)/255 for x in re.findall(r'\d+', s)[:3]]

def lum(s):
 a=srgb(s);return sum(k*(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4) for k,x in zip([.2126,.7152,.0722],a))

def contrast(a,b):
 v=sorted([lum(a),lum(b)]);return (v[1]+.05)/(v[0]+.05)

results=[]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
    for design,theme,tab in [('v2','cute','Network'),('original','matrix','Appearance')]:
        page=browser.new_page(viewport={'width':1440,'height':900})
        page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
        page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
        expect(page.locator('[data-id=older]')).to_be_visible();page.locator('[data-view=settings]').click();page.get_by_role('tab',name=tab,exact=True).click()
        for width,height in [(1440,900),(800,560)]:
            page.set_viewport_size({'width':width,'height':height});page.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme);page.wait_for_timeout(200)
            if design=='v2':
                field=page.locator('[data-setting-group=proxy] .setting-info p:not([role=status],.v2-proxy-feedback):visible').first
                expect(field).to_be_visible()
                values=page.locator('[data-setting-group=proxy] .setting-info p:not([role=status],.v2-proxy-feedback):visible').evaluate_all('''nodes=>nodes.map(e=>{let b=e;while(b&&getComputedStyle(b).backgroundColor==='rgba(0, 0, 0, 0)')b=b.parentElement;return {text:e.textContent,color:getComputedStyle(e).color,bg:getComputedStyle(b).backgroundColor}})''')
                for v in values:
                    if not BASELINE: assert v['color']=='rgb(201, 198, 204)',v
                    v['contrast']=contrast(v['color'],v['bg']);assert v['contrast']>=4.5,v
                page.screenshot(path=CAP/f'pink-network-{width}.png')
            else:
                field=page.locator('.appearance-languages>label').first;field.scroll_into_view_if_needed();expect(field).to_be_visible()
                values=page.locator('.appearance-field p,.appearance-languages>label').evaluate_all('''nodes=>nodes.map(e=>{let b=e;while(b&&getComputedStyle(b).backgroundColor==='rgba(0, 0, 0, 0)')b=b.parentElement;return {text:e.textContent,color:getComputedStyle(e).color,bg:getComputedStyle(b).backgroundColor,font:getComputedStyle(e).fontSize}})''')
                for v in values:
                    if not BASELINE: assert float(v['font'].rstrip('px'))>=12,v
                    v['contrast']=contrast(v['color'],v['bg']);assert v['contrast']>=4.5,v
                page.screenshot(path=CAP/f'matrix-appearance-{width}.png')
            results.append({'design':design,'theme':theme,'viewport':[width,height],'fields':values})
        page.close()
    browser.close()
(CAP/'settings-results.json').write_text(json.dumps(results,indent=2,ensure_ascii=False))
print('PASS',len(results),'settings theme/viewport combinations; minimum text contrast',min(v['contrast']for r in results for v in r['fields']))
