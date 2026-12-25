"""Exercise the shipped filename input with a controlled transfer snapshot."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler

root = Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=root/'frontend/dist')) as server:
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'), args=['--no-sandbox'])
            for shell in ('original', 'v2'):
                for w,h in ((800,560),(1440,900)):
                    page = browser.new_page(viewport={'width':w,'height':h})
                    page.add_init_script(BRIDGE+f"go.main.App.InterfaceDesign=async()=>'{shell}';go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
                    page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
                    row = page.locator('[data-id=older]')
                    expect(row).to_be_visible()
                    page.evaluate("()=>{Object.assign(fixture.jobs[0],{fileName:'Archive.zip',status:'downloading',speed:128000});fixture.emit()}")
                    field = page.locator('#search')
                    expect(field).to_be_visible()
                    top = page.locator('#download-list').bounding_box()['y']
                    field.click()
                    field.press_sequentially('archive')
                    expect(row).to_contain_text('Archive.zip')
                    expect(page.locator('[data-id=failed]')).to_have_count(0)
                    expect(field).to_be_focused()
                    assert abs(page.locator('#download-list').bounding_box()['y']-top)<=2
                    if shell=='v2':
                        page.locator('.v2-local-search button').click()
                        expect(field).to_be_focused()
                    else:
                        field.fill('')
                    expect(field).to_have_value('')
                    expect(page.locator('[data-id=failed]')).to_be_visible()
                    print('PASS',shell,w,h,'active filename, stable list, clear',flush=True)
                    page.close()
    finally:
        server.shutdown()
        thread.join()
