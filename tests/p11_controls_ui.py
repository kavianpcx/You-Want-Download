"""P11 shared-control renderer acceptance. Genuine application DOM with deterministic bridge;
not Windows high DPI, native provider, or physical accessibility evidence."""
from functools import partial
from pathlib import Path
from http.server import ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
import os,json,re
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('P11_CONTROL_EVIDENCE','/tmp/ywd-p11-controls'));OUT.mkdir(parents=True,exist_ok=True)
MOCK=r"""
window.go.main.App.ReviewPastedLinks=async raw=>{
 const seen=new Set(),rows=[];
 for(const text of raw.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)){
  if(!/^[a-z]+:\/\//i.test(text)){rows.push({url:text,status:'invalid'});continue}
  if(!/^https?:\/\//i.test(text)){rows.push({url:text,status:'unsupported'});continue}
  if(seen.has(text)){rows.push({url:text,status:'duplicate'});continue}
  seen.add(text);rows.push({url:text,status:'valid'});
 }
 fixture.calls.push(['parse',raw]);return rows
};
window.go.main.App.ListSmartRules=async()=>[];
window.go.main.App.ChooseDirectory=async()=>'/very/long path/Downloads/Music';
"""
def rgb(s):
    v=[float(x) for x in re.findall(r'[0-9.]+',s)][:3]
    return [x if s.startswith('color(srgb ') else x/255 for x in v]
def lum(s):
    return sum(k*(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4) for x,k in zip(rgb(s),(.2126,.7152,.0722)))
def contrast(a,b):
    x,y=sorted((lum(a),lum(b)));return (y+.05)/(x+.05)
def geometry(locator):
    return locator.evaluate("""e=>{const s=getComputedStyle(e),r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,scrollHeight:e.scrollHeight,scrollTop:e.scrollTop,clientHeight:e.clientHeight,bg:s.backgroundColor,fg:s.color,border:s.borderTopColor,borderWidth:s.borderTopWidth,outline:s.outlineStyle,outlineWidth:s.outlineWidth,outlineColor:s.outlineColor,offset:s.outlineOffset,resize:s.resize,dir:s.direction,line:s.lineHeight,padding:s.paddingTop,appearance:s.appearance,animation:s.animationName,shadow:s.boxShadow}}""")
def assert_viewport(page,loc):
    box=loc.bounding_box();v=page.viewport_size
    assert box and box['x']>=-1 and box['y']>=-1 and box['x']+box['width']<=v['width']+1 and box['y']+box['height']<=v['height']+1,(box,v)
def run(page,origin,design,lang,theme,w,h,forced=False):
    key=f'{design}-{lang}-{theme}-{w}x{h}'+('-forced' if forced else '')
    extended=forced or (design,lang,theme,w) in (('original','en','classic',800),('v2','fa','light',800))
    def shot(state):
        if extended or state in ('empty','summary','mixed'):
            page.screenshot(path=OUT/f'{key}-{state}.png')
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+MOCK+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
    page.goto(origin+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
    page.evaluate("""([lang,theme])=>{if(theme==='classic')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=theme;window.ywdSetLanguage(lang)}""",[lang,theme])
    opener=page.locator('#new-download');opener.focus();expect(opener).to_be_focused();page.keyboard.press('Control+n')
    d=page.locator('#add-dialog[open]');f=d.locator('#add-url');primary=d.locator('#paste-start')
    expect(f).to_be_focused();expect(f).to_have_value('');expect(primary).to_be_disabled()
    expect(primary.locator('svg')).to_be_hidden()
    page.wait_for_timeout(225)
    g=geometry(f);states={'keyboard':g}
    assert g['resize']=='none' and g['dir']=='ltr' and g['outline']=='solid' and g['outlineWidth']=='2px',g
    assert g['offset']=='-1px' and g['shadow']=='none',g
    assert g['h']>=60 and g['h']<=80,g
    assert f.get_attribute('placeholder') not in ('https://example.com/archive.zip','')
    if lang=='fa':assert f.get_attribute('placeholder')!='Paste a link'
    if not forced:
        assert contrast(g['fg'],g['bg'])>=4.5,(key,'text',g)
        assert contrast(g['border'],g['bg'])>=3,(key,'boundary',g)
        assert contrast(g['outlineColor'],g['bg'])>=3,(key,'focus',g)
    assert_viewport(page,d);assert_viewport(page,primary)
    shot('empty')
    if lang=='en':
        for k,t in [('Tab',d.locator('.paste-footer [data-paste-dismiss]')),('Tab',d.locator('.paste-heading [data-paste-dismiss]')),('Tab',f),('Shift+Tab',d.locator('.paste-heading [data-paste-dismiss]'))]:
            page.keyboard.press(k);expect(t).to_be_focused()
        page.keyboard.press('Tab');expect(f).to_be_focused()
    f.click();page.wait_for_timeout(140)
    g=geometry(f);states['pointer']=g
    assert forced or g['outlineWidth']=='0px',g
    shot('pointer')
    f.fill('https://files.example/one.zip');f.press('Enter');expect(f).to_have_value('https://files.example/one.zip\n')
    f.fill('\n'.join(f'https://files.example/archive{i}.zip' for i in range(8)))
    expect(d.locator('#paste-rows li')).to_have_count(8);expect(d.locator('#paste-review-toggle')).to_be_enabled()
    page.wait_for_timeout(200)
    g=geometry(f);states['multi']=g
    assert g['h']>=114 and g['h']<=140 and g['scrollHeight']>g['clientHeight'],g
    expect(d.locator('#paste-rows')).to_be_hidden();expect(f).to_be_visible();expect(d.locator('#paste-review-toggle')).to_have_attribute('aria-expanded','false')
    if lang=='en':expect(d.locator('#paste-summary')).to_have_text('8 ready to review')
    else:assert 'ready to review' not in d.locator('#paste-summary').inner_text(),d.locator('#paste-summary').inner_text()
    assert_viewport(page,primary);shot('summary')
    # Review exposes rows rather than a second visible copy of the editor.
    d.locator('#paste-review-toggle').click();expect(f).to_be_hidden();expect(d.locator('#paste-rows')).to_be_visible()
    expect(d.locator('#paste-rows li:visible')).to_have_count(8)
    master=d.locator('#paste-select-all');rows=d.locator('#paste-rows li input[type=checkbox]')
    master.scroll_into_view_if_needed();expect(master).to_be_checked()
    rows.nth(1).uncheck();expect(master).to_have_js_property('indeterminate',True)
    master.focus();assert_viewport(page,master)
    mark=master.evaluate("""e=>{const s=getComputedStyle(e),a=getComputedStyle(e,'::after'),b=getComputedStyle(e,'::before'),r=e.getBoundingClientRect();return {checked:e.checked,mixed:e.indeterminate,size:[r.width,r.height],appearance:s.appearance,color:s.color,fill:b.backgroundColor,border:b.borderTopColor,mark:a.content,markWidth:a.width,markHeight:a.height}}""")
    states['mixed']=mark
    if not forced:
        assert min(mark['size'])>=(32 if design=='v2' else 28),mark
        assert mark['mark']=='""' and mark['markWidth']=='9px' and mark['markHeight']=='2px',mark
        assert contrast(mark['color'],mark['fill'])>=3,(key,'mixed mark',mark)
    else:assert mark['appearance']=='auto' and mark['mark']=='none',mark
    shot('mixed')
    if not extended:
        page.keyboard.press('Escape');expect(d).to_be_hidden();expect(opener).to_be_focused()
        assert page.evaluate("!fixture.calls.some(c=>['batch','single','clipboard'].includes(c[0]))"),page.evaluate("fixture.calls")
        return {'case':key,'states':states,'theme':theme,'language':lang,'viewport':[w,h],'forced_colors_emulated':forced,'scope':'entry, pointer and keyboard focus, 2–5-line growth, list summary/selection/mixed state'}
    master.check();expect(master).to_be_checked();shot('checked')
    master.uncheck();expect(master).not_to_be_checked();expect(primary).to_be_disabled()
    shot('unchecked')
    master.check()
    d.locator('#paste-edit-link,.paste-edit-link').click();expect(f).to_be_visible()
    # Actual editor input change discards stale parse and reveals exceptions only.
    f.fill('https://files.example/one.zip\nhttps://files.example/one.zip\nftp://files.example/not.zip\ninvalid');
    expect(d.locator('#paste-rows li')).to_have_count(4);expect(d.locator('#paste-rows li:visible')).to_have_count(3)
    disabled=d.locator('#paste-rows li:visible input[type=checkbox]');expect(disabled.first).to_be_disabled()
    shot('issues')
    f.fill('invalid');expect(f).to_have_attribute('aria-invalid','true');expect(primary).to_be_disabled()
    shot('invalid')
    f.fill('https://files.example/one.zip');f.press('Control+Enter');expect(f).to_be_hidden();expect(primary).to_be_enabled()
    d.locator('#browse-directory').click();expect(d.locator('#add-directory')).to_have_value('/very/long path/Downloads/Music')
    expect(d.locator('.paste-directory-tail')).to_have_text('… / Downloads / Music')
    d.locator('#add-directory').focus();expect(d.locator('.paste-directory-tail')).to_be_hidden()
    assert_viewport(page,primary)
    shot('direct-folder-focus')
    arrow=d.locator('.ywd-review-timing-arrow');arrow.click()
    expect(d.locator('.ywd-review-timing-menu')).to_be_visible()
    page.keyboard.press('Escape');expect(d.locator('.ywd-review-timing-menu')).to_be_hidden();expect(d).to_be_visible()
    expect(arrow).to_be_focused();page.keyboard.press('Escape');expect(d).to_be_hidden();expect(opener).to_be_focused()
    assert page.evaluate("!fixture.calls.some(c=>['batch','single','clipboard'].includes(c[0]))"),page.evaluate("fixture.calls")
    return {'case':key,'states':states,'theme':theme,'language':lang,'viewport':[w,h],'forced_colors_emulated':forced}

if __name__=='__main__':
    results=[]
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        with sync_playwright() as pw:
            b=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            origin=f'http://127.0.0.1:{server.server_port}/'
            cases=[(d,l,t,w,h,False) for d in ('original','v2') for l in ('en','fa') for t in ('classic','light') for w,h in ((800,560),(1010,660),(1440,900))]
            cases += [(d,'en',t,1010,660,False) for d in ('original','v2') for t in ('cinema','cute','matrix','black')]
            cases += [(d,l,'classic',800,560,True) for d in ('original','v2') for l in ('en','fa')]
            if os.environ.get('P11_CONTROLS_QUICK'):cases=[('original','en','classic',800,560,False),('v2','fa','light',800,560,False)]
            for design,lang,t,w,h,forced in cases:
                p=b.new_page(viewport={'width':w,'height':h},forced_colors='active' if forced else 'none')
                results.append(run(p,origin,design,lang,t,w,h,forced));p.close()
                (OUT/'report.json').write_text(json.dumps({'method':'actual renderer DOM, fixture-only bridge, forced-colors emulator only','cases':results},indent=2))
                print('PASS',results[-1]['case'],flush=True)
            b.close()
