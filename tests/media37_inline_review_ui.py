"""Renderer-only fixture: shared media region in the actual Add URLs dialog."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE,fill_value,wait_js,VIDEO,DIRECT,SPOTIFY
from next_phase2_features_ui import PHASE2
ROOT=Path(__file__).resolve().parents[1]
def run(page,url,design):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
    page.goto(url+'?existing')
    expect(page.locator('[data-id=older]')).to_be_visible()
    page.keyboard.press('Control+n')
    direct=page.locator('#add-url');dialog=page.locator('#add-dialog')
    expect(direct).to_be_visible()
    fill_value(direct,DIRECT)
    expect(page.locator('#paste-rows')).to_contain_text('ordinary.zip')
    expect(dialog.locator('#next-media-results')).to_have_count(0)
    fill_value(direct,VIDEO)
    output=dialog.locator('#next-media-results')
    expect(output).to_contain_text('Authorized fixture video')
    expect(page.locator('dialog[open]')).to_have_count(1)
    expect(dialog.locator('.paste-footer')).not_to_be_visible()
    expect(output.locator('#next-media-download')).to_be_enabled()
    for theme in ['classic','cinema','light','cute','matrix','black']:
      for width,height in [(1440,900),(1024,768),(1000,660),(800,560)]:
        page.set_viewport_size(dict(width=width,height=height))
        page.evaluate("(theme)=>{document.documentElement.dataset.theme=theme}",theme)
        for direction in ['ltr','rtl']:
          page.evaluate("(direction)=>{document.documentElement.dir=direction}",direction)
          expect(output.locator('#next-media-download')).to_be_in_viewport()
          assert dialog.evaluate('(e)=>e.scrollWidth<=e.clientWidth+2')
    page.evaluate("()=>{document.documentElement.dir='ltr'}")
    output.locator('#next-media-mode').select_option('audio-only')
    expect(output.locator('#next-media-format')).to_have_value('audio1')
    expect(output.locator('#next-media-size')).to_contain_text('1')
    assert page.evaluate("fixture.calls.filter(c=>c[0]==='confirmed-phase2-media').length===0")
    page.locator('#next-inline-media-back').click()
    expect(direct).to_be_visible()
    fill_value(direct,SPOTIFY)
    expect(output).to_contain_text('Metadata-only fixture')
    expect(output.locator('#next-media-download')).to_have_count(0)
    page.keyboard.press('Escape')
    expect(dialog).not_to_be_visible()
    page.keyboard.press('Control+n')
    fill_value(direct,VIDEO)
    expect(output.locator('#next-media-download')).to_be_enabled()
    output.locator('#next-media-download').click()
    wait_js(page,"fixture.calls.filter(c=>c[0]==='confirmed-phase2-media').length===1")
    expect(dialog).not_to_be_visible()
    print(f'PASS {design}: inline direct/media/metadata-only, 48 viewport/theme/RTL combinations, mode and one confirmation fixture')
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start()
  with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
    for design in ['original','v2']:
      page=browser.new_page(viewport=dict(width=1440,height=900),reduced_motion='reduce')
      run(page,f'http://127.0.0.1:{server.server_port}/',design)
      page.close()
    browser.close()
