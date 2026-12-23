"""P14 source renderer fixture, not evidence of native packaged Windows behavior."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
ROOT=Path(__file__).resolve().parents[1]
def run(p,url,design):
    p.add_init_script(BRIDGE+NEXT_BRIDGE+f"""
    window.go.main.App.InterfaceDesign=async()=>'{design}';
    window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};
    window.go.main.App.ListVirtualCollections=async()=>[{{id:'large',name:'Large files',kind:'virtual',jobIds:[],count:0}}]
    """)
    p.goto(url+'?existing');expect(p.locator('[data-id=older]')).to_be_visible()
    p.locator('[data-view=collections]').click()
    p.get_by_role('button',name='View downloads: Large files').click()
    title=p.locator('.v2-download-heading h1' if design=='v2' else '#page-title')
    expect(title).to_have_text('Large files')
    expect(p.get_by_role('heading',name='No downloads match this collection',exact=True)).to_be_visible()
    expect(p.locator('#next-collection-scope')).to_contain_text('0 files')
    assert p.locator('#next-collection-scope').bounding_box()['y']<p.locator('#download-list').bounding_box()['y']
    if os.getenv('P14_COLLECTION_SHOTS'):p.screenshot(path=str(Path(os.getenv('P14_COLLECTION_SHOTS'))/(design+'-empty-collection.png')))
    p.get_by_role('button',name='Show all downloads').click()
    expect(title).to_have_text('All downloads')
    p.locator('#new-download').click()
    dialog=p.locator('#add-dialog')
    if not dialog.count():dialog=p.locator('dialog[open]')
    p.locator('#add-url').fill('https://files.example/fixture.zip')
    expect(p.get_by_role('combobox',name='Folder organization')).to_be_hidden();p.locator('.paste-folder-options>summary').click()
    mode=p.get_by_role('combobox',name='Folder organization')
    expect(mode).to_have_value('direct')
    p.locator('#browse-directory').click();mode.select_option('Archives')
    expect(p.locator('.next-folder-organization p')).to_contain_text('/selected folder/Archives/fixture.zip')
    mode.select_option('custom');p.get_by_role('textbox',name='Subfolder name').fill('..')
    expect(p.locator('#paste-start')).to_be_disabled()
    p.get_by_role('textbox',name='Subfolder name').fill('Test folder')
    expect(p.locator('#paste-start')).to_be_enabled()
    expect(p.locator('.next-folder-organization p')).to_contain_text('/selected folder/Test folder/fixture.zip')
    if os.getenv('P14_COLLECTION_SHOTS'):p.screenshot(path=str(Path(os.getenv('P14_COLLECTION_SHOTS'))/(design+'-destination-preview.png')))
    p.locator('#paste-start').click()
    expect(p.locator('dialog[open]')).to_have_count(0)
    assert p.evaluate("fixture.calls.filter(c=>c[0]==='batch').at(-1)[1].directory")== '/selected folder/Test folder'
    print('PASS',design)
if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            for design in ['original','v2']:
                p=b.new_page(viewport={'width':1024,'height':768});run(p,f'http://127.0.0.1:{server.server_port}/',design);p.close()
            b.close()
