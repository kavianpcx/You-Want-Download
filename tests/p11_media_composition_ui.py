"""Actual P11 renderer controls; synthetic artwork/bridge only, not live service proof."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,json,io,base64
from PIL import Image,ImageDraw
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE,fill_value
from next_phase2_features_ui import PHASE2
from next_media_jobs_ui import JOBS
from followup_single_media_ui import ART,open_review
ROOT=Path(__file__).resolve().parents[1]
im=Image.new('RGB',(128,128),'#995762');d=ImageDraw.Draw(im);d.rectangle((12,12,116,116),outline='#ffffff',width=3);d.text((24,54),'Cover fixture',fill='white')
buf=io.BytesIO();im.save(buf,format='PNG');COVER='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
SINGLE='https://www.youtube.com/watch?v=singlequality'
AUDIO='https://www.youtube.com/watch?v=audiofixture'
WIDE='https://www.youtube.com/watch?v=widefixture'
MISSING='https://www.youtube.com/watch?v=missingfixture'
FAIL='https://www.youtube.com/watch?v=failedart'
EXTRA=r"""
fixture.art='';fixture.cover='';fixture.bad='';fixture.wide='';
fixture.resolve=(raw,token)=>{
 const audio=raw.includes('audiofixture'),missing=raw.includes('missingfixture'),failed=raw.includes('failedart'),wide=raw.includes('widefixture');
 const formats=audio?[
  {id:'a1',mode:'audio-only',extension:'m4a',downloadable:true,bitrateKbps:128,sizeBytes:4096},
  {id:'a2',mode:'audio-only',extension:'opus',downloadable:true,bitrateKbps:128,sizeBytes:4096}]:
  [{id:'v1',mode:'video-audio',extension:'mp4',downloadable:true,height:720,width:1280,sizeBytes:4096},{id:'v2',mode:'video-audio',extension:'webm',downloadable:true,height:720,width:1280,sizeBytes:3072}];
 return {token,result:{kind:audio?'audio':'video',source:'youtube',status:'verified-downloadable',title:audio?'Authorized sound fixture':'A long mixed title برای بررسی طراحی و برش بدون گم شدن عنوان',creator:'Fixture creator',album:audio?'Fixture album':'',thumbnail:missing?'':failed?fixture.bad:wide?fixture.wide:audio?fixture.cover:fixture.art,durationSeconds:120,formats,canResolveCollection:!audio,recommendations:[{mode:formats[0].mode,kind:'recommended',formatId:formats[0].id}]}};
};
go.main.App.MediaProcessingChoices=async()=>[];
go.main.App.PreviewMediaFilename=async(token,id,template)=>'Fixture.'+({a1:'m4a',a2:'opus',v1:'mp4',v2:'webm'}[id]);
"""
def run(page,origin,shell,shots):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+EXTRA+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{shell}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
    page.goto(origin+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
    page.evaluate("([art,cover,bad,wide])=>{fixture.art=art;fixture.cover=cover;fixture.bad=bad;fixture.wide=wide}",[ART,COVER,'data:image/png;base64,iVBORw0KGgoAAAAAAAAAAAAAAAAAAAAA',WIDE_ART])
    receipts=[]
    for locale,theme in [('en','classic'),('en','light'),('fa','classic'),('fa','light')]:
      page.evaluate("([l,t])=>{document.documentElement.dataset.theme=t;window.ywdSetLanguage(l)}",[locale,theme])
      for w,h in [(1440,900),(1010,660),(800,560)]:
        page.set_viewport_size(dict(width=w,height=h))
        # locale activation occurs before review; use same actual entry path.
        open_review(page,SINGLE)
        expect(page.locator('.next-thumbnail')).to_have_attribute('data-art-state','loaded')
        expect(page.locator('#next-media-contents-choices')).to_be_hidden()
        expect(page.locator('#next-media-quality-choices')).to_be_hidden()
        expect(page.locator('#next-media-container-choices')).to_be_visible()
        expect(page.locator('#next-media-format')).to_have_value('v1')
        expect(page.locator('#next-media-download')).to_be_in_viewport()
        expect(page.locator('.next-media-timing')).to_be_hidden()
        expect(page.locator('.next-media-context [role=radio]')).to_have_count(2)
        assert page.locator('#next-media-collection').bounding_box()['x']-page.locator('#next-media-this-video').bounding_box()['x']<220 or locale=='fa'
        assert page.evaluate("fixture.calls.filter(c=>c[0]==='resolve'&&c[1].includes('playlist')).length===0")
        assert page.evaluate('''()=>{const r=document.querySelector('#next-media-review-body'),f=document.querySelector('.next-media-confirm');return r.getBoundingClientRect().bottom<=f.getBoundingClientRect().top+1&&r.scrollWidth<=r.clientWidth+2}''')
        page.locator('#next-media-container-choices [data-value^=WEBM]').click()
        expect(page.locator('#next-media-format')).to_have_value('v2');expect(page.locator('#next-media-filename-preview')).to_have_text('Fixture.webm')
        def ltr_parts(selector):
            return page.locator(selector).evaluate("e=>{const t=e.firstChild; if(t.nodeType!==3)return false;const v=t.data;if(v.length<2)return false;const a=document.createRange(),b=document.createRange();a.setStart(t,0);a.setEnd(t,1);b.setStart(t,v.length-1);b.setEnd(t,v.length);return getComputedStyle(e).direction==='ltr'&&getComputedStyle(e).unicodeBidi==='isolate'&&a.getBoundingClientRect().left<b.getBoundingClientRect().left}")
        metric=page.locator('#next-media-size bdi');expect(metric).to_have_text('3.00 KB')
        assert ltr_parts('#next-media-size bdi'), (shell,locale,theme,w,h,'size order')
        assert ltr_parts('.p11-media-source bdi:last-child'), (shell,locale,theme,w,h,'duration order')
        rect=page.locator('.next-thumbnail').bounding_box();receipts.append({'shell':shell,'locale':locale,'theme':theme,'viewport':[w,h],'art':[rect['width'],rect['height']],'actualFormat':'v2'})
        if shots:page.screenshot(path=shots/f'{shell}-{locale}-{theme}-{w}x{h}-single-format.png')
        page.locator('#next-media-review-close').click();expect(page.locator('#add-dialog')).not_to_be_visible()
    page.evaluate("window.ywdSetLanguage('en');document.documentElement.dataset.theme='classic'")
    page.set_viewport_size(dict(width=1010,height=660))
    for other in ('cinema','cute','matrix','black'):
        page.evaluate("theme=>document.documentElement.dataset.theme=theme",other);open_review(page,SINGLE)
        expect(page.locator('.next-thumbnail')).to_have_attribute('data-art-state','loaded')
        expect(page.locator('#next-media-format')).to_have_value('v1');expect(page.locator('#next-media-download')).to_be_enabled()
        expect(page.locator('#next-media-download')).to_be_in_viewport()
        if shots:page.screenshot(path=shots/f'{shell}-en-{other}-1010x660-smoke.png')
        page.locator('#next-media-review-close').click()
    page.evaluate("document.documentElement.dataset.theme='classic'")

    page.set_viewport_size(dict(width=1440,height=900));open_review(page,AUDIO)
    expect(page.locator('.next-thumbnail')).to_have_attribute('data-art-state','loaded')
    expect(page.locator('#next-media-contents-choices')).to_be_hidden();expect(page.locator('#next-media-quality-choices')).to_be_hidden()
    rect=page.locator('.next-thumbnail').bounding_box();assert abs(rect['width']-rect['height'])<=1
    expect(page.locator('.p11-media-creator')).to_contain_text('Fixture album')
    if shots:page.screenshot(path=shots/f'{shell}-square-cover.png')
    page.locator('#next-media-review-close').click();open_review(page,WIDE)
    expect(page.locator('.next-thumbnail')).to_have_attribute('data-art-state','loaded');assert page.locator('.next-thumbnail img').evaluate("e=>getComputedStyle(e).objectFit")== 'contain'
    if shots:page.screenshot(path=shots/f'{shell}-wide-art.png')
    page.locator('#next-media-review-close').click();open_review(page,MISSING)
    expect(page.locator('.next-thumbnail')).to_have_attribute('data-art-state','unavailable');assert page.locator('.next-thumbnail').bounding_box()['width']==48
    if shots:page.screenshot(path=shots/f'{shell}-absent-art.png')
    page.locator('#next-media-review-close').click();open_review(page,FAIL)
    expect(page.locator('.next-thumbnail')).to_have_attribute('data-art-state','unavailable');assert page.locator('.next-thumbnail').bounding_box()['width']>48
    if shots:page.screenshot(path=shots/f'{shell}-decode-failed.png')
    page.locator('#next-media-review-close').click()
    assert page.evaluate("!fixture.calls.some(c=>['start-processing','confirmed-media','confirmed-phase2-media'].includes(c[0]))")
    print(json.dumps({'shell':shell,'receipts':receipts,'artwork':'controlled fixtures; loaded square and wide, absent and decode error','no_jobs':True}))
im=Image.new('RGB',(480,80),'#235b82');buf=io.BytesIO();im.save(buf,format='PNG');WIDE_ART='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start();origin=f'http://127.0.0.1:{server.server_port}/'
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            shots=Path(os.environ['P11_MEDIA_SHOTS']) if 'P11_MEDIA_SHOTS' in os.environ else None
            if shots:shots.mkdir(parents=True,exist_ok=True)
            for shell in ('original','v2'):
                page=browser.new_page(viewport=dict(width=1440,height=900));run(page,origin,shell,shots);page.close()
            browser.close()
