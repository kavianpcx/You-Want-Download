"""Next-generation focused renderer acceptance with deterministic Wails bridge.

Checks interactions only, not service verification or real engine transfers. The native
candidate lane verifies the same packaged user controls independently. No live media or
user files are accessed. Run with the established Playwright Chromium pin.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
import time
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler

BASE=Path(__file__).resolve().parents[1]
# Validated URLs from an approved-media fixture, never actually accessed by a browser.
VIDEO='https://www.youtube.com/watch?v=fixture01'
OTHER='https://vimeo.com/fixture02'
SPOTIFY='https://open.spotify.com/track/fixture'
DIRECT='https://files.example/ordinary.zip'

NEXT_BRIDGE=r'''
const classify=raw=>({version:1,url:raw,kind:raw.includes('spotify')?'audio':raw.includes('youtube')||raw.includes('vimeo')?'video':'direct-file',source:raw.includes('spotify')?'spotify':raw.includes('youtube')?'youtube':raw.includes('vimeo')?'vimeo':'web',status:raw.includes('spotify')?'metadata-only':raw.includes('youtube')||raw.includes('vimeo')?'partial-support':'direct',message:raw.includes('spotify')?'Metadata only; open original source.':''});
fixture.resolves=[];fixture.collections=[{id:'sample',name:'Documents',kind:'manual',jobIds:['older'],count:1,rule:{statuses:[],fileTypes:[],query:''}}];fixture.mode='balanced';
fixture.resolve=(raw,token)=>({token,result:{...classify(raw),title:raw.includes('vimeo')?'Second fixture title':raw.includes('spotify')?'Metadata-only fixture':'Authorized fixture video',creator:'Fixture creator',durationSeconds:120,status:raw.includes('spotify')?'metadata-only':'verified-downloadable',formats:raw.includes('spotify')?[]:[{id:'video1',mode:'video-audio',extension:'mp4',width:1280,height:720,sizeBytes:4096,label:'720p MP4',downloadable:true},{id:'audio1',mode:'audio-only',extension:'m4a',bitrateKbps:128,sizeBytes:1024,label:'128kbps M4A',downloadable:true}]}});
Object.assign(window.go.main.App, {
 MediaCatalog:async()=>[{name:'Spotify',description:'Metadata only; protected audio is not extracted'},{name:'YouTube',description:'Optional resolver; support not confirmed by recognition'}],
 ClassifyLinks:async raws=>raws.map(classify),
 ClassifyLink:async raw=>{fixture.calls.push(['classify',raw]);return classify(raw)},
 ResolveMedia:async(raw,token)=>{fixture.calls.push(['resolve',raw,token]);if(fixture.delayResolve){return new Promise(ok=>fixture.resolves.push(()=>ok(fixture.resolve(raw,token))))}return fixture.resolve(raw,token)},
 CancelMediaResolution:async()=>fixture.calls.push(['cancel-media']),
 AddResolvedMedia:async(token,id,path)=>{fixture.calls.push(['confirmed-media',token,id,path]);return 'new-media'},
 TrafficState:async()=>({mode:fixture.mode,configuredConcurrency:3,effectiveConcurrency:fixture.mode==='background'?1:3,configuredConnections:4,effectiveConnections:fixture.mode==='background'?2:4,configuredSpeedLimitKiB:0,effectiveSpeedLimitKiB:fixture.mode==='background'?512:0}),
 SetTrafficMode:async mode=>{fixture.calls.push(['traffic',mode]);fixture.mode=mode},
 SetDownloadPriority:async(ids,priority)=>fixture.calls.push(['priority',ids,priority]),
 ListCollections:async()=>fixture.collections,
 SaveCollection:async req=>{const id=req.id||'created';fixture.calls.push(['save-collection',req]);fixture.collections=fixture.collections.filter(c=>c.id!==id);fixture.collections.push({...req,id,jobIds:[],count:0});return id},
 SetCollectionItems:async(id,ids,include)=>{fixture.calls.push(['collection-items',id,ids,include]);const collection=fixture.collections.find(c=>c.id===id);collection.jobIds=include?[...new Set([...collection.jobIds,...ids])]:collection.jobIds.filter(j=>!ids.includes(j));collection.count=collection.jobIds.length},
 DeleteCollection:async id=>{fixture.calls.push(['delete-collection',id]);fixture.collections=fixture.collections.filter(c=>c.id!==id)},
});
'''

def wait_js(page, expression, timeout=8):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if page.evaluate(expression): return
        page.wait_for_timeout(60)
    raise AssertionError(f"Condition did not become true: {expression}")

def fill_value(locator,value):
    # The renderer fixture uses the same input event consumed on typed/pasted URL;
    # native QA separately verifies UIA and keyboard entry.
    locator.evaluate('(e,value)=>{e.value=value;e.dispatchEvent(new Event("input",{bubbles:true}))}',value)

def check_geometry(page, selector):
    node=page.locator(selector)
    expect(node).to_be_visible()
    r=node.bounding_box()
    assert r and r['x']>=-1 and r['y']>=-1 and r['x']+r['width']<=page.viewport_size['width']+1 and r['y']+r['height']<=page.viewport_size['height']+1, (selector,r,page.viewport_size)


def run(page, url, interface):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{interface}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};")
    page.goto(url+'?existing')
    expect(page.locator('[data-id="older"]')).to_be_visible()
    wait_js(page, "(document.documentElement.dataset.interfaceDesign==='v2')==="+("true" if interface=="v2" else "false"))
    media=page.locator('[data-view="media"]')
    expect(media).to_be_visible()
    media.click()
    panel=page.locator('#next-screen')
    expect(panel).to_be_visible()
    inp=page.locator('#next-media-url')
    analyze=page.locator('#next-media-analyze')
    result=page.locator('#next-media-results')
    button=page.locator('#next-media-download')
    fill_value(inp, VIDEO)
    analyze.click()
    expect(result).to_contain_text('Authorized fixture video')
    expect(result).to_contain_text('Fixture creator')
    assert page.evaluate("!fixture.calls.some(c=>c[0]==='confirmed-media')"), 'Analysis started media without explicit confirmation'
    expect(button).to_be_enabled()
    # Format choices remain coherent when switching media type.
    type_picker=page.locator('#next-media-mode');format_picker=page.locator('#next-media-format')
    expect(format_picker).to_have_value('video1')
    type_picker.select_option('audio-only');expect(format_picker).to_have_value('audio1')
    # Explicit click, only a broker-resolved identifier is accepted, not stream URL.
    button.click()
    wait_js(page, "fixture.calls.some(c=>c[0]==='confirmed-media'&&c[2]==='audio1')")
    media.click()
    fill_value(inp, SPOTIFY)
    analyze.click()
    expect(result).to_contain_text('Metadata-only fixture')
    assert not button.is_visible() or not button.is_enabled(), 'Metadata-only source incorrectly offers download'
    # Source setup remains an explicitly expanded disclosure, no automatic downloads.
    setup=page.locator('.next-tools').filter(has_text='Media source setup');assert not setup.evaluate('e=>e.open')
    setup.locator('summary').click();expect(page.locator('#next-media-choose-extractor')).to_be_visible()
    setup.locator('summary').click()
    compatibility=page.locator('.next-tools').filter(has_text='Source compatibility');compatibility.locator('summary').click()
    expect(compatibility).to_contain_text('Spotify')
    compatibility.locator('summary').click()
    # Obsolete result must not repaint the newer URL or enable its old formats.
    page.evaluate('fixture.delayResolve=true')
    fill_value(inp, VIDEO);analyze.click()
    wait_js(page, 'fixture.resolves.length===1')
    fill_value(inp, OTHER);analyze.click()
    wait_js(page, 'fixture.resolves.length===2')
    page.evaluate('fixture.resolves[1]()')
    expect(result).to_contain_text('Second fixture title')
    page.evaluate('fixture.resolves[0]()')
    page.wait_for_timeout(120)
    expect(result).to_contain_text('Second fixture title')
    expect(result).not_to_contain_text('Authorized fixture video')
    # Explicit cancellation likewise cannot revive obsolete result.
    fill_value(inp, VIDEO);analyze.click()
    wait_js(page, 'fixture.resolves.length===3')
    page.locator('#next-media-cancel').click()
    page.evaluate('fixture.resolves[2]()')
    page.wait_for_timeout(120)
    assert not button.is_visible() or not button.is_enabled(), 'The canceled response enabled a download'
    page.evaluate('fixture.delayResolve=false')
    # Existing direct Add URL path retains the usual reviewed-file operation.
    page.locator('[data-view="all"]').click()
    page.keyboard.press('Control+n')
    field=page.locator('#add-url');expect(field).to_be_visible()
    fill_value(field,DIRECT)
    wait_js(page, "document.querySelector('#paste-rows')?.textContent.includes('ordinary.zip')")
    expect(page.locator('#next-screen')).not_to_be_visible()
    fill_value(field,VIDEO)
    expect(page.locator('#add-dialog')).to_be_visible()
    expect(panel).not_to_be_visible();expect(result).to_contain_text('Authorized fixture video')
    assert page.evaluate("fixture.calls.filter(c=>c[0]==='confirmed-media').length===1"),'Single media handoff auto-started a second download'
    page.locator('#next-inline-media-back').click();expect(field).to_be_visible();page.keyboard.press('Escape')
    page.locator('[data-view=all]').click()
    # Status bar traffic mode should change on a user choice, not silently on startup.
    mode=page.locator('#next-traffic-mode');expect(mode).to_be_visible()
    if mode.evaluate("e=>e.tagName")=='SELECT': mode.select_option('background')
    else:
        mode.click();page.get_by_role('button',name='Background',exact=False).first.click()
    wait_js(page, "fixture.calls.some(c=>c[0]==='traffic'&&c[1]==='background')")
    assert page.locator('[data-id="older"]').count(), 'Traffic mode navigation lost existing download history'
    # Existing collection entry is visible after navigation and ID matches direct history fixture.
    page.locator('[data-view="collections"]').click()
    expect(page.locator('#next-collections-list')).to_contain_text('Documents')
    expect(page.locator('#next-collection-create')).to_be_enabled()
    page.locator('#next-collection-create').click()
    dialog=page.locator('dialog.next-dialog[open]');expect(dialog).to_be_visible()
    fill_value(dialog.get_by_role('textbox',name='Name'),'QA collection')
    dialog.get_by_role('button',name='Save collection').click()
    expect(page.locator('#next-collections-list')).to_contain_text('QA collection')
    card=page.locator('.next-collection-card').filter(has_text='QA collection');card.get_by_role('button',name='Manage collection: QA collection').click();page.get_by_role('button',name='Delete collection: QA collection',exact=True).click()
    page.locator('dialog.next-dialog[open]').get_by_role('button',name='Delete collection').click()
    expect(page.locator('#next-collections-list')).not_to_contain_text('QA collection')
    assert page.evaluate("fixture.calls.every(c=>c[0]!=='remove')"),'Deleting collection deleted download history'
    # Real scoped library entry must not expose unrelated rows. Context action sends stable IDs.
    existing=page.locator('.next-collection-card').filter(has_text='Documents')
    existing.get_by_role('button',name='View downloads: Documents').click()
    expect(page.locator('#next-collection-scope')).to_contain_text('Documents')
    expect(page.locator('[data-id=older]')).to_be_visible();expect(page.locator('[data-id=failed]')).to_have_count(0)
    page.locator('[data-id=older]').click(button='right')
    page.get_by_role('menuitem',name='Set priority…').click()
    priority=page.locator('dialog.next-dialog[open]');priority.get_by_role('combobox',name='Priority').select_option('high')
    priority.get_by_role('button',name='Apply priority').click();wait_js(page,"fixture.calls.some(c=>c[0]==='priority'&&c[1].join(',')==='older'&&c[2]==='high')")
    page.locator('#next-collection-clear').click();expect(page.locator('[data-id=failed]')).to_be_visible()
    page.locator('[data-view=collections]').click()
    # Independent command palette keyboard navigation: choosing Media must route, not start a transfer.
    page.keyboard.press('Control+k')
    palette=page.locator('dialog.next-dialog[open]' if interface=='original' else '#v2-command-palette[open]')
    expect(palette).to_be_visible()
    search=palette.get_by_role('combobox');fill_value(search,'Open Media' if interface=='original' else 'Media')
    if interface=='original':
        # Explicit matching operations precede the general library-search fallback.
        # Both remain reachable by keyboard, without changing scope or starting a transfer.
        operation=palette.get_by_role('option',name='Open Media',exact=False)
        fallback=palette.get_by_role('option',name='Search downloads',exact=False)
        expect(operation).to_have_attribute('aria-selected','true')
        search.press('ArrowDown');expect(operation).to_have_attribute('aria-selected','false')
        expect(fallback).to_have_attribute('aria-selected','true')
        search.press('ArrowUp');expect(fallback).to_have_attribute('aria-selected','false')
        expect(operation).to_have_attribute('aria-selected','true')
    else:
        expect(palette.get_by_role('option',name='Media Tools')).to_have_attribute('aria-selected','true')
    search.press('Enter');expect(page.locator('#next-heading')).to_have_text('Media')
    assert page.evaluate("fixture.calls.filter(c=>c[0]==='confirmed-media').length===1")
    page.locator('[data-view=collections]').click()
    # Layout across both design systems, all six themes, normal and compact.
    for theme in ['classic','cinema','light','cute','matrix','black']:
        page.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
        for w,h in [(800,560),(1440,900)]:
            page.set_viewport_size({'width':w,'height':h})
            check_geometry(page,'#next-collection-create')
            page.locator('[data-view="media"]').click()
            check_geometry(page,'#next-media-url');check_geometry(page,'#next-media-analyze')
            page.locator('[data-view="collections"]').click()
    print(f'PASS {interface}: media explicit consent, metadata-only gating, out-of-order cancellation, direct-file preservation, traffic control, collection entry, 12 theme/size combinations')

if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            try:
                for interface in ['original','v2']:
                    page=browser.new_page(viewport={'width':1440,'height':900})
                    run(page,f'http://127.0.0.1:{server.server_port}/',interface)
                    page.close()
            finally: browser.close()
