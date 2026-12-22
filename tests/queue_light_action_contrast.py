"""Measure effective foreground/background contrast for enabled queue actions."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from http.server import SimpleHTTPRequestHandler
class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
BASE=Path(__file__).resolve().parents[1]/'frontend'/'dist'
def run(browser, url):
    for mode in ('original','v2'):
        page=browser.new_page(viewport={'width':1440,'height':900})
        page.add_init_script(f"""(() => {{
          localStorage.setItem('ywd.appearance.v1', JSON.stringify({{theme:'light',language:'en'}}));
          window.go={{main:{{App:{{
            InterfaceDesign:async()=>'{mode}',
            State:async()=>({{queues:[{{id:'q',name:'Weekly archive',concurrency:1}}],
              items:[{{id:'f',fileName:'Held.zip',queueId:'q',queueHeld:true,status:'held',total:100}}],version:'0.5.39',settings:{{concurrency:3,segments:4,interfaces:[],networkMode:'system'}}}}),
            RenameQueue:async()=>0,DeleteQueue:async()=>0,RemoveFromQueue:async()=>0
          }}}}}};
        }})();""")
        page.goto(url);page.evaluate('window.ywdStartupReady')
        page.locator('#open-named-queues').click();page.locator('.queue-overview-card-open').click()
        selectors=[('.queue-member-remove:not(:disabled) svg',3)]
        if mode=='original':selectors.extend([('#queue-list-title',4.5),('.scheduler-row-action:not(.scheduler-row-delete):not(:disabled) svg',3),('.scheduler-row-delete:not(:disabled) svg',3)])
        for selector,target in selectors:
            loc=page.locator(selector).first;expect(loc).to_be_visible()
            row=loc.evaluate('''el=>{
              const rgba=s=>s.match(/[\\d.]+/g).map(Number);
              const lum=c=>c.slice(0,3).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0);
              const over=(top,bottom)=>top.slice(0,3).map((v,i)=>v*(top[3]??1)+bottom[i]*(1-(top[3]??1)));
              let layers=[];for(let p=el;p;p=p.parentElement)layers.push(rgba(getComputedStyle(p).backgroundColor));
              const bg=layers.reverse().reduce((base,layer)=>over(layer,base),[255,255,255]);
              const fg=over(rgba(getComputedStyle(el).color),bg);
              const a=lum(fg),b=lum(bg);return {fg,bg,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)};
            }''')
            print(mode,selector,row,flush=True)
            if not os.getenv('QUEUE_CONTRAST_OBSERVE'): assert row['ratio']>=target,(mode,selector,row,target)
        page.close()
if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE') or None,args=['--no-sandbox'])
            run(browser,f'http://127.0.0.1:{server.server_port}/');browser.close()
