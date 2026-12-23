"""Focused P13 source renderer checks: real UI and synthetic source receipts.
No provider credentials or real media/download claim."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,json
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
from next_media_jobs_ui import JOBS
from p11_media_composition_ui import COVER,ART
from followup_single_media_ui import open_review
ROOT=Path(__file__).resolve().parents[1]
WIKI='https://commons.wikimedia.org/wiki/File:Controlled.ogv'
SPOT='https://open.spotify.com/playlist/0000000000000000000000'
FIXTURE=r"""
fixture.art='';fixture.cover='';
const classifyP13=go.main.App.ClassifyLink;
go.main.App.ClassifyLink=async raw=>raw.includes('commons.wikimedia')?{kind:'video',source:'wikimedia',status:'verified-downloadable'}:classifyP13(raw);
const multiP13=go.main.App.ClassifyLinks;
go.main.App.ClassifyLinks=async raws=>Promise.all(raws.map(async raw=>raw.includes('commons.wikimedia')?{url:raw,kind:'video',source:'wikimedia',status:'verified-downloadable'}:(await multiP13([raw]))[0]));
fixture.resolve=(raw,token)=>{
 if(raw.includes('spotify'))return {token,result:{kind:'playlist',source:'spotify',status:'metadata-only',title:'Controlled playlist',thumbnail:fixture.cover,formats:[]}};
 return {token,result:{kind:'video',source:'wikimedia',status:'verified-downloadable',title:'Controlled publisher video',thumbnail:fixture.art,durationSeconds:3,formats:[
 {id:'original',mode:'video-audio',height:480,extension:'ogv',videoCodec:'theora',audioCodec:'vorbis',downloadable:true,sizeBytes:285750},
 {id:'low',mode:'video-audio',height:240,extension:'webm',downloadable:true,sizeBytes:10000},
 {id:'webm480',mode:'video-audio',height:480,extension:'webm',downloadable:true,sizeBytes:234300},
 {id:'audio1',mode:'audio-only',extension:'flac',audioBitrateKbps:128,downloadable:true,sizeBytes:9999}],recommendations:[{mode:'video-audio',kind:'original',formatId:'original'},{mode:'video-audio',kind:'best-quality',formatId:'webm480'},{mode:'video-audio',kind:'recommended',formatId:'webm480'}]}};
};
go.main.App.MediaProcessingChoices=async()=>[];
go.main.App.PreviewMediaFilename=async(token,id,template)=>'Controlled.'+({original:'ogv',low:'webm',webm480:'webm',audio1:'flac'}[id]);
go.main.App.ListMediaPresets=async()=>({presets:[],defaultId:''});
go.main.App.MatchMediaPreset=async(token,p)=>p.preference==='original'?'original':'webm480';
"""
def box(page,selector):
 return page.locator(selector).bounding_box()
def run(page,origin,shell,shots):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+FIXTURE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{shell}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(origin+'?existing');expect(page.locator('[data-id=older]')).to_be_visible();page.evaluate("([art,cover])=>{fixture.art=art;fixture.cover=cover}",[ART,COVER])
 receipts=[]
 for lang,theme,w,h,forced in [('en','classic',1440,900,False),('en','classic',800,560,False),('fa','light',800,560,False),('en','classic',800,560,True)]:
  page.set_viewport_size(dict(width=w,height=h));page.emulate_media(forced_colors='active' if forced else 'none')
  page.evaluate("([l,t])=>{document.documentElement.dataset.theme=t;window.ywdSetLanguage(l)}",[lang,theme])
  open_review(page,WIKI)
  expect(page.locator('.next-thumbnail')).to_have_attribute('data-art-state','loaded')
  expect(page.locator('#next-media-format')).to_have_value('webm480')
  quality=page.locator('#next-media-quality-choices')
  expect(quality.locator('[role=radio]')).to_have_count(2)
  assert quality.locator('[role=radio]').evaluate_all("es=>es.map(e=>e.dataset.value)")==['240p','480p']
  picker=page.locator('#next-media-container-choices')
  original=picker.locator('[data-value$="publisher-original"]')
  expect(original).to_contain_text('OGV');expect(original.locator('bdi')).to_have_text('OGV · 279.1 KB')
  origbox=original.bounding_box()
  assert origbox and origbox['width']>0
  original.click();expect(page.locator('#next-media-format')).to_have_value('original');expect(page.locator('#next-media-filename-preview')).to_have_text('Controlled.ogv')
  # Actual keyboard focus must remain visible; selected border can be
  # transparent outside forced colors to avoid double bright frame.
  chosen=picker.locator('[aria-checked=true]');chosen.focus();page.keyboard.press('Tab');page.keyboard.press('Shift+Tab')
  state=chosen.evaluate("e=>{const c=getComputedStyle(e);return {outline:c.outlineStyle,width:parseFloat(c.outlineWidth),border:c.borderTopColor,focus:e.matches(':focus-visible')}}")
  assert state['focus'] and state['outline']=='solid' and state['width']>=2,(shell,lang,w,h,forced,state)
  if not forced:assert state['border'] in ('transparent','rgba(0, 0, 0, 0)'),state
  poster=box(page,'.next-thumbnail');identity=box(page,'.next-media-identity')
  assert abs(poster['y']+poster['height']/2-identity['y']-identity['height']/2)<2,(poster,identity)
  change,rename=box(page,'#next-media-browse'),box(page,'#next-media-rename')
  assert abs(change['x']-rename['x'])<=1 and abs(change['width']-rename['width'])<=1 and abs(change['height']-rename['height'])<=1,(change,rename)
  expect(page.locator('#next-media-download')).to_be_in_viewport()
  if shots:page.screenshot(path=shots/f'p13-{shell}-{lang}-{theme}-{w}x{h}-forced{forced}-original.png')
  # A separate saved preset still resolves the same exact publisher ID.
  page.evaluate("window.ywdApplyMediaPreset({preference:'original',mode:'video-audio',name:'Controlled preset'})")
  expect(page.locator('#next-media-format')).to_have_value('original')
  page.keyboard.press('Escape');expect(page.locator('#add-dialog')).not_to_be_visible()
  open_review(page,SPOT)
  expect(page.locator('.next-thumbnail')).to_have_attribute('data-art-state','loaded')
  assert page.locator('.next-thumbnail').evaluate('e=>Math.abs(e.offsetWidth-e.offsetHeight)<=1')
  expect(page.locator('.p11-media-creator')).to_be_hidden()
  assert page.locator('.p13-spotify-count').count()==0
  assert page.locator('#next-media-status').evaluate("e=>e.parentElement.id==='next-media-review-body'&&e.compareDocumentPosition(document.querySelector('.next-media-meta'))&Node.DOCUMENT_POSITION_PRECEDING")
  close,source,footer=box(page,'#next-media-review-close'),box(page,'#next-media-source'),box(page,'.p13-spotify-actions')
  gap=max(source['x']-close['x']-close['width'],close['x']-source['x']-source['width'])
  assert abs(gap-8)<2,(shell,lang,forced,close,source,footer,gap)
  assert page.locator('#next-media-download').count()==0
  if shots:page.screenshot(path=shots/f'p13-{shell}-{lang}-{theme}-{w}x{h}-forced{forced}-spotify.png')
  page.keyboard.press('Escape');expect(page.locator('#add-dialog')).not_to_be_visible()
  receipts.append({'shell':shell,'lang':lang,'viewport':[w,h],'forced':forced,'real_quality_values':['240p','480p'],'publisher_id':'original','focus':state,'spotify_gap_px':gap,'art_center_delta':abs(poster['y']+poster['height']/2-identity['y']-identity['height']/2)})
 assert not page.evaluate("fixture.calls.some(c=>['start-processing','confirmed-media','confirmed-phase2-media'].includes(c[0]))")
 print(json.dumps(receipts,ensure_ascii=False))
if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start();origin=f'http://127.0.0.1:{server.server_port}/'
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   shots=Path(os.environ['P13_MEDIA_SHOTS']) if 'P13_MEDIA_SHOTS' in os.environ else None
   if shots:shots.mkdir(parents=True,exist_ok=True)
   for shell in ('original','v2'):
    page=browser.new_page(viewport=dict(width=1440,height=900));run(page,origin,shell,shots);page.close()
   browser.close()
