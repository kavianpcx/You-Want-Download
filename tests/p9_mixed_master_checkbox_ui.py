"""Renderer geometry/pixel QA for mixed master checkbox; not native DPI proof."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from PIL import Image
import io, json, os, re, math
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
from p8_mixed_decision_ui import SCRIPT
BASE=Path(__file__).resolve().parents[1]
def rgb(s):
 nums=re.findall(r'[\d.]+',s)
 return tuple(round(float(x)*(255 if s.startswith('color(srgb ') else 1)) for x in nums[:3])
def lum(c):
 vals=[x/255 for x in c]
 return sum(k*v for k,v in zip((.2126,.7152,.0722),[(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4) for x in vals]))
def ratio(a,b):
 x,y=sorted((lum(a),lum(b)));return (y+.05)/(x+.05)
def pixdistance(a,b):return math.sqrt(sum((x-y)**2 for x,y in zip(a,b)))
def run(page,url,design,out):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+SCRIPT+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
 page.evaluate("window.openPastedDownloads(false)")
 assert page.evaluate("window.ywdMixedBatchOpen(['https://files.test/archive.zip','https://media.test/watch/2','https://files.test/tone.wav','https://media.test/watch/4','https://files.test/signed.zip?one=1','https://files.test/signed.zip?two=2'])")
 panel=page.locator('#next-media-batch');expect(panel.locator('.next-batch-row')).to_have_count(6)
 master=panel.locator('.next-batch-master input');row=panel.locator('[data-entry-id=zip-01] input')
 marks=[]
 for theme in ['classic','light','cinema','cute','matrix','black']:
  page.evaluate("(t)=>document.documentElement.dataset.theme=t",theme)
  panel.get_by_role('button',name='Clear all selections').click()
  expect(master).not_to_be_checked()
  for state in ['unchecked','mixed','checked']:
   if state=='mixed':row.check()
   if state=='checked':master.check()
   page.mouse.move(10,10);page.wait_for_timeout(250)
   expected=(state=='checked',state=='mixed')
   actual=master.evaluate('(e)=>[e.checked,e.indeterminate]')
   assert list(expected)==actual,(design,theme,state,actual)
   geom=master.evaluate("""e=>{const s=getComputedStyle(e),m=getComputedStyle(e,'::after'),r=e.getBoundingClientRect();let surface='';for(let p=e.parentElement;p;p=p.parentElement){let b=getComputedStyle(p).backgroundColor;if(b!=='rgba(0, 0, 0, 0)'&&b!=='transparent'){surface=b;break}}
    return {display:s.display,padding:[s.paddingTop,s.paddingRight,s.paddingBottom,s.paddingLeft],size:[r.width,r.height],fill:s.backgroundColor,border:s.borderTopColor,surface,color:s.color,mark:{content:m.content,display:m.display,opacity:m.opacity,width:m.width,height:m.height,background:m.backgroundColor,border:m.borderLeftColor,transform:m.transform,mask:m.maskImage}}}""")
   # Actual browser screenshot crop plus parent context. No simulated marks.
   bytes_=master.screenshot(path=str(out/f'{design}-{theme}-{state}-control.png'))
   panel.locator('.next-batch-master').screenshot(path=str(out/f'{design}-{theme}-{state}-context.png'))
   im=Image.open(io.BytesIO(bytes_)).convert('RGB');w,h=im.size
   assert 16<=w<=18 and 16<=h<=18
   assert geom['display'] in ('grid','inline-grid') and geom['padding']==['0px']*4,(design,theme,state,geom)
   fill=rgb(geom['fill']);border=rgb(geom['border']);mark=rgb(geom['color']);surface=rgb(geom['surface'])
   # Mark pixel detection by nearest intended color to discriminate from fill:
   # only use interior crop so edges/border cannot be misclassified.
   pixels=[]
   for y in range(2,h-2):
    for x in range(2,w-2):
     p=im.getpixel((x,y))
     if pixdistance(p,mark)<pixdistance(p,fill)*.9 and pixdistance(p,fill)>38:pixels.append((x,y))
   box=[min(p[0] for p in pixels),min(p[1] for p in pixels),max(p[0] for p in pixels),max(p[1] for p in pixels)] if pixels else None
   contrast=ratio(mark,fill) if state!='unchecked' else ratio(border,surface)
   print(design,theme,state,'contrast',round(contrast,2),'mark',box,'pixelCount',len(pixels))
   if state!='unchecked':
    assert contrast>=3.0,(design,theme,state,contrast)
    assert box is not None and 4<=box[2]-box[0]+1<=12 and 2<=box[3]-box[1]+1<=8,(design,theme,state,box)
    assert box[0]>=3 and box[1]>=3 and box[2]<=w-4 and box[3]<=h-4,(design,theme,state,box)
    if state=='mixed':assert box[2]-box[0]+1>=2*(box[3]-box[1]+1),box
   else:
    # Not every disabled/inactive boundary is a claim of 3:1. This active
    # checkbox is expected to meet 3:1 for the boundary itself.
    assert contrast>=3.0,(design,theme,state,contrast,geom)
    assert not [(x,y) for x,y in pixels if 3<=x<w-3 and 3<=y<h-3],(design,theme,state,pixels)
   marks.append(dict(design=design,theme=theme,state=state,actual=actual,geometry=geom,mark_bbox=box,mark_pixels=len(pixels),contrast=contrast))
  if theme in ['classic','light']:page.screenshot(path=str(out/f'{design}-{theme}-review.png'))
 # Forced colors is Chromium emulation only. Keep the system's native
 # checkbox appearance and semantic state; our mark must not be double drawn.
 page.emulate_media(forced_colors='active');page.evaluate("document.documentElement.dataset.theme='classic'")
 panel.get_by_role('button',name='Clear all selections').click()
 forced=[]
 for state in ['unchecked','mixed','checked']:
  if state=='mixed':row.check()
  if state=='checked':master.check()
  page.wait_for_timeout(220)
  info=master.evaluate("e=>({checked:e.checked,indeterminate:e.indeterminate,appearance:getComputedStyle(e).appearance,after:getComputedStyle(e,'::after').content,afterDisplay:getComputedStyle(e,'::after').display})")
  assert info['appearance']=='auto' and (info['after']=='none' or info['afterDisplay']=='none'),info
  assert [info['checked'],info['indeterminate']]==[state=='checked',state=='mixed']
  master.screenshot(path=str(out/f'{design}-forced-colors-{state}.png'));forced.append(dict(state=state,**info))
 page.emulate_media(forced_colors='none')
 assert page.evaluate('fixture.confirmed.length')==0
 page.locator('#next-mixed-back').click()
 (out/f'{design}-mark-receipt.json').write_text(json.dumps({'normal_theme_states':marks,'forced_colors_emulation':forced},indent=2))
if __name__=='__main__':
 out=Path(os.environ.get('BATCH_EVIDENCE','/tmp/ywd-p9-checkbox'));out.mkdir(parents=True,exist_ok=True)
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start()
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   for design in ['original','v2']:
    page=browser.new_page(viewport={'width':1440,'height':900});run(page,f'http://127.0.0.1:{server.server_port}/',design,out);page.close()
   browser.close()
