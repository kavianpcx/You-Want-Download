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
# These are the native classifier's actual distinct contracts. A File description
# page is HTML (kind=webpage, source=wikimedia), not the bytes at upload.wikimedia.org.
WIKI='https://commons.wikimedia.org/wiki/File:Big_buck_bunny_ecu.ogv'
WIKI_DIRECT='https://upload.wikimedia.org/wikipedia/commons/c/c4/Big_buck_bunny_ecu.ogv'
ORDINARY_WEB='https://example.org/article'
WIKI_BRIDGE=r"""
const classifyForWiki=raw=>raw.startsWith('https://commons.wikimedia.org/wiki/File:')?{url:raw,kind:'webpage',source:'wikimedia',status:'partial-support'}:raw==='https://example.org/article'?{url:raw,kind:'webpage',source:'web',status:'partial-support'}:classify(raw);
const originalResolve=fixture.resolve;
fixture.resolve=(raw,token)=>{const reply=originalResolve(raw,token);if(classifyForWiki(raw).source==='wikimedia'){Object.assign(reply.result,{kind:'video',source:'wikimedia'});const f=reply.result.formats.find(f=>f.id==='video1');if(f)f.canHold=true;}return reply};
window.go.main.App.ClassifyLinks=async raws=>raws.map(classifyForWiki);
window.go.main.App.ClassifyLink=async raw=>{fixture.calls.push(['classify',raw]);return classifyForWiki(raw)};
window.go.main.App.HoldResolvedMedia=async(...args)=>{fixture.calls.push(['held-media',...args]);return 'held-id'};
"""
def configure_media(page,field,raw):
    before=page.evaluate("fixture.calls.filter(c=>c[0]==='resolve').length")
    fill_value(field,raw)
    button=page.locator('#paste-start')
    expect(button).to_contain_text('Configure selected media')
    expect(button).to_be_enabled()
    assert page.evaluate("fixture.calls.filter(c=>c[0]==='resolve').length")==before
    button.click()
def run(page,url,design):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+WIKI_BRIDGE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
    page.goto(url+'?existing')
    expect(page.locator('[data-id=older]')).to_be_visible()
    page.keyboard.press('Control+n')
    direct=page.locator('#add-url');dialog=page.locator('#add-dialog')
    expect(direct).to_be_visible()
    fill_value(direct,DIRECT)
    expect(page.locator('#paste-rows')).to_contain_text('ordinary.zip')
    expect(dialog.locator('#next-media-results')).to_have_count(0)
    for raw in (WIKI_DIRECT,ORDINARY_WEB):
        fill_value(direct,raw)
        expect(page.locator('#paste-rows')).to_contain_text(raw)
        expect(page.locator('#paste-start')).to_be_enabled()
        expect(dialog.locator('#next-media-results')).to_have_count(0)
        assert page.evaluate("raw=>!fixture.calls.some(c=>c[0]==='resolve'&&c[1]===raw)",raw)
    configure_media(page,direct,WIKI)
    output=dialog.locator('#next-media-results')
    expect(output).to_contain_text('Authorized fixture video')
    expect(dialog.locator('#next-inline-media-back')).to_be_visible()
    assert page.evaluate("raw=>fixture.calls.some(c=>c[0]==='resolve'&&c[1]===raw)",WIKI)
    page.locator('#next-inline-media-back').click()
    expect(direct).to_be_visible()
    configure_media(page,direct,VIDEO)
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
    output.locator('#next-media-contents-choices').get_by_role('radio',name='Audio only').click()
    expect(output.locator('#next-media-format')).to_have_value('audio1')
    output.locator('#next-media-contents-choices').get_by_role('radio',name='Video + Audio').click()
    expect(output.locator('#next-media-format')).to_have_value('video1')
    output.locator('#next-media-contents-choices').get_by_role('radio',name='Audio only').click()
    expect(output.locator('#next-media-format')).to_have_value('audio1')
    expect(output.locator('#next-media-size')).to_contain_text('1')
    assert page.evaluate("fixture.calls.filter(c=>c[0]==='confirmed-phase2-media').length===0")
    page.locator('#next-inline-media-back').click()
    expect(direct).to_be_visible()
    configure_media(page,direct,SPOTIFY)
    expect(output).to_contain_text('Metadata-only fixture')
    expect(output.locator('#next-media-download')).to_have_count(0)
    page.keyboard.press('Escape')
    expect(dialog).not_to_be_visible()
    page.keyboard.press('Control+n')
    configure_media(page,direct,VIDEO)
    expect(output.locator('#next-media-download')).to_be_enabled()
    output.locator('#next-media-download').click()
    wait_js(page,"fixture.calls.filter(c=>c[0]==='confirmed-phase2-media').length===1")
    expect(dialog).not_to_be_visible()
    page.keyboard.press('Control+n')
    configure_media(page,direct,WIKI)
    expect(output.locator('#next-media-download')).to_be_enabled()
    output.locator('.next-media-timing summary').click()
    output.get_by_role('button',name='Add to list').click()
    expect(output.locator('#next-media-download')).to_have_text('Add to list')
    output.locator('#next-media-download').click()
    wait_js(page,"fixture.calls.filter(c=>c[0]==='held-media').length===1")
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
