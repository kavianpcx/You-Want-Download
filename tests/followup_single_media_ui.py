"""Focused renderer contract, deterministic metadata/bridge, no external-media claim.
Checks both shells: valid and invalid artwork, long labels, stable rail drag,
RTL keyboard, capability-first Spotify, output modes and one admission, and
playlist order + hidden membership + back restoration with a scoped batch hook.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,base64,io
from PIL import Image,ImageDraw
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE,fill_value,wait_js,VIDEO,SPOTIFY,OTHER
from next_phase2_features_ui import PHASE2
from next_media_jobs_ui import JOBS
ROOT=Path(__file__).resolve().parents[1]
# A generated deterministic image tests embedded artwork layout only; not a
# provider thumbnail or claim that arbitrary source artwork is downloadable.
im=Image.new('RGB',(320,180),'#28685a');d=ImageDraw.Draw(im);d.rectangle((20,30,300,150),outline='#a7c7ba',width=4);d.text((55,76),'Authorized fixture',fill='white');buf=io.BytesIO();im.save(buf,format='PNG');ART='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
EXTRA=r'''
const base=fixture.resolve;
fixture.art='';fixture.noSpotifyMetadata=false;
fixture.resolve=(raw,token)=>{
 if(raw.includes('playlist?list='))return {token,result:{kind:'playlist',source:'youtube',status:'metadata-only',title:'Authorized playlist fixture',collectionCount:100,enumeratedCount:100,formats:[],items:Array.from({length:100},(_,i)=>({id:'i'+i,url:'https://www.youtube.com/watch?v=fixture-'+i,title:'Track '+String(i+1).padStart(2,'0'),creator:'Fixture creator '+(i+1),durationSeconds:120+i}))}};
 const reply=base(raw,token);
 if(raw.includes('spotify')&&fixture.noSpotifyMetadata)reply.result.title='';
 if(!raw.includes('spotify')){reply.result.thumbnail=fixture.art;reply.result.formats.push(...[144,240,360,480,1080,1440,2160,4320].map(h=>({id:'v'+h,mode:'video-audio',extension:'webm',height:h,width:h*2,downloadable:true,sizeBytes:h*1024,label:h+'p WebM'})));reply.result.title='A long authorized fixture video with a deliberately long multilingual title برای آزمایش متن طولانی و نمای واقعی';reply.result.recommendations=[{kind:'best-quality',mode:'video-audio',formatId:'video1'},{kind:'original',mode:'video-audio',formatId:'video1'},{kind:'recommended',mode:'video-audio',formatId:'video1'}]}
 return reply;
};
// Model the batch admission independently: record exact ordered URL args and
// preserve/re-expose the onBack callback. The real batch acceptance runs separately.
fixture.batchOpen=[];fixture.token='';const baseResolve=go.main.App.ResolveMedia;go.main.App.ResolveMedia=async(...args)=>{const reply=await baseResolve(...args);fixture.token=reply.token;return reply};
go.main.App.CancelMediaResolution=async()=>{fixture.token=''};
go.main.App.StartMediaBatch=async()=>({});
const baseProcessingChoices=go.main.App.MediaProcessingChoices;
go.main.App.MediaProcessingChoices=async(token,format)=>{const choices=await baseProcessingChoices(token,format);return format==='video1'?[...choices,...['m4a','aac','opus','flac','wav'].map(outputFormat=>({mode:'audio-only',outputFormat,description:'Controlled renderer processing choice'}))]:choices};
'''
def open_review(page,raw):
    page.evaluate('window.openPastedDownloads(false)');fill_value(page.locator('#add-url'),raw);page.locator('#paste-start').click();expect(page.locator('#next-media-results')).to_be_visible(timeout=12000)
def run(page,url,design,shots):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+EXTRA+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
    page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
    page.evaluate('(art)=>fixture.art=art',ART);open_review(page,VIDEO)
    dialog=page.locator('#add-dialog');result=page.locator('#next-media-results');rail=page.locator('#next-media-quality-choices .next-choice-options');expect(result.locator('.next-thumbnail img')).to_be_visible();expect(result.locator('.next-media-duration')).to_have_text('2:00')
    # Proven geometry: footer remains outside the scrollable body and every common region visible at the minimum desktop viewport.
    for width,height in [(1440,900),(1010,660),(800,560)]:
        page.set_viewport_size(dict(width=width,height=height));expect(result.locator('#next-media-download')).to_be_in_viewport();expect(rail).to_be_in_viewport();expect(result.locator('#next-media-folder')).to_be_in_viewport()
        assert page.evaluate("""()=>{const r=document.querySelector('#next-media-review-body'),f=document.querySelector('.next-media-confirm');return r.getBoundingClientRect().bottom<=f.getBoundingClientRect().top+1&&r.scrollWidth<=r.clientWidth+2}""")
        assert result.locator('select:visible').count()==0
        if shots:page.screenshot(path=shots/f'{design}-real-art-fixture-{width}x{height}.png')
    # Best/original alias appears once. Horizontal overflow + drag never changes chosen representation.
    assert rail.get_by_role('radio',name='Best available · Original').count()==1
    box=rail.bounding_box();initial=page.locator('#next-media-format').input_value();before=rail.evaluate('e=>e.scrollLeft')
    page.mouse.move(box['x']+box['width']*.75,box['y']+box['height']/2);page.mouse.down();page.mouse.move(box['x']+box['width']*.25,box['y']+box['height']/2,steps=9);page.mouse.up();assert rail.evaluate('e=>e.scrollLeft')>before;assert page.locator('#next-media-format').input_value()==initial
    # RTL arrows move in visual direction and Home/End reach full labels. Mode roundtrip restores compatible quality.
    page.evaluate("document.documentElement.dir='rtl'");rail.get_by_role('radio',name='720p').focus();page.keyboard.press('End');assert page.evaluate("document.activeElement?.dataset.value")== '4320p';page.keyboard.press('ArrowRight');expect(page.locator('#next-media-format')).to_have_value('v2160')
    page.evaluate("document.documentElement.dir='ltr'");result.locator('#next-media-contents-choices').get_by_role('radio',name='Audio only').click();expect(page.locator('#next-media-format')).to_have_value('audio1');expect(page.locator('#dialog-heading')).to_have_text('Download audio');result.locator('#next-media-contents-choices').get_by_role('radio',name='Video + Audio').click();expect(page.locator('#next-media-format')).to_have_value('v2160')
    result.locator('#next-media-contents-choices').get_by_role('radio',name='Audio only').click();result.locator('#next-media-quality-choices').get_by_role('radio',name='Source quality').click();expect(result.locator('#next-media-size')).to_contain_text('Converts to MP3');expect(result.locator('#next-media-filename-preview')).to_have_text('Fixture.mp3');assert not page.evaluate("fixture.calls.some(c=>c[0]==='start-processing')")
    # Focus a clipped processing-format chip without browser auto-scroll.
    # The rail itself reveals the complete hit target before any activation.
    format_rail=result.locator('#next-media-container-choices .next-choice-options')
    flac=format_rail.get_by_role('radio',name='FLAC · Convert',exact=True)
    format_rail.evaluate('e=>e.scrollLeft=0');initial=page.locator('#next-media-format').input_value()
    flac.evaluate('e=>e.focus({preventScroll:true})')
    wait_js(page,"""(()=>{const e=[...document.querySelectorAll('#next-media-container-choices [role=radio]')].find(x=>x.textContent==='FLAC · Convert');const a=e.getBoundingClientRect(),r=e.parentElement.getBoundingClientRect();return document.activeElement===e&&a.left>=r.left-1&&a.right<=r.right+1})()""")
    assert page.locator('#next-media-format').input_value()==initial
    page.keyboard.press('Space');expect(result.locator('#next-media-filename-preview')).to_have_text('Fixture.flac');expect(result.locator('#next-media-size')).to_contain_text('Converts to FLAC')
    assert not page.evaluate("fixture.calls.some(c=>c[0]==='start-processing')")
    page.locator('#next-inline-media-back').click();expect(dialog.locator('#add-url')).to_be_visible();page.evaluate("fixture.art='data:image/png;base64,AAAA'");fill_value(page.locator('#add-url'),VIDEO);page.locator('#paste-start').click();expect(result.locator('.next-thumbnail')).to_have_attribute('aria-label','Artwork unavailable');assert result.locator('.next-thumbnail').bounding_box()['width']==48
    page.set_viewport_size(dict(width=1440,height=900))
    assert result.locator('.next-media-meta').evaluate("e=>{const t=e.querySelector('.next-thumbnail').getBoundingClientRect(),i=e.querySelector('.next-media-identity').getBoundingClientRect();return Math.abs(i.left-t.right-12)<2}")
    if shots:page.screenshot(path=shots/f'{design}-missing-art-fixture.png')
    page.set_viewport_size(dict(width=800,height=560))
    page.locator('#next-inline-media-back').click();page.evaluate('fixture.noSpotifyMetadata=true');fill_value(page.locator('#add-url'),SPOTIFY);page.locator('#paste-start').click();expect(page.locator('#dialog-heading')).to_have_text('Spotify link');expect(page.locator('#next-media-status')).to_contain_text('Track information is unavailable');assert result.locator('#next-media-download').count()==0
    if shots:page.screenshot(path=shots/f'{design}-spotify-unavailable-fixture.png')
    page.locator('#next-inline-media-back').click();page.evaluate('fixture.noSpotifyMetadata=false');fill_value(page.locator('#add-url'),SPOTIFY);page.locator('#paste-start').click();expect(page.locator('#dialog-heading')).to_have_text('Spotify track');expect(result).to_contain_text('Metadata-only fixture');assert result.locator('#next-media-download').count()==0
    page.locator('#next-inline-media-back').click();fill_value(page.locator('#add-url'),'https://www.youtube.com/playlist?list=fixture');page.locator('#paste-start').click();entries=page.locator('#next-media-items');expect(entries.locator('li')).to_have_count(25)
    entries.get_by_role('checkbox',name='Select Track 02',exact=True).check();entries.get_by_role('checkbox',name='Select Track 07',exact=True).check();entries.get_by_role('button',name='7. Track 07',exact=False).click();page.locator('#next-media-items-next').click();page.locator('#next-media-items-previous').click()
    fill_value(page.locator('#next-media-items-search'),'Track 07');expect(entries.get_by_role('checkbox')).to_be_checked();expect(page.locator('#next-media-items-summary')).to_contain_text('2 selected')
    page.evaluate("()=>{window.ywdMediaBatchOpen=(urls,token,meta)=>{fixture.batchOpen.push({urls,token,active:fixture.token,focus:meta.focusedURL});fixture.playlistBack=meta.onBack;return true}}")
    page.get_by_role('button',name='Review selected items').click();assert page.evaluate("fixture.batchOpen[0].urls.join('|')==='https://www.youtube.com/watch?v=fixture-1|https://www.youtube.com/watch?v=fixture-6' && fixture.batchOpen[0].active===fixture.batchOpen[0].token && fixture.batchOpen[0].focus==='https://www.youtube.com/watch?v=fixture-6'")
    page.evaluate('fixture.playlistBack()');expect(page.locator('#next-media-items-search')).to_have_value('Track 07');expect(entries.get_by_role('checkbox')).to_be_checked();expect(page.locator('#next-media-items-summary')).to_contain_text('2 selected');assert not page.evaluate("fixture.calls.some(c=>c[0]==='start-processing')")
    if shots:page.screenshot(path=shots/f'{design}-playlist-restored.png')
    page.get_by_role('button',name='Cancel',exact=True).last.click();expect(dialog).not_to_be_visible();assert not page.evaluate("fixture.calls.some(c=>c[0]==='start-processing')")
    print('PASS',design,'real renderer: artwork, compact pinned footer, drag/no accidental choice, RTL keyboard, capability-first Spotify, playlist selection/token/back; fixtures only')
if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
    with sync_playwright() as pw:
      browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox']);shots=Path(os.environ['YWD_FOLLOWUP_SINGLE_SHOTS']) if 'YWD_FOLLOWUP_SINGLE_SHOTS' in os.environ else None
      if shots:shots.mkdir(parents=True,exist_ok=True)
      for design in ['original','v2']:
        page=browser.new_page(viewport=dict(width=1440,height=900));run(page,url,design,shots);page.close()
      browser.close()
