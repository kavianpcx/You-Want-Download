"""Renderer repro of the P11 mislabelled return path, preserving actual callbacks.
Native mixed/browser handoff remains separate packaged acceptance.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import argparse, os,json
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
from p8_playlist_route import FIXTURE,route
BASE=Path(__file__).resolve().parents[1]
def run(page,website,design,out,before):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+FIXTURE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(website+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
 panel=page.locator('#next-media-batch');dialog=page.locator('#add-dialog')
 # The ordinary paste and browser mixed route both have an onBack callback
 # restoring the original draft; callback presence does not imply collection.
 page.evaluate('window.openPastedDownloads(false)')
 assert page.evaluate("""()=>{fixture.backCalls=0;return window.ywdMixedBatchOpen(['https://files.test/test.zip','https://media.test/watch/2'],{onBack:()=>{fixture.backCalls++}})}""")
 expect(panel.locator('.next-batch-row')).to_have_count(2)
 back=page.locator('#next-mixed-back');expect(back).to_have_text('Back to collection' if before else 'Back to links')
 ordinary=back.inner_text()
 page.screenshot(path=str(out/f'{design}-ordinary-back.png'))
 back.click();assert page.evaluate('fixture.backCalls')==1
 expect(dialog).to_be_visible();expect(panel).not_to_be_visible()
 page.keyboard.press('Escape');expect(dialog).not_to_be_visible()
 # Actual production collection enumeration's selected-item review uses a
 # distinct restorePlaylist callback, and must still return to its saved page.
 route(page,'https://www.youtube.com/playlist?list=100')
 rows=page.locator('#next-media-items li.next-playlist-row');expect(rows).to_have_count(25)
 search=page.locator('#next-media-items-search');search.fill('QA track 0002');expect(rows).to_have_count(1);rows.first.get_by_role('checkbox').check()
 search.fill('QA track 0100');expect(rows).to_have_count(1)
 menu=rows.first.get_by_label('Item actions');menu.click()
 rows.first.get_by_role('button',name='Review this item').click();expect(panel.locator('.next-batch-row')).to_have_count(1)
 expect(back).to_have_text('Back to collection')
 page.screenshot(path=str(out/f'{design}-collection-back.png'))
 back.click();expect(search).to_have_value('QA track 0100');expect(rows).to_have_count(1)
 search.fill('QA track 0002');expect(rows.first.get_by_role('checkbox')).to_be_checked()
 page.keyboard.press('Escape');expect(search).to_have_value('');expect(dialog).to_be_visible()
 page.keyboard.press('Escape');expect(dialog).not_to_be_visible()
 record={'shell':design,'ordinary_return_label':ordinary,'ordinary_callback_invocations':1,'actual_collection_return_label':'Back to collection','collection_search_restored':True,'collection_hidden_selection_preserved':True,'admissions':0,'renderer_fixture_only':True}
 (out/f'{design}-scope.json').write_text(json.dumps(record,indent=2));print('REPRODUCED' if before else 'PASS',record)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--before',action='store_true');p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start()
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   for design in ('original','v2'):
    page=browser.new_page(viewport={'width':1440,'height':900})
    run(page,f'http://127.0.0.1:{server.server_port}/',design,a.out,a.before);page.close()
   browser.close()
