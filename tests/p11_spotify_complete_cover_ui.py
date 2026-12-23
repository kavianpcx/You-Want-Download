"""Metadata-only Spotify albums/playlists must preserve the complete square cover.
Controlled artwork source fixture; independent native live provider evidence separate.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from threading import Thread
from pathlib import Path
import os,json
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
from next_media_jobs_ui import JOBS
from p11_media_composition_ui import COVER
from followup_single_media_ui import open_review
ROOT=Path(__file__).resolve().parents[1]
SCRIPT="""
fixture.resolve=(raw,token)=>{
 const kind=raw.includes('/album/')?'album':raw.includes('/playlist/')?'playlist':'audio';
 return {token,result:{kind,source:'spotify',status:'metadata-only',title:'Metadata-only '+kind,thumbnail:fixture.cover,formats:[],canResolveCollection:false}};
};
"""
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/?existing'
 with sync_playwright() as pw:
  browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  receipts=[]
  for design in ('original','v2'):
   page=browser.new_page(viewport=dict(width=1440,height=900));page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+SCRIPT+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
   page.goto(url);expect(page.locator('[data-id=older]')).to_be_visible();page.evaluate('(cover)=>fixture.cover=cover',COVER)
   for w,h in ((1440,900),(1010,660),(800,560)):
    page.set_viewport_size(dict(width=w,height=h))
    for kind in ('album','playlist','track'):
     open_review(page,'https://open.spotify.com/'+kind+'/0000000000000000000000')
     expect(page.locator('.next-thumbnail')).to_have_attribute('data-art-state','loaded')
     expect(page.locator('#next-media-source')).to_be_in_viewport()
     expect(page.locator('#next-media-source')).to_have_text('Open in Spotify')
     assert page.locator('#next-media-download').count()==0 and page.locator('#next-media-items').count()==0
     proof=page.locator('.next-thumbnail').evaluate("""e=>{const r=e.getBoundingClientRect(),i=e.querySelector('img'),t=i.getBoundingClientRect(),c=getComputedStyle(i);return {thumb:[r.x,r.y,r.width,r.height],image:[t.x,t.y,t.width,t.height],objectFit:c.objectFit,natural:[i.naturalWidth,i.naturalHeight]}}""")
     box=proof['thumb'];image=proof['image']
     assert abs(box[2]-box[3])<=1,(design,w,h,kind,'nonsquare cover frame',proof)
     assert image[0]>=box[0]-1 and image[1]>=box[1]-1 and image[0]+image[2]<=box[0]+box[2]+1 and image[1]+image[3]<=box[1]+box[3]+1,(design,w,h,kind,'image outside frame',proof)
     assert proof['objectFit']=='contain' and proof['natural']==[128,128],proof
     receipts.append({'design':design,'viewport':[w,h],'source_metadata_kind':kind,**proof})
     page.keyboard.press('Escape');expect(page.locator('#add-dialog')).not_to_be_visible()
   page.close()
  browser.close()
  print(json.dumps({'cases':len(receipts),'test_type':'source controlled metadata only; no live provider claim','actual_geometry':receipts},ensure_ascii=False))
