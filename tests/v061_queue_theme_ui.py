"""Local compact Original selector contrast/user-data guard; renderer only."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright
from design_v2_dialogs import root, fixture, Handler
out=Path(os.environ['YWD_QUEUE_TAB_EVIDENCE']) if os.environ.get('YWD_QUEUE_TAB_EVIDENCE') else None
if out:out.mkdir(parents=True,exist_ok=True)
with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=root/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        cases=[(theme,'en') for theme in ['classic','cinema','light','cute','matrix','black']]+[('classic','fa'),('light','ar')]
        for theme,language in cases:
            page=browser.new_page(viewport={'width':1000,'height':660},reduced_motion='reduce')
            page.add_init_script(fixture+f"""
             app.InterfaceDesign=async()=>'original';
             localStorage.setItem('ywd.appearance.v1',JSON.stringify({{theme:'{theme}',language:'{language}'}}));
             test.queues[0].name='Settings';
            """)
            page.goto(f'http://127.0.0.1:{server.server_port}/')
            page.evaluate("window.ywdStartupReady")
            assert page.evaluate('document.documentElement.dataset.theme||"classic"')==theme
            page.locator('#open-named-queues').click();page.locator('.queue-overview-card-open').first.click()
            picker=page.locator('#original-queue-picker')
            expect(picker).to_be_visible()
            expect(picker).to_have_value('q')
            expect(picker.locator('option[value=q]')).to_have_text('Settings')
            expect(picker).to_have_attribute('title','Settings')
            local={'en':'Select queue','fa':'انتخاب صف','ar':'اختر قائمة الانتظار'}
            expect(picker).to_have_attribute('aria-label',local[language])
            page.locator('#queue-tab-files').click()  # Measure idle boundary, not the focused accent ring.
            contrast=picker.evaluate(r"""e=>{
              const rgb=s=>s.match(/[\d.]+/g).map(Number);
              const L=c=>c.slice(0,3).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0);
              const ratio=(a,b)=>(Math.max(L(a),L(b))+.05)/(Math.min(L(a),L(b))+.05);
              const s=getComputedStyle(e), p=getComputedStyle(e.closest('.scheduler-sidebar'));
              return {text:ratio(rgb(s.color),rgb(s.backgroundColor)),boundary:ratio(rgb(s.borderTopColor),rgb(p.backgroundColor)),appearance:s.appearance,b:s.borderTopColor,p:p.backgroundColor,token:s.getPropertyValue('--theme-control-boundary')};
            }""")
            assert contrast['text']>=4.5 and contrast['boundary']>=3 and contrast['appearance']=='auto',(theme,language,contrast)
            print(f'PASS {theme} {language}: picker text {contrast["text"]:.2f}:1, boundary {contrast["boundary"]:.2f}:1, native affordance, exact queue identity',flush=True)
            if out:page.screenshot(path=out/f'original-selector-{theme}-{language}.png')
            page.close()
        browser.close()
