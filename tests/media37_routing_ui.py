"""Renderer checks shared pasted-link routing and admission. No real network/provider claims."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler
from next_generation_ui import NEXT_BRIDGE

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = r"""
window.routeCalls=[];
window.directCalls=[];
window.pendingClasses=[];
window.go.main.App.ReviewPastedLinks = async text=>{const seen=new Set();return text.trim().split(/\s+/).map(url=>{let status=!/^https?:/.test(url)?'unsupported':seen.has(url)?'duplicate':'valid';seen.add(url);return {url,status}})};
fixture.mixedRequests=[];fixture.mixedConfirmations=[];fixture.mixedCancels=[];fixture.batchSnapshot=null;
const batchRow=(url,i)=>{const direct=!url.includes('media.example'),bad=url.includes('unavailable');return {id:'item-'+(i+1),direct,url,position:i+1,status:bad?'unavailable':'ready',message:bad?'Fixture source unavailable':'',result:{title:direct?'':url.split('/').pop(),formats:direct||bad?[]:[{id:'video1',mode:'video-audio',downloadable:true,label:'Video MP4'},{id:'audio1',mode:'audio-only',downloadable:true,label:'Audio M4A'}]}}};
Object.assign(window.go.main.App,{
 StartMediaBatch:async()=>{throw Error('wrong route')},
 StartMixedMediaBatch:async urls=>{fixture.mixedRequests.push(urls);fixture.batchSnapshot={mixed:true,token:'draft-'+fixture.mixedRequests.length,state:'review',items:urls.map(batchRow)};if(fixture.delayMixed)return new Promise(resolve=>fixture.pendingMixed=()=>resolve(fixture.batchSnapshot));return fixture.batchSnapshot},
 MediaBatch:async()=>fixture.batchSnapshot,
 CancelMediaBatch:async token=>{fixture.mixedCancels.push(token);fixture.batchSnapshot.state='cancelled'},
 PreviewMediaBatchRequest:async(token,req)=>req.choices.map(c=>({id:c.id,formatId:c.formatId||'',eligible:true,fileName:c.id+'.zip',finalPath:req.directory+'/'+c.id+'.zip'})),
 ConfirmMediaBatch:async(token,req)=>{fixture.mixedConfirmations.push({token,req});const rows=req.choices.map((c,i)=>({id:c.id,jobId:i===1?'':'job-'+i,status:i===1?'failed':'accepted',message:i===1?'Fixture admission rejected':''}));fixture.batchSnapshot.state='submitted';fixture.batchSnapshot.items.forEach(row=>{const receipt=rows.find(r=>r.id===row.id);if(receipt)Object.assign(row,{status:receipt.status,jobId:receipt.jobId,message:receipt.message});else if(row.status==='ready')row.status='not-selected'});return rows},
 ReviewBatch:async urls=>urls.map(url=>({url})),
});
window.go.main.App.ClassifyLinks = async links=>{
 const result=links.map(url=>({url,kind:url.includes('media.example')?'video':'direct-file',source:url.includes('media.example')?'fixture':'direct'}));
 if(links.some(link=>link.includes('stale')))return new Promise(resolve=>pendingClasses.push(()=>resolve(result)));
 return result;
};
window.go.main.App.AddReviewedDownloads = async data=>{directCalls.push(data.urls);return data.urls.map((_,i)=>'id-'+i)};
window.go.main.App.Clipboard=async()=>'';
"""
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        for design in ('original','v2'):
            page=browser.new_page(viewport={'width':1024,'height':768})
            page.add_init_script(BRIDGE+NEXT_BRIDGE+FIXTURE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
            page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
            expect(page.locator('[data-id=older]')).to_be_visible()
            # Exercise the shared routing boundary independently of configuration UI.
            page.evaluate("() => {window.ywdNextInspectAdd=async(raw,valid,context)=>{if(!valid())return false;routeCalls.push(raw);context?.onAccepted?.('media-id');return true}}")
            page.evaluate("() => window.openPastedDownloads(false)")
            field=page.locator('#add-url');dialog=page.locator('#add-dialog')
            field.fill('https://media.example/stale')
            page.wait_for_function('() => pendingClasses.length === 1')
            field.fill('https://files.example/archive.zip?x=a%2Cb&sig=Case')
            expect(page.locator('#paste-start')).to_be_enabled()
            page.evaluate("() => pendingClasses.shift()()")
            assert page.evaluate('() => routeCalls.length===0')
            page.locator('#paste-start').click()
            expect(dialog).not_to_be_visible()
            page.wait_for_function('() => directCalls.length===1')
            assert page.evaluate('() => directCalls[0][0]') == 'https://files.example/archive.zip?x=a%2Cb&sig=Case'
            # Mixed draft has exactly one native Add dialog and no transfer
            # until the explicit, unified final confirmation.
            direct='https://files.example/direct.zip?sig=Case%2B1'
            signed='https://files.example/direct.zip?sig=Case%2B2'
            video='https://media.example/video'
            audio='https://media.example/audio'
            unavailable='https://media.example/unavailable'
            entered='\n'.join([direct,video,'ftp://files.example/invalid.zip',direct,audio,signed,unavailable])
            expected=[direct,video,audio,signed,unavailable]
            page.evaluate("() => window.openPastedDownloads(false)")
            field.fill(entered)
            expect(page.locator('#paste-start')).to_contain_text('Review files and media')
            expect(page.locator('#paste-rows li').nth(1)).to_contain_text('Media link')
            expect(page.locator('#paste-rows li').nth(2)).to_contain_text('Unsupported link')
            expect(page.locator('#paste-rows li').nth(3)).to_contain_text('Duplicate')
            page.locator('#paste-start').click()
            mixed=page.locator('#next-inline-mixed-region')
            expect(mixed).to_be_visible()
            expect(page.locator('#dialog-heading')).to_have_text('Review 5 items')
            expect(mixed.locator('.next-batch-row')).to_have_count(5)
            expect(mixed.get_by_role('status')).to_contain_text('4 selected')
            expect(mixed.get_by_role('status')).to_contain_text('1 unavailable')
            assert page.evaluate('() => fixture.mixedRequests[0]')==expected
            assert page.evaluate('() => fixture.mixedConfirmations.length')==0
            assert page.evaluate('() => directCalls.length')==1
            dialog.get_by_role('button',name='Back to links').click()
            expect(field).to_be_visible()
            assert field.input_value()==entered
            page.wait_for_function('() => fixture.mixedCancels.length===1')
            page.keyboard.press('Escape')
            expect(dialog).not_to_be_visible()
            # Reopen using identical inputs. Scope and signed query order persist.
            page.evaluate("() => window.openPastedDownloads(false)")
            field.fill(entered)
            expect(page.locator('#paste-start')).to_contain_text('Review files and media')
            page.locator('#paste-start').click()
            expect(mixed.get_by_role('status')).to_contain_text('4 selected')
            rows=mixed.locator('.next-batch-row')
            # Disable one selected item and restore it; metadata failures stay disabled.
            rows.locator('input').first.uncheck()
            expect(mixed.get_by_role('status')).to_contain_text('3 selected')
            rows.locator('input').first.check()
            expect(mixed.get_by_role('status')).to_contain_text('4 selected')
            expect(rows.filter(has_text='Fixture source unavailable').locator('input')).to_be_disabled()
            mixed.get_by_role('button',name='Change').click()
            destination=mixed.get_by_role('textbox',name='Save to')
            expect(destination).to_have_value('/selected folder')
            destination.fill('/explicit destination')
            destination.press('Tab')
            expect(destination).to_have_value('/explicit destination')
            mixed.get_by_role('button',name='Review options',exact=True).click()
            mixed.locator('summary').filter(has_text='More options').click()
            mixed.get_by_role('combobox',name='Existing files').select_option('keep')
            assert not mixed.get_by_role('button',name='Preview selected formats').count()
            confirm=mixed.get_by_role('button',name='Download 4 now')
            expect(confirm).to_be_enabled()
            assert mixed.locator('.next-batch-row').count()==5
            assert mixed.locator('.next-batch-row').evaluate_all('(rows)=>rows.map(r=>r.dataset.entryId)')==['item-1','item-2','item-3','item-4','item-5']
            assert page.evaluate('() => fixture.mixedConfirmations.length')==0
            expect(destination).to_have_value('/explicit destination')
            page.set_viewport_size({'width':800,'height':560})
            confirm.scroll_into_view_if_needed()
            rect=confirm.bounding_box()
            assert rect and rect['y']>=0 and rect['y']+rect['height']<=560,rect
            # Attempt rapid repeated action; exactly one bridge confirmation.
            confirm.evaluate('(e)=>{e.click();e.click()}')
            page.wait_for_function('() => fixture.mixedConfirmations.length===1')
            expect(mixed.locator('#next-media-batch-receipts')).to_contain_text('Fixture admission rejected')
            assert page.evaluate('() => fixture.mixedConfirmations[0].req.directory')=='/explicit destination'
            assert page.evaluate('() => fixture.mixedConfirmations[0].req.choices.map(c=>c.id)')==['item-1','item-2','item-3','item-4']
            assert page.evaluate('() => directCalls.length')==1
            dialog.get_by_role('button',name='Back to links').click()
            expect(page.locator('#paste-rows li').nth(0)).to_contain_text('Added')
            expect(page.locator('#paste-rows li').nth(1)).not_to_contain_text('Added')
            page.keyboard.press('Escape')
            expect(dialog).not_to_be_visible()
            # Manual browser discovery hands the same heterogeneous draft to the
            # same review. It does not silently admit URLs.
            page.set_viewport_size({'width':1024,'height':768})
            assert page.evaluate('(urls)=>window.reviewDownloadLinks(urls)',[direct,video])
            page.locator('#paste-select-all').check()
            expect(page.locator('#paste-start')).to_contain_text('Review files and media')
            page.locator('#paste-start').click()
            expect(mixed.get_by_role('status')).to_contain_text('2 selected')
            dialog.get_by_role('button',name='Back to links').click()
            expect(dialog.get_by_role('heading',name='Review browser downloads')).to_be_visible()
            expect(page.locator('#paste-select-all')).to_be_checked()
            expect(dialog.get_by_role('button',name='Review files and media')).to_be_enabled()
            # Native automation must use the exact browser-specific accessible
            # label, not the ordinary pasted-URL dialog's Close Add URLs label.
            close=dialog.get_by_role('button',name='Close browser download review',exact=True)
            expect(close).to_be_visible()
            expect(dialog.get_by_role('button',name='Close Add links',exact=True)).to_have_count(0)
            close.focus();expect(close).to_be_focused();page.keyboard.press('Enter')
            expect(dialog).not_to_be_visible()
            assert page.evaluate('() => fixture.mixedConfirmations.length')==1
            assert page.evaluate('() => directCalls.length')==1
            # Cancel before asynchronous batch start returns. The obsolete
            # response must be cancelled, not repaint the reopened Add dialog.
            page.wait_for_function('() => fixture.mixedCancels.length>=2')
            page.evaluate("() => {fixture.delayMixed=true;return window.openPastedDownloads(false)}")
            field.fill(direct+'\n'+video)
            expect(page.locator('#paste-start')).to_contain_text('Review files and media')
            page.locator('#paste-start').click()
            page.wait_for_function('() => Boolean(fixture.pendingMixed)')
            page.keyboard.press('Escape')
            expect(dialog).not_to_be_visible()
            page.evaluate('() => fixture.pendingMixed()')
            page.wait_for_function('() => fixture.mixedCancels.length>=3')
            page.evaluate("() => window.openPastedDownloads(false)")
            field.fill(signed)
            expect(page.locator('#paste-start')).to_contain_text('Download now')
            expect(mixed).not_to_be_visible()
            assert page.evaluate('() => fixture.mixedConfirmations.length')==1
            page.keyboard.press('Escape')
            expect(dialog).not_to_be_visible()
            print('PASS',design)
            page.close()
        browser.close()
