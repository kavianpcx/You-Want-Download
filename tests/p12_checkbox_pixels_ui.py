"""Actual P11/P12 renderer screenshots of native HTML checkbox glyphs.
Not native Windows/WebView2 or physical high contrast proof."""
from functools import partial
from pathlib import Path
from http.server import ThreadingHTTPServer
from threading import Thread
import argparse, io, json, os, re, math
from PIL import Image
from playwright.sync_api import sync_playwright,expect
from p8_playlist_route import BRIDGE,NEXT_BRIDGE,PHASE2,FIXTURE,QuietHandler
BASE=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('P12_CHECKBOX_OUT','/tmp/ywd-p12-checkbox'));OUT.mkdir(parents=True,exist_ok=True)
def rgb(value):
    numbers=re.findall(r'[0-9.]+',value)
    return tuple(round(float(x)*(255 if value.startswith('color(srgb ') else 1)) for x in numbers[:3])
def dist(a,b):return math.sqrt(sum((x-y)**2 for x,y in zip(a,b)))
def luminance(c):
    return sum(k*(x/255/12.92 if x/255<=.04045 else ((x/255+.055)/1.055)**2.4) for x,k in zip(c,(.2126,.7152,.0722)))
def contrast(a,b):
    x,y=sorted((luminance(a),luminance(b)));return (y+.05)/(x+.05)
def capture(page,locator,name,surface,state,strict):
    locator.scroll_into_view_if_needed();page.mouse.move(2,2);page.wait_for_timeout(160)
    g=locator.evaluate("""(e,surface)=>{const s=getComputedStyle(e),a=getComputedStyle(e,'::after'),b=getComputedStyle(e,'::before'),r=e.getBoundingClientRect();return {width:r.width,height:r.height,checked:e.checked,mixed:e.indeterminate,appearance:s.appearance,ink:s.color,fill:surface==='paste'?b.backgroundColor:s.backgroundColor,edge:surface==='paste'?b.borderColor:s.borderColor,visual:surface==='paste'?parseFloat(b.width):r.width,mark:{mask:a.maskImage,webkitMask:a.webkitMaskImage,opacity:a.opacity,bg:a.backgroundColor,w:a.width,h:a.height,content:a.content,display:a.display}}}""",surface)
    actual=[g['checked'],g['mixed']]
    expected=[state=='checked',state=='mixed']
    assert actual==expected,(name,actual,expected)
    raw=locator.screenshot(path=str(OUT/(name+'.png')))
    im=Image.open(io.BytesIO(raw)).convert('RGB');w,h=im.size
    forced=page.evaluate("matchMedia('(forced-colors: active)').matches")
    if forced:
        # Native HTML appearance in Chromium emulation. Pixel differencing is
        # performed against this theme's corresponding unchecked capture.
        assert g['appearance']=='auto' and g['mark']['content']=='none',g
        ref=name.replace('-'+state+'.','-unchecked.') if False else name.rsplit('-',1)[0]+'-unchecked.png'
        box=None;count=0
        if state!='unchecked':
            empty=Image.open(OUT/ref).convert('RGB')
            assert empty.size==im.size,(name,empty.size,im.size)
            changed=[(x,y) for y in range(2,h-2) for x in range(2,w-2) if dist(im.getpixel((x,y)),empty.getpixel((x,y)))>35]
            count=len(changed);box=[min(x for x,y in changed),min(y for x,y in changed),max(x for x,y in changed),max(y for x,y in changed)] if changed else None
            if strict:assert count>=8,(name,'no visible forced-color state change',box,count)
        return dict(case=name,computed=g,forced_emulated=True,changed_pixels=count,mark_box=box)
    fill,ink=rgb(g['fill']),rgb(g['ink'])
    visual=int(round(g['visual']));ox=max(0,(w-visual)//2);oy=max(0,(h-visual)//2)
    # Analyze the real interior only, excluding the control outline. A
    # one-pixel fleck cannot satisfy the measured glyph dimensions.
    pixels=[(x-ox,y-oy) for y in range(oy+3,oy+visual-3) for x in range(ox+3,ox+visual-3)
            if dist(im.getpixel((x,y)),ink)<dist(im.getpixel((x,y)),fill)*.92 and dist(im.getpixel((x,y)),fill)>35]
    box=[min(x for x,y in pixels),min(y for x,y in pixels),max(x for x,y in pixels),max(y for x,y in pixels)] if pixels else None
    if strict and state!='unchecked':
        assert contrast(ink,fill)>=3,(name,'glyph contrast',contrast(ink,fill))
        assert box and 5<=box[2]-box[0]+1<=13 and len(pixels)>=7,(name,'glyph too small',box,len(pixels),g)
        bw,bh=box[2]-box[0]+1,box[3]-box[1]+1
        if state=='checked':assert bh>=4,(name,'not a visible tick',box)
        else:assert bh>=2 and bw>=2*bh,(name,'not a visible dash',box)
        assert abs((box[0]+box[2])/2-(visual-1)/2)<=2.5 and abs((box[1]+box[3])/2-(visual-1)/2)<=3,(name,'not centered',box,visual)
    return dict(case=name,computed=g,mark_box=box,mark_pixels=len(pixels),contrast=contrast(ink,fill),forced_emulated=False)

def setup(page,origin,design):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+FIXTURE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
    page.goto(origin+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()

def evaluate(page,design,theme,strict,surface,forced=False):
    key=f'{design}-{theme}-{surface}'+('-forced' if forced else '')
    page.evaluate("theme=>{if(theme==='classic')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=theme}",theme)
    page.keyboard.press('Control+n')
    f=page.locator('#add-url');expect(f).to_be_visible()
    if surface=='playlist':
        f.fill('https://www.youtube.com/playlist?list=100');page.keyboard.press('Control+Enter')
        rows=page.locator('#next-media-items li.next-playlist-row input[type=checkbox]')
        expect(rows).to_have_count(25)
        master=page.locator('#next-playlist-selection input[type=checkbox]')
        row=rows.first
    else:
        f.fill('https://files.example/one.zip\nhttps://files.example/two.zip')
        expect(page.locator('#paste-rows li')).to_have_count(2)
        page.locator('#paste-review-toggle').click()
        rows=page.locator('#paste-rows li input[type=checkbox]')
        master=page.locator('#paste-select-all');row=rows.first
    if master.is_checked():master.uncheck()
    out=[]
    out.append(capture(page,master,key+'-master-unchecked',surface,'unchecked',strict))
    out.append(capture(page,row,key+'-row-unchecked',surface,'unchecked',strict))
    row.check()
    expect(master).to_have_js_property('indeterminate',True)
    out.append(capture(page,master,key+'-master-mixed',surface,'mixed',strict))
    out.append(capture(page,row,key+'-row-checked',surface,'checked',strict))
    master.check();expect(master).to_be_checked()
    out.append(capture(page,master,key+'-master-checked',surface,'checked',strict))
    page.keyboard.press('Escape');expect(page.locator('#add-dialog')).not_to_be_visible()
    print('PASS' if strict else 'OBSERVED',key,[(r['case'].rsplit('-',2)[-2:],r.get('mark_box'),r.get('mark_pixels',r.get('changed_pixels'))) for r in out],flush=True)
    return out

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--baseline',action='store_true');ap.add_argument('--quick',action='store_true');args=ap.parse_args()
    results=[]
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start();origin=f'http://127.0.0.1:{server.server_port}/'
        with sync_playwright() as pw:
            b=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            for design in ('original','v2'):
                for forced in ((False,) if args.baseline else (False,True)):
                    page=b.new_page(viewport=dict(width=1440,height=900),forced_colors='active' if forced else 'none');setup(page,origin,design)
                    for theme in (('classic',) if args.quick or args.baseline or forced else ('classic','light','cinema','cute','matrix','black')):
                        for surface in ('playlist','paste'):
                            results+=evaluate(page,design,theme,not args.baseline,surface,forced)
                            (OUT/'report.json').write_text(json.dumps({'method':'actual Chromium renderer checkbox screenshots, deterministic bridge; forced-colors emulation only','cases':results},indent=2))
                    page.close()
            b.close()
    print('TOTAL',len(results))
