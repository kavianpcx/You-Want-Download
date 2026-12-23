"""Bounded renderer fixture for 10/100/1000 reviewed items, both interfaces.
No external provider requests or actual jobs are performed by this fixture.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE,fill_value
from next_phase2_features_ui import PHASE2
BASE=Path(__file__).resolve().parents[1]
BATCH=r'''
fixture.scale=10;fixture.batchStarts=[];
Object.assign(go.main.App,{
 StartMixedMediaBatch:async()=>go.main.App.StartMediaBatch(),
 CancelMediaBatch:async()=>{},
 StartMediaBatch:async()=>{const token='fixture-'+fixture.scale+'-'+fixture.batchStarts.length;fixture.batchStarts.push({token,size:fixture.scale});return {token,state:'review',collectionName:'Fixture collection '+token,collectionCount:fixture.scale,items:Array.from({length:fixture.scale},(_,i)=>({id:'stable-'+i,position:i+1,url:'https://example.test/media/'+i,status:i===2?'unavailable':'ready',message:i===2?'Restricted source':'',result:{title:'Track '+String(i+1).padStart(4,'0'),formats:i===2?[]:[{id:'one',label:'720p',downloadable:true,extension:'mp4'}]}}))}},
 PreviewMediaBatch:async()=>[],ConfirmMediaBatch:async()=>{throw Error('unexpected submission')}
});
'''
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
 with sync_playwright() as pw:
  browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  try:
   for design in ['original','v2']:
    page=browser.new_page(viewport={'width':1024,'height':690});page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+BATCH+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};");page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
    panel=page.locator('#next-media-batch')
    rows=panel.locator('.next-batch-row');master=panel.locator('.next-batch-master input');query=panel.get_by_role('textbox',name='Filter media batch results');summary=panel.get_by_role('status')
    for trial,size in enumerate((10,100,1000,10,100,1000)):
     page.evaluate('(size)=>fixture.scale=size',size);page.evaluate('window.openPastedDownloads(false)');expect(page.locator('#add-dialog')).to_be_visible();assert page.evaluate('()=>window.ywdMediaBatchOpen(["https://youtube.com/watch?v=fixture"],"collection-token")'), 'new batch route refused';expect(rows).to_have_count(min(size,25));expect(page.locator('#dialog-heading')).to_contain_text(f'fixture-{size}-{trial}');expect(summary).to_contain_text(f'{size-1} selected');expect(panel.locator('[data-entry-id=stable-2]').get_by_role('checkbox')).to_be_disabled();expect(master).to_be_checked()
     panel.get_by_role('button',name='Clear all selections').click();master.check();rows.nth(0).get_by_role('checkbox').uncheck();assert master.evaluate('(e)=>e.indeterminate');expect(summary).to_contain_text(f'{min(size,25)-2} selected')
     if size>25:panel.get_by_role('button',name=f'Select all available ({size-1})').click()
     else:master.check()
     expect(summary).to_contain_text(f'{size-1} selected');fill_value(query,f'Track {size:04}');expect(rows).to_have_count(1);expect(rows.first.get_by_role('checkbox')).to_be_checked();expect(summary).to_contain_text(f'{size-2} hidden');fill_value(query,'');expect(rows).to_have_count(min(size,25));expect(master).to_be_checked();assert panel.locator('button.next-primary').last.is_disabled();print('PASS',design,size,'bounded rows, tri-state, unavailable disabled, all-selection across filter; no automatic submission');page.locator('#next-mixed-back').click();expect(page.locator('#next-inline-mixed-region')).to_have_count(0);expect(page.locator('#add-url')).to_be_visible();page.locator('#add-dialog .paste-heading [data-paste-dismiss]').click();expect(page.locator('#add-dialog')).not_to_be_visible()
    # Reproduce the original CI race: close and reopen in the same async
    # browser task without waiting for a queued dialog close event. The public
    # opener must synchronously restore the stale batch before the new review.
    page.evaluate('(size)=>fixture.scale=size',10)
    await_open=page.evaluate('async()=>{await window.openPastedDownloads(false);return window.ywdMediaBatchOpen(["https://youtube.com/watch?v=fixture"],"collection-token")}')
    assert await_open
    expect(page.locator('#dialog-heading')).to_contain_text('fixture-10-6')
    reopened=page.evaluate('async()=>{document.querySelector("#add-dialog").close();fixture.scale=100;await window.openPastedDownloads(false);return window.ywdMediaBatchOpen(["https://youtube.com/watch?v=fixture"],"collection-token")}')
    assert reopened,'immediate fresh batch route refused'
    expect(page.locator('#dialog-heading')).to_contain_text('fixture-100-7')
    expect(rows).to_have_count(25)
    expect(page.locator('#next-inline-mixed-region')).to_have_count(1)
    page.locator('#next-mixed-back').click()
    expect(page.locator('#next-inline-mixed-region')).to_have_count(0)
    expect(page.locator('#add-url')).to_be_visible()
    print('PASS',design,'same-task close/reopen race uses fresh token and rows')
    page.close()
  finally:browser.close()
