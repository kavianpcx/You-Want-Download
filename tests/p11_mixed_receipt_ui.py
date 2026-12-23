"""Renderer regression: a confirmed receipt is immutable until review closes."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import argparse, os,json
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
from p8_mixed_decision_ui import SCRIPT
BASE=Path(__file__).resolve().parents[1]
def run(page,website,design,out,before):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+SCRIPT+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(website+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
 panel=page.locator('#next-media-batch');dialog=page.locator('#add-dialog')
 page.evaluate('window.openPastedDownloads(false)')
 assert page.evaluate("window.ywdMixedBatchOpen(['https://files.test/archive.zip','https://media.test/watch/2','https://files.test/tone.wav','https://media.test/watch/4','https://files.test/signed.zip?one=1','https://files.test/signed.zip?two=2'])")
 expect(panel.locator('.next-batch-row')).to_have_count(6)
 panel.get_by_role('button',name='Resolve conflict',exact=True).first.click();panel.get_by_role('button',name='Keep both filenames').click()
 confirm=panel.locator('.next-media-split>.next-primary')
 if not before:
  path=r'C:\Users\Long user name\Downloads\Media\Music\Selected outputs'
  dest=panel.get_by_role('textbox',name='Save to');dest.fill(path);expect(dest).to_have_value(path)
  page.wait_for_function('(path)=>fixture.requests.at(-1).req.directory===path',arg=path)
  expect(confirm).to_be_enabled();confirm.focus()
  preview=panel.locator('.next-mixed-path-preview');expect(preview).to_have_text(r'C:\…\Media\Music\Selected outputs')
  expect(preview).to_be_visible();expect(dest).to_have_value(path)
  dest.focus();expect(preview).not_to_be_visible();expect(dest).to_have_value(path)
  confirm.focus();page.screenshot(path=str(out/f'{design}-path-preview.png'))
 expect(confirm).to_be_enabled();confirm.click()
 receipt=panel.locator('#next-media-batch-receipts');expect(receipt).to_contain_text('Added')
 assert page.evaluate('fixture.confirmed.length')==1
 saved=receipt.inner_text()
 page.screenshot(path=str(out/f'{design}-receipt.png'))
 if before:
  panel.get_by_role('textbox',name='Filter media batch results').fill('signed')
  expect(receipt).to_have_count(0)
  page.screenshot(path=str(out/f'{design}-receipt-lost.png'))
  result={'receipt_before':saved,'disappeared_after_filter':True,'admissions':1}
 else:
  assert not panel.locator('.next-batch-controls>input').is_visible()
  assert not panel.locator('.next-batch-master').is_visible()
  assert not panel.get_by_role('button',name='Clear all selections').is_visible()
  assert not confirm.is_visible()
  expect(panel.get_by_role('button',name='Close review',exact=True)).to_be_enabled()
  # Script-dispatched edits still cannot recreate a committed review.
  panel.locator('.next-batch-controls>input').evaluate("e=>{e.value='signed';e.dispatchEvent(new Event('input',{bubbles:true}))}")
  assert receipt.inner_text()==saved
  assert page.evaluate('fixture.confirmed.length')==1
  panel.get_by_role('button',name='Close review',exact=True).click();expect(dialog).not_to_be_visible()
  result={'receipt_before':saved,'receipt_immutable':True,'admissions':1,'closed':True}
 (out/f'{design}-result.json').write_text(json.dumps(result,indent=2))
 print('PASS' if not before else 'REPRODUCED',design,result)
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
