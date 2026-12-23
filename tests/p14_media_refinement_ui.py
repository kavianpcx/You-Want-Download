"""Renderer interaction / layout checks for the P14 media refinement.
No network media or packaged Windows claims: Wails fixtures + Chromium.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE,fill_value,wait_js,VIDEO
from next_phase2_features_ui import PHASE2
BASE=Path(__file__).resolve().parents[1]
def run(page,url,interface):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{interface}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};")
    page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
    wait_js(page,"(document.documentElement.dataset.interfaceDesign==='v2')==="+('true' if interface=='v2' else 'false'))
    page.locator('[data-view=media]').click()
    fill_value(page.locator('#next-media-url'),VIDEO)
    page.locator('#next-media-analyze').click()
    result=page.locator('#next-media-results')
    expect(result).to_contain_text('Authorized fixture video')
    expect(result.locator('.next-thumbnail')).to_be_visible()
    expect(result.locator('.next-thumbnail')).to_have_attribute('aria-label','Artwork unavailable')
    expect(page.locator('#next-media-download')).to_be_enabled()
    receipt=page.locator('#next-media-download').bounding_box()
    assert receipt['y']+receipt['height']<850,receipt
    for width,height in [(1440,900),(800,560)]:
        page.set_viewport_size({'width':width,'height':height})
        page.locator('#next-media-download').scroll_into_view_if_needed()
        expect(page.locator('#next-media-download')).to_be_in_viewport()
        if os.environ.get('P14_MEDIA_SCREENSHOTS'):page.screenshot(path=Path(os.environ['P14_MEDIA_SCREENSHOTS'])/f'{interface}-review-{width}x{height}.png')
    page.locator('#next-media-mode').select_option('audio-only')
    expect(page.locator('#next-media-format')).to_have_value('audio1')
    # Explicit optional category and invalid custom path; no directory mutation on preview.
    if page.evaluate('!!window.ywdFolderOrganization'):
        folder_options=page.locator('#next-media-results details').filter(has_text='Folder organization')
        folder_options.locator('summary').click()
        organizer=folder_options.get_by_role('combobox',name='Folder organization')
        organizer.select_option('Music')
        expect(folder_options).to_contain_text('/downloads/Music/Fixture.m4a')
        assert page.evaluate("document.querySelector('#next-media-folder').ywdChosenDirectory()==='/downloads/Music'")
        organizer.select_option('custom')
        fill_value(folder_options.get_by_role('textbox',name='Subfolder name'),'../invalid')
        expect(page.locator('#next-media-download')).to_be_disabled()
        organizer.select_option('direct')
        expect(page.locator('#next-media-download')).to_be_enabled()
        folder_options.locator('summary').click()
    presets=page.locator('#next-media-presets')
    presets.locator('summary').click()
    presets.get_by_role('button',name='New preset').click()
    modal=page.locator('.next-media-preset-dialog[open]')
    fill_value(modal.get_by_role('textbox',name='Name',exact=True),'Precision review')
    modal.get_by_role('combobox',name='Media type').select_option('audio-only')
    expect(modal.get_by_role('combobox',name='Preferred maximum resolution')).not_to_be_visible()
    modal.get_by_role('combobox',name='Output container').select_option('m4a')
    expect(modal.locator('#next-preset-naming-sample')).to_have_text('Example: Example title.m4a')
    for width,height in [(800,560),(1440,900)]:
        page.set_viewport_size({'width':width,'height':height})
        expect(modal.get_by_role('button',name='Save preset')).to_be_in_viewport()
        expect(modal.get_by_role('button',name='Cancel')).to_be_in_viewport()
        if os.environ.get('P14_MEDIA_SCREENSHOTS'):page.screenshot(path=Path(os.environ['P14_MEDIA_SCREENSHOTS'])/f'{interface}-preset-{width}x{height}.png')
    modal.get_by_role('button',name='Save preset').click()
    expect(presets).to_contain_text('Precision review')
    assert not page.evaluate("fixture.calls.some(c=>c[0]==='confirmed-phase2-media')")
    if page.evaluate('!!window.ywdFolderOrganization'):
        presets.locator('summary').click()
        folder_options=page.locator('#next-media-results details').filter(has_text='Folder organization')
        folder_options.locator('summary').click()
        folder_options.get_by_role('combobox',name='Folder organization').select_option('Music')
        page.locator('#next-media-download').click()
        wait_js(page,"fixture.calls.filter(c=>c[0]==='confirmed-phase2-media'&&c[3]==='/downloads/Music').length===1")
        assert page.evaluate("fixture.calls.filter(c=>c[0]==='confirmed-phase2-media').length===1")
    print(f'PASS {interface}: compact preview/action, no generic empty artwork, valid mode toggles, preset save/preview, compact footer')
if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            for interface in ['original','v2']:
                page=browser.new_page(viewport={'width':1440,'height':900})
                run(page,f'http://127.0.0.1:{server.server_port}/',interface)
                page.close()
            browser.close()
