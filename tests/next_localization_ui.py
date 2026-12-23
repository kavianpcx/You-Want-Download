"""Independent renderer locale checks; no claim of native Windows DPI testing."""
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
LOCALES=['fa','ar','es','tr','fr','de','ja','ko','zh-Hans']

def check(page,url,interface,lang,width,height):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{interface}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};")
 page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible();wait_js(page,"Boolean(window.ywdSetLanguage) && (document.documentElement.dataset.interfaceDesign==='v2')==="+("true" if interface=="v2" else "false"));
 assert page.evaluate('Boolean(window.ywdNextCopy)'), 'Actual index must load Next localization script'
 page.set_viewport_size({'width':width,'height':height});page.evaluate(f"window.ywdSetLanguage('{lang}')")
 def text(key):return page.evaluate("([l,k])=>window.ywdNextLocaleCopy[l].get(k)",[lang,key])
 # New navigation, traffic and media critical controls localize on initial draw.
 page.locator('[data-view=media]').click();expect(page.locator('#next-heading')).to_have_text(text('Media'));expect(page.locator('#next-media-analyze')).to_have_text(text('Inspect link'));expect(page.locator('#next-traffic-mode')).to_have_attribute('aria-label',text('Traffic mode'))
 assert page.locator('#next-media-url').get_attribute('dir')=='ltr';assert page.locator('html').get_attribute('lang')==lang
 if interface=='v2' and lang in ['fa','ar']:assert page.locator('html').get_attribute('dir')=='rtl'
 expect(page.locator('#next-media-url')).to_be_visible();page.locator('#next-media-url').focus();assert page.evaluate("document.activeElement.id==='next-media-url'")
 fill_value(page.locator('#next-media-url'),VIDEO);page.locator('#next-media-analyze').click();expect(page.locator('#next-media-download')).to_have_text(text('Download media'));expect(page.locator('#next-media-url')).to_have_value(VIDEO)
 assert page.locator('#next-media-mode').locator('option[value="video-audio"]').text_content()==text('Video + Audio')
 # Render exact data whose values equal UI strings. Metadata label, filename, and
 # URL must remain unchanged after switching away and back.
 page.evaluate("""()=>{const owner=document.querySelector('#next-media-results');for(const [id,value] of [['locale-user-file','Media'],['locale-user-path','C:/Collections/Waiting.zip'],['locale-user-url','https://files.example/Media.zip']]){const n=document.createElement('span');n.id=id;n.dataset.noTranslate='';n.textContent=value;owner.append(n)}}""")
 expect(page.locator('#locale-user-file')).to_have_text('Media');expect(page.locator('#locale-user-path')).to_have_text('C:/Collections/Waiting.zip');expect(page.locator('#locale-user-url')).to_have_text('https://files.example/Media.zip')
 # Native list options retain semantic values and localized accessibility names.
 page.locator('#next-media-mode').select_option('audio-only');expect(page.locator('#next-media-format')).to_have_value('audio1')
 page.evaluate("ywdSetLanguage('en')");expect(page.locator('#next-media-analyze')).to_have_text('Inspect link');expect(page.locator('#next-media-mode').locator('option[value="video-audio"]')).to_have_text('Video + Audio')
 page.evaluate(f"ywdSetLanguage('{lang}')");expect(page.locator('#next-media-analyze')).to_have_text(text('Inspect link'));assert page.locator('#next-media-mode').input_value()=='audio-only'
 # Localized dialogs, keyboard close, and actual accessible headings.
 page.evaluate("fixture.collections[0].name='Media'");page.locator('[data-view=collections]').click();expect(page.locator('.next-collection-card h2').first).to_have_text('Media');expect(page.locator('#next-heading')).to_have_text(text('Collections'));page.locator('#next-collection-create').click();d=page.locator('dialog.next-dialog[open]');expect(d.get_by_role('button',name=text('Save collection'))).to_be_visible();page.keyboard.press('Escape');expect(d).to_have_count(0)
 page.get_by_role('button',name=text('Smart rules'),exact=True).click();page.locator('#next-rules-panel').get_by_role('button',name=text('New rule')).click();d=page.locator('dialog.next-rule-dialog[open]');expect(d.get_by_role('button',name=text('Save rule'))).to_be_visible()
 # Require controls fit viewport horizontally; vertical scroll is permitted.
 assert page.evaluate("""()=>{const d=document.querySelector('dialog.next-rule-dialog[open]');const r=d.getBoundingClientRect();return r.left>=-1&&r.right<=innerWidth+1&&d.scrollWidth<=d.clientWidth+2}"""),f'{interface} {lang} {width} rule dialog horizontal overflow'
 page.keyboard.press('Escape');expect(d).to_have_count(0)
 print(f'PASS {interface} {lang} {width}×{height} localized labels, native-option semantics, mixed-direction data, focus and dialog geometry')

if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   try:
    for design in ['original','v2']:
     for lang in os.getenv('YWD_LOCALE_QA_LANGUAGES',','.join(LOCALES)).split(','):
      for width,height in ([(800,560),(1024,690),(1440,900)] if lang in ['fa','ar','de'] else [(800,560)]):
       p=browser.new_page(viewport={'width':width,'height':height});check(p,url,design,lang,width,height);p.close()
   finally:browser.close()
