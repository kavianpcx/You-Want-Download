"""Renderer route, bounded enumeration, keyboard/focus and selection fixture.
This is source-level coverage separately from native packaged playlist acceptance.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
BASE=Path(__file__).resolve().parents[1]
FIXTURE=r'''
const qaOriginalResolve=fixture.resolve;
fixture.playlistBatchCalls=[];
const qaItem=(i,url=i)=>({id:'entry-'+i,title:'QA track '+String(i).padStart(4,'0'),url:'https://www.youtube.com/watch?v=fixture-'+url,durationSeconds:31,creator:'Controlled fixture'});
const qaCollection=(raw,token)=>{const count=Number(new URL(raw).searchParams.get('list'));return {token,result:{kind:'playlist',source:'youtube',status:'verified-downloadable',title:'QA playlist '+count,collectionCount:count,enumeratedCount:count,formats:[],items:Array.from({length:count},(_,n)=>{const i=n+1,item=qaItem(i,count>=100&&i===count-1?1:i);if(count>=100&&i===4)item.availability='private';return item})}}};
fixture.resolve=(raw,token)=>raw.includes('/playlist?')?qaCollection(raw,token):{...qaOriginalResolve(raw,token),result:{...qaOriginalResolve(raw,token).result,canResolveCollection:raw.includes('&list=')}};
go.main.App.ResolveMediaCollection=async(raw,token)=>qaCollection(raw,token);
go.main.App.StartMixedMediaBatch=async links=>go.main.App.StartMediaBatch(links,'');
go.main.App.StartMediaBatch=async(links,token)=>{fixture.playlistBatchCalls.push({links,token});return {token:'batch-'+fixture.playlistBatchCalls.length,state:'review',collectionName:'Fixture reviewed',items:links.map((url,n)=>({id:'stable-'+n,url,position:n+1,status:'ready',result:{title:'QA track '+String(Number(url.match(/fixture-(\d+)/)?.[1]||1)).padStart(4,'0'),formats:[{id:'one',label:'MP4',extension:'mp4',downloadable:true,mode:'video-audio'}]}}))}};
go.main.App.CancelMediaBatch=async()=>{};
go.main.App.PreviewMediaBatchRequest=async(token,req)=>req.choices.map(c=>({id:c.id,eligible:true,formatId:'one',planToken:'fixture-preview',fileName:'fixture.mp4',sizeBytes:30}));
go.main.App.ConfirmMediaBatch=async()=>{throw Error('Unexpected admission')};
'''
def route(page,raw):
    page.keyboard.press('Control+n')
    field=page.locator('#add-url');expect(field).to_be_visible();field.fill(raw);click=page.locator('#paste-start');expect(click).to_be_enabled();click.click()
def run(page,design):
    route(page,'https://www.youtube.com/watch?v=fixture-1&list=10')
    expect(page.locator('#next-media-collection')).to_be_visible()
    expect(page.locator('#next-media-batch')).not_to_be_visible()
    assert page.evaluate('fixture.playlistBatchCalls.length')==0
    page.locator('#next-media-collection').click()
    panel=page.locator('#next-media-batch');expect(panel.locator('.next-batch-row')).to_have_count(10)
    expect(page.locator('#next-media-items')).to_have_count(0)
    expect(page.locator('dialog[open]')).to_have_count(1)
    assert page.evaluate('fixture.playlistBatchCalls[0].links.length')==10
    page.keyboard.press('Escape');expect(page.locator('#add-dialog')).not_to_be_visible()
    for count in (100,1000):
        route(page,'https://www.youtube.com/playlist?list='+str(count))
        rows=page.locator('#next-media-items li.next-playlist-row');expect(rows).to_have_count(25)
        summary=page.locator('#next-media-items-summary')
        expect(rows.nth(3).get_by_role('checkbox')).to_be_disabled()
        rows.first.locator('.next-playlist-identity').focus();page.keyboard.press('Space');expect(summary).to_contain_text('1 selected')
        page.keyboard.press('End');expect(rows.last).to_have_attribute('data-ordinal',str(count));expect(rows.nth(23)).to_contain_text('Repeated link');expect(rows.last.locator('.next-playlist-identity')).to_be_focused()
        page.keyboard.press('Shift+Space');expect(summary).to_contain_text(f'{count-2:,} selected')
        page.locator('#next-playlist-selection-toggle').click()
        page.locator('#next-media-items-clear').click()
        search=page.locator('#next-media-items-search');search.fill('QA track 0002');expect(rows).to_have_count(1);rows.first.get_by_role('checkbox').check()
        search.fill(f'QA track {count:04}');expect(rows).to_have_count(1);expect(summary).to_contain_text('1 off this page')
        rows.first.get_by_label('Item actions').click();rows.first.get_by_role('button',name='Review this item').click();expect(panel.locator('.next-batch-row')).to_have_count(1);expect(panel.locator('.next-batch-row')).to_contain_text(f'QA track {count:04}')
        page.locator('#next-mixed-back').click();expect(search).to_have_value(f'QA track {count:04}');expect(summary).to_contain_text('1 off this page')
        search.fill('QA track 0002');expect(rows.first.get_by_role('checkbox')).to_be_checked()
        page.keyboard.press('Escape');expect(search).to_have_value('');expect(page.locator('#add-dialog')).to_be_visible()
        page.keyboard.press('Escape');expect(page.locator('#add-dialog')).not_to_be_visible()
    print('PASS',design,'10 entries straight to the shared review; ambiguous watch no bulk inspection; 100+1000 bounded paged render, End/range, duplicate/private, hidden selection and preserved Back from item review')
if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/?existing'
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            for design in ('original','v2'):
                page=browser.new_page(viewport=dict(width=1440,height=900))
                page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+FIXTURE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
                page.goto(url);expect(page.locator('[data-id=older]')).to_be_visible();run(page,design);page.close()
            browser.close()
