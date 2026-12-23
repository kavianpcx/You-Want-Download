from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,json,re
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
dist=Path(__file__).resolve().parents[1]/'frontend/dist'
base=Path(os.environ.get('YWD_FOLDER_EVIDENCE','folder-select-evidence'));base.mkdir(parents=True,exist_ok=True)
def rgb(v): return tuple(map(float,re.findall(r'[\d.]+',v)[:3]))
def lum(v):
 vals=[x/255 for x in v]
 return sum(c*k for c,k in zip([x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in vals], [.2126,.7152,.0722]))
def contrast(a,b):
 x,y=sorted([lum(rgb(a)),lum(rgb(b))]);return (y+.05)/(x+.05)
rows=[]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=dist)) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for design in ['original','v2']:
   p=browser.new_page(viewport={'width':1024,'height':660})
   p.add_init_script(BRIDGE+NEXT_BRIDGE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
   p.goto(f'http://127.0.0.1:{server.server_port}/?existing')
   expect(p.locator('[data-id=older]')).to_be_visible()
   p.evaluate('() => window.openPastedDownloads(false)')
   p.locator('#add-url').fill('https://files.example/fixture.zip')
   expect(p.locator('#paste-start')).to_be_enabled()
   sel=p.locator('#add-form .next-folder-organization select')
   expect(sel).to_be_hidden();p.locator('.paste-folder-options>summary').click()
   expect(sel).to_be_visible()
   for theme in ['classic','cinema','light','cute','matrix','black']:
    for lang in ['en','fa']:
     p.evaluate("(theme)=>{if(theme==='classic')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=theme}",theme)
     assert (p.locator('html').get_attribute('data-theme') is None)==(theme=='classic')
     p.evaluate("(lang)=>window.ywdSetLanguage(lang)",lang)
     p.wait_for_timeout(200)
     sel.select_option('direct')
     snap=sel.evaluate("""e=>{const s=getComputedStyle(e),probe=document.querySelector('#add-directory');return {appearance:s.appearance,webkit:s.webkitAppearance,bg:s.backgroundColor,fg:s.color,border:s.borderTopColor,arrow:s.backgroundImage,position:s.backgroundPosition,padding:s.paddingInlineEnd,dir:s.direction,option:e.tagName,inputBG:getComputedStyle(probe).backgroundColor,canvas:getComputedStyle(document.querySelector('#add-dialog')).backgroundColor}}""")
     assert snap['appearance']=='none' and snap['webkit']=='none',snap
     assert snap['option']=='SELECT',snap
     assert 'linear-gradient' in snap['arrow'],snap
     assert int(re.match(r'\d+',snap['padding'])[0])>=28,snap
     assert contrast(snap['bg'],snap['fg'])>=4.5,snap
     assert contrast(snap['bg'],snap['border'])>=3,snap
     if design=='v2': assert snap['bg']==snap['inputBG'],snap
     if lang=='fa' and design=='v2': assert snap['dir']=='rtl' and snap['position'].startswith('10px'),snap
     else: assert snap['dir']=='ltr',snap
     # Verify actual physical keyboard navigation still operates a native select.
     sel.focus();p.keyboard.press('ArrowDown');expect(sel).to_have_value('Videos')
     assert 'Videos' in p.locator('#add-form .next-folder-organization > p').text_content()
     p.keyboard.press('Home');expect(sel).to_have_value('direct')
     rows.append({'design':design,'theme':theme,'lang':lang,'control':snap,'text_contrast':contrast(snap['bg'],snap['fg']),'border_contrast':contrast(snap['bg'],snap['border'])})
     if lang=='en':
      sel.scroll_into_view_if_needed();p.locator('#add-dialog').screenshot(path=base/f'{design}-{theme}.png')
   p.close()
  browser.close()
(base/'folder-select-results.json').write_text(json.dumps(rows,indent=2))
print(f'PASS {len(rows)} exact integrated renderer states: six themes, both interfaces, English/Persian RTL; native SELECT keyboard focus ArrowDown/Home and folder preview. Minimum text contrast {min(r["text_contrast"] for r in rows):.2f}:1, minimum boundary {min(r["border_contrast"] for r in rows):.2f}:1.')
