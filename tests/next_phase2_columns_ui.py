"""Independent renderer QA for Original table columns, compact layout and selection.

Uses the actual frontend and deterministic native bridge; no real desktop or DPI
claim. Reload verifies preference persistence and original immutable IDs.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,time
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
BASE=Path(__file__).resolve().parents[1]

def check(page):
    page.add_init_script(BRIDGE+'''
window.go.main.App.InterfaceDesign=async()=>'original';
window.go.main.App.ConfirmInterfaceDesignReady=async()=>{};
fixture.jobs[0].priority='high';fixture.jobs[0].createdAt='2026-12-01T10:00:00Z';
fixture.jobs[1].priority='low';fixture.jobs[2].createdAt='2026-12-02T10:00:00Z';
''')
    page.goto(URL+'?existing')
    page.locator('[data-id=older]').wait_for()
    opener=page.get_by_role('button',name='Customize table columns');expect(opener).to_be_visible()
    header=page.locator('.table-header');row=page.locator('[data-id=older]');complete=page.locator('[data-id=complete]')
    original_ids=page.locator('#download-list .download-row').evaluate_all('(rs)=>rs.map(r=>r.dataset.id)')
    opener.click();d=page.locator('#next-columns-dialog');expect(d).to_be_visible()
    size=d.locator('[data-column=size]');size.get_by_role('checkbox').uncheck()
    pri=d.locator('[data-column=priority]');pri.get_by_role('checkbox').check()
    done=d.get_by_role('button',name='Done');done.click();expect(d).to_be_hidden()
    expect(header.locator('.col-size')).to_be_hidden();expect(row.locator('.size-cell')).to_be_hidden()
    expect(header.locator('.col-priority')).to_be_visible();expect(row.locator('.column-priority')).to_have_text('High')
    assert row.evaluate("e=>e.dataset.id")=='older'
    # Width edits and reorder from actual dialog should persist across reloads.
    opener.click();width=d.get_by_role('spinbutton',name='Priority width');width.evaluate("e=>{e.value='144';e.dispatchEvent(new Event('change',{bubbles:true}))}")
    prior_order=page.evaluate("JSON.parse(localStorage.getItem('ywd-original-columns-v1')).order")
    d.get_by_role('button',name='Move Priority earlier').click();done.click()
    prefs=page.evaluate("JSON.parse(localStorage.getItem('ywd-original-columns-v1'))")
    assert prefs['widths']['priority']==144 and prefs['order'].index('priority')==prior_order.index('priority')-1
    page.reload();expect(opener).to_be_visible();expect(header.locator('.col-size')).to_be_hidden();expect(row.locator('.column-priority')).to_have_text('High')
    assert page.evaluate("JSON.parse(localStorage.getItem('ywd-original-columns-v1')).order")==prefs['order']
    assert page.locator('#download-list .download-row').evaluate_all('(rs)=>rs.map(r=>r.dataset.id)')==original_ids
    # Keyboard column resize uses real separator and persists stored width.
    grip=page.get_by_role('separator',name='Resize Priority column');expect(grip).to_be_visible();grip.press('ArrowRight')
    updated=page.evaluate("JSON.parse(localStorage.getItem('ywd-original-columns-v1')).widths.priority")
    assert updated==152,updated
    # Filter and sorting use stable IDs: one row selected, then clear expressly.
    check=row.locator('input[type=checkbox]');check.check()
    clear=page.locator('#next-clear-selection');expect(clear).to_be_visible();clear.click();expect(check).not_to_be_checked()
    # Theme + compact changes may hide optional columns but never corrupt preferences.
    for theme in ['classic','cinema','light','cute','matrix','black']:
        page.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
        for w,h in [(800,560),(1024,690),(1440,900)]:
            page.set_viewport_size({'width':w,'height':h});page.wait_for_timeout(60)
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),(theme,w)
            assert page.evaluate("JSON.parse(localStorage.getItem('ywd-original-columns-v1')).widths.priority")==152,(theme,w)
            expect(row.locator('.file-cell')).to_be_visible();expect(row.locator('.row-controls')).to_be_visible()
            # Headers and row cells agree on actual visible optional columns.
            # Measure both elements in one renderer frame (separate UIA/CDP calls
            # can straddle ResizeObserver). A bounded wait permits that frame,
            # but a persistent mismatch must still fail.
            compare="() => {const a=document.querySelector('.table-header .col-priority'),b=document.querySelector('[data-id=older] .column-priority');const visible=e=>e&&e.getClientRects().length>0&&getComputedStyle(e).visibility!=='hidden';return [visible(a),visible(b)]}"
            end=time.monotonic()+.5
            while time.monotonic()<end:
                pair=page.evaluate(compare)
                if pair[0]==pair[1]: break
                page.wait_for_timeout(16)
            assert pair[0]==pair[1],(theme,w,pair)
    # Unknown completion date is not synthesized from creation or current time.
    opener.click();d.locator('[data-column=completed]').get_by_role('checkbox').check();done.click()
    expect(complete.locator('.column-completed')).to_have_text('—')
    opener.click();d.get_by_role('button',name='Reset defaults').click();done.click()
    expect(header.locator('.col-size')).to_be_visible();expect(header.locator('.col-priority')).to_be_hidden()
    print('PASS Original columns: hide/show, order/width persistence, keyboard resize, stable IDs, clear selection, honest date, six themes × three widths')

if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start();URL=f'http://127.0.0.1:{server.server_port}/'
    with sync_playwright() as pw:
      browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
      try:check(browser.new_page(viewport={'width':1440,'height':900}))
      finally:browser.close()
