"""Verify actual schedule action hit targets while the schedule panel scrolls."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from design_v2_dialogs import fixture, Handler
ROOT=Path(__file__).resolve().parents[1]
EVIDENCE=os.getenv('YWD_NEXT_PHASE2_SCREENSHOTS')
with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=ROOT/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':800,'height':560},reduced_motion='reduce')
        page.add_init_script(fixture);page.goto(f'http://127.0.0.1:{server.server_port}/')
        page.locator('#open-named-queues').click();page.locator('.queue-overview-card-open').first.click();expect(page.locator('#queues-dialog[open]')).to_be_visible()
        for w,h in ((800,560),(1024,690),(1440,900)):
            page.set_viewport_size({'width':w,'height':h})
            tab=page.locator('#queue-tab-schedule')
            if tab.is_visible():tab.click()
            panel=page.locator('#queue-schedule-panel');expect(panel).to_be_visible()
            # Keep current state; open repeat/timeline to exercise the tall form.
            page.locator('#queue-mode-repeat').check();page.locator('#queue-start-enabled').check();page.locator('#queue-end-enabled').check()
            for offset in (0,10000):
                panel.evaluate('(e,offset)=>e.scrollTop=offset',offset)
                for name in ('#queue-set','#queue-clear'):
                    b=page.locator(name);expect(b).to_be_visible()
                    assert b.evaluate('''e=>{const r=e.getBoundingClientRect();const p=e.closest('#queue-schedule-panel').getBoundingClientRect();const hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.top>=p.top-1&&r.bottom<=p.bottom+1&&(hit===e||e.contains(hit))}'''),(w,h,offset,name,b.bounding_box(),panel.bounding_box())
                if EVIDENCE:
                    target=Path(EVIDENCE)/f'queue-{w}x{h}-{offset}.png';target.parent.mkdir(parents=True,exist_ok=True);page.screenshot(path=target)
        browser.close()
    print('PASS: V2 Save/Clear remain within schedule scroll viewport and center hit targets at top and bottom, 800×560, 1024×690 and 1440×900')
