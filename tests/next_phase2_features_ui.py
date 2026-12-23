"""Independent phase2 renderer checks with Wails fixtures (not remote media proof).
Actual controls verify explicit confirmation, draft validation, conditional options,
preview safety, and traffic/profile UI. Native/Go evidence separately verifies
actual downloads, local FFmpeg output, process boundaries and stored decisions.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE,fill_value,wait_js,VIDEO
BASE=Path(__file__).resolve().parents[1]
PHASE2=r'''
fixture.profile={background:{concurrency:1,connections:2,speedLimitKiB:512,adaptive:true},custom:{concurrency:2,connections:4,speedLimitKiB:0,adaptive:false}};
fixture.rules=[];fixture.presets={presets:[],defaultId:''};fixture.installed=false;
const prevResolve=fixture.resolve;fixture.resolve=(raw,token)=>{const r=prevResolve(raw,token);if(r.result.formats.length){Object.assign(r.result.formats[0],{fps:30,videoCodec:'h264',audioCodec:'aac',audioLanguage:'en',recommended:true,sizeEstimated:true});r.result.recommendations=[{mode:'video-audio',kind:'recommended',formatId:'video1'},{mode:'audio-only',kind:'recommended',formatId:'audio1'}]}return r};
const pinned={kind:'yt-dlp',name:'yt-dlp',version:'2026.12.12',managed:true,status:'available',downloadBytes:41400000,assetUrl:'https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp.exe',message:'Pinned official executable; optional'};
Object.assign(window.go.main.App, {
 MediaComponents:async()=>[{...pinned,status:fixture.installed?'verified-file':'available'},{kind:'ffmpeg',name:'FFmpeg',managed:false,status:'manual',message:'Existing local executable'}],
 InspectExtractorDownload:async()=>{fixture.calls.push(['inspect-component']);return pinned},
 CheckMediaComponentUpdate:async()=>({...pinned,latestVersion:'2026.12.12',lastChecked:'2026-12-22T00:00:00Z'}),
 InstallMediaExtractor:async()=>{fixture.calls.push(['install-optional']);fixture.installed=true;return {...pinned,status:'verified-file'}},
 RemoveMediaExtractor:async()=>{fixture.calls.push(['remove-optional']);fixture.installed=false},
 ListMediaPresets:async()=>fixture.presets,
 SaveMediaPreset:async p=>{fixture.calls.push(['save-preset',p]);const id=p.id||'audio-pref';fixture.presets.presets=[{...p,id}];return id},
 MatchMediaPreset:async(token,p)=>{fixture.calls.push(['match-preset',token,p]);return p.mode==='audio-only'?'audio1':'video1'},
 SetDefaultMediaPreset:async id=>{fixture.presets.defaultId=id;fixture.calls.push(['default-preset',id])},
 DeleteMediaPreset:async id=>{fixture.presets.presets=[];fixture.calls.push(['delete-preset',id])},
 PreviewMediaFilename:async(token,id,template)=>{if(template.includes('/'))throw new Error('Invalid template');return id==='audio1'?'Fixture.m4a':'Fixture.mp4'},
 AddResolvedMediaWithOptions:async(token,id,dir,template,priority)=>{fixture.calls.push(['confirmed-phase2-media',token,id,dir,template,priority]);return 'new-media'},
 TrafficState:async()=>({mode:fixture.mode,configuredConcurrency:3,effectiveConcurrency:fixture.mode==='background'?1:3,configuredConnections:4,effectiveConnections:fixture.mode==='background'?2:4,configuredSpeedLimitKiB:0,effectiveSpeedLimitKiB:fixture.mode==='background'?512:0,profiles:fixture.profile}),
 SetTrafficProfiles:async profiles=>{fixture.calls.push(['traffic-profiles',profiles]);fixture.profile=profiles},
 ListVirtualCollections:async()=>[{id:'virtual-completed',name:'Recently completed',kind:'virtual',jobIds:['complete'],count:1}],
 ListDownloadTags:async()=>[],ListDownloadCategories:async()=>[],
 ListSmartRules:async()=>fixture.rules,
 SaveSmartRule:async r=>{const id=r.id||'rule-'+(fixture.rules.length+1);fixture.calls.push(['save-rule',r]);const i=fixture.rules.findIndex(x=>x.id===id);if(i<0)fixture.rules.push({...r,id});else fixture.rules[i]={...r,id};return id},
 MoveSmartRule:async(id,position)=>{const i=fixture.rules.findIndex(r=>r.id===id);const [row]=fixture.rules.splice(i,1);fixture.rules.splice(position,0,row);fixture.calls.push(['move-rule',id,position])},
 DeleteSmartRule:async id=>{fixture.rules=fixture.rules.filter(r=>r.id!==id);fixture.calls.push(['delete-rule',id])},
 PreviewSmartRules:async c=>{fixture.calls.push(['preview-rule',c]);return {matchedRuleNames:['QA document rule'],destination:c.explicitDestination,priority:'high',tagNames:['QA'],warnings:[],fingerprint:'fixture-preview'}},
});
'''

def dismiss(page):
    page.keyboard.press('Escape')
    expect(page.locator('dialog[open]:not(.v2-queues-page)')).to_have_count(0)

def run(page,url,interface):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{interface}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};")
    page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
    wait_js(page,"(document.documentElement.dataset.interfaceDesign==='v2')==="+('true' if interface=='v2' else 'false'))
    expect(page.locator('[data-view=media]')).to_have_count(0)
    page.locator('[data-view=settings]').click();page.locator('[data-settings-tab=downloads]').click()
    expect(page.locator('#next-traffic-mode')).to_be_visible()
    media=page.locator('#next-media-panel');components=page.locator('#next-media-components')
    components.locator('summary').click();expect(components).to_contain_text('yt-dlp');expect(components).to_contain_text('FFmpeg')
    components.get_by_role('button',name='Review install').click();d=page.locator('dialog.next-dialog[open]');expect(d).to_contain_text('2026.12.12');expect(d).to_contain_text('SHA-256')
    d.get_by_role('button',name='Cancel').click();assert page.evaluate("!fixture.calls.some(c=>c[0]==='install-optional')")
    components.get_by_role('button',name='Review install').click();d.get_by_role('button',name='Install component').click();wait_js(page,"fixture.calls.some(c=>c[0]==='install-optional')")
    expect(components.get_by_role('button',name='Remove component')).to_be_visible();components.get_by_role('button',name='Remove component').click();expect(components.get_by_role('button',name='Review install')).to_be_visible();components.locator('summary').click()
    # Preset Apply does not start the media transfer. The resolver can reject unavailable modes.
    presets=page.locator('#next-media-presets');presets.locator('summary').click();presets.get_by_role('button',name='New preset').click()
    d=page.locator('dialog.next-dialog[open]');fill_value(d.get_by_role('textbox',name='Name',exact=True),'Audio QA')
    d.get_by_role('combobox',name='Media type').select_option('audio-only');expect(d.get_by_role('combobox',name='Preferred maximum resolution')).not_to_be_visible()
    d.get_by_role('combobox',name='Output container').select_option('m4a');d.locator('summary',has_text='Edit naming').click();fill_value(d.get_by_role('textbox',name='Naming template'),'{title}.{ext}')
    d.get_by_role('button',name='Save preset').click();expect(presets).to_contain_text('Audio QA');presets.get_by_role('button',name='Use preset').click()
    page.evaluate('window.openPastedDownloads(false)');inp=page.locator('#add-url');expect(inp).to_be_visible();fill_value(inp,VIDEO);primary=page.locator('#paste-start');expect(primary).to_be_enabled();assert page.evaluate("!fixture.calls.some(c=>c[0]==='resolve')");primary.click()
    expect(page.locator('#next-media-mode')).to_have_value('audio-only');expect(page.locator('#next-media-format')).to_have_value('audio1')
    expect(page.locator('#next-media-size')).to_contain_text('1');assert page.evaluate("!fixture.calls.some(c=>c[0]==='confirmed-phase2-media')")
    adv=page.locator('#next-media-results summary').filter(has_text='More options');adv.click();template=page.locator('#next-media-name-template');dl=page.locator('#next-media-download')
    fill_value(template,'../bad');expect(page.locator('#next-media-filename-preview')).to_contain_text('Invalid template');expect(dl).to_be_disabled()
    fill_value(template,'{title}.{ext}');expect(page.locator('#next-media-filename-preview')).to_have_text('Fixture.m4a');expect(dl).to_be_enabled();page.locator('#next-media-priority').select_option('high')
    dl.click();wait_js(page,"fixture.calls.some(c=>c[0]==='confirmed-phase2-media'&&c[2]==='audio1'&&c[4]==='{title}.{ext}'&&c[5]==='high')")
    # Traffic settings are part of existing Network/Connection group; input validation forbids tiny nonzero cap.
    page.locator('[data-view=settings]').click();page.get_by_role('tab',name='Network' if interface=='v2' else 'Connection',exact=True).click()
    profiles=page.locator('#next-traffic-profiles');expect(profiles).to_be_visible();custom=profiles.get_by_role('group',name='Custom limits');speed=custom.get_by_role('spinbutton',name='Per-file ceiling (KiB/s; 0 = unlimited)')
    speed.evaluate("e=>{e.value='32';e.dispatchEvent(new Event('input',{bubbles:true}))}");expect(page.locator('#next-traffic-apply')).to_be_disabled();assert page.evaluate("!fixture.calls.some(c=>c[0]==='traffic-profiles')")
    speed.evaluate("e=>{e.value='128';e.dispatchEvent(new Event('input',{bubbles:true}))}");page.locator('#next-traffic-apply').click();wait_js(page,"fixture.calls.some(c=>c[0]==='traffic-profiles'&&c[1].custom.speedLimitKiB===128)")
    # Smart Rules are an organization tool; preview cannot create download jobs.
    page.locator('[data-view=collections]').click();expect(page.locator('#next-traffic-mode')).to_be_visible();page.get_by_role('button',name='Smart rules').click();panel=page.locator('#next-rules-panel');panel.get_by_role('button',name='New rule').click()
    d=page.locator('dialog.next-rule-dialog[open]');fill_value(d.get_by_role('textbox',name='Name',exact=True),'QA document rule');d.get_by_role('button',name='zip',exact=True).click();expect(d.get_by_role('textbox',name='File extensions (comma separated)')).to_have_value('zip');d.get_by_role('combobox',name='Add condition').select_option('minimum');d.get_by_role('combobox',name='Add condition').select_option('maximum');fill_value(d.get_by_role('spinbutton',name='Minimum size'),'100');fill_value(d.get_by_role('spinbutton',name='Maximum size'),'99');d.get_by_role('combobox',name='Add action').select_option('priority');d.get_by_role('combobox',name='Priority').select_option('high');d.get_by_role('button',name='Save rule').click();expect(d).to_contain_text('Enter a valid file-size interval');fill_value(d.get_by_role('spinbutton',name='Maximum size'),'200')
    d.get_by_role('button',name='Save rule').click();expect(panel).to_contain_text('QA document rule');assert page.evaluate("fixture.rules[0].match.minBytes===100*1048576 && fixture.rules[0].match.maxBytes===200*1048576");panel.get_by_role('button',name='Test rules').click();d=page.locator('dialog.next-rule-dialog[open]');fill_value(d.get_by_role('textbox',name='URL'),'https://files.example/archive.zip');d.locator('summary',has_text='Add sample details').click();fill_value(d.get_by_role('textbox',name='Filename',exact=True),'archive.zip');fill_value(d.get_by_role('textbox',name='Explicit destination (optional)'),'/explicit');d.get_by_role('button',name='Preview').click()
    expect(page.locator('#next-rule-preview-result')).to_contain_text('Destination: /explicit');expect(page.locator('#next-rule-preview-result')).to_contain_text('Priority: high');assert page.evaluate("fixture.calls.every(c=>c[0]!=='batch'&&c[0]!=='single')")
    d.get_by_role('button',name='Close').click()
    # Built-in views are non-deletable, unlike user-authored rules/collections.
    virtual=page.locator('.next-collection-card').filter(has_text='Recently completed');expect(virtual).to_be_visible();expect(virtual.get_by_role('button',name='Delete')).to_have_count(0)
    print(f'PASS {interface}: optional component explicit confirmation/removal, media presets and actual format choice, naming validation, explicit media request/priority, profile validation/apply, smart rules preview, virtual view non-destructive')

if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
    with sync_playwright() as pw:
      browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
      try:
       for interface in ['original','v2']:
        page=browser.new_page(viewport={'width':1440,'height':900});run(page,url,interface);page.close()
      finally:browser.close()
