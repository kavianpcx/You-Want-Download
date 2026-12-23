"""Focused P11 mixed-review geometry and controls (renderer, deterministic bridge).
Native packaged verification is separate; no claim of provider capability.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import argparse, json, os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
from p8_mixed_decision_ui import SCRIPT
BASE=Path(__file__).resolve().parents[1]
LAYOUT_FIXTURE=r'''
const defaultMixed=go.main.App.StartMixedMediaBatch;
go.main.App.StartMixedMediaBatch=async links=>{
 const seed=await defaultMixed(links);
 if(links.length===6)return seed;
 seed.items=links.map((url,i)=>({id:'stable-'+i,position:i+1,url,status:'ready',
   direct:i===0,result:i===0?{}:{kind:'video',title:'Long Persian عنوان طولانی · original-00002.webm',creator:'Fixture creator',durationSeconds:120,formats:[
   {id:'web',label:'WEBM 240p',extension:'webm',downloadable:true,mode:'video-audio'},
   {id:'original',label:'OGV 480p',extension:'ogv',downloadable:true,mode:'video-audio'}]}}));
 window.fixture.designSnapshot=seed;return seed;
};
const originalPreview=go.main.App.PreviewMediaBatchRequest;
go.main.App.PreviewMediaBatchRequest=async (t,req)=>{
 if(req.choices.some(c=>c.id.startsWith('stable-')))return req.choices.map(ch=>{
  const it=fixture.designSnapshot.items.find(i=>i.id===ch.id),fm=ch.formatId||'web',name=it.direct?'archive.zip':'video.'+(fm==='original'?'ogv':'webm');
  return {id:ch.id,eligible:true,fileName:name,formatId:it.direct?'':fm,sizeBytes:it.direct?100000:279000,finalPath:'/destination/'+name,planToken:'stable-plan',message:''};
 });
 return originalPreview(t,req);
};
'''
GEOMETRY=r'''()=>{const p=document.querySelector('#next-media-batch'),box=(s)=>{const e=p.querySelector(s)||document.querySelector(s);const r=e.getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height,bottom:r.bottom,right:r.right,scrollHeight:e.scrollHeight,scrollWidth:e.scrollWidth,clientHeight:e.clientHeight,clientWidth:e.clientWidth,display:getComputedStyle(e).display,overflow:getComputedStyle(e).overflow,position:getComputedStyle(e).position}};return {dialog:box('#add-dialog'),list:box('#next-media-batch-items'),pane:box('.next-batch-list-pane'),workspace:box('.next-batch-workspace'),inspector:box('.next-batch-inspector'),footer:box('.next-batch-footer'),pager:box('.next-batch-pagination'),controls:box('.next-batch-controls'),rows:[...p.querySelectorAll('.next-batch-row')].map(e=>{const r=e.getBoundingClientRect(),c=e.querySelector('input').getBoundingClientRect();return {id:e.dataset.entryId,y:r.y,bottom:r.bottom,height:r.height,check:[c.x,c.y,c.width,c.height]}})}}'''
def run(page,website,design,out,baseline):
 page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+SCRIPT+LAYOUT_FIXTURE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 page.goto(website+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
 theme=os.environ.get('P11_MIXED_THEME','classic');page.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
 panel=page.locator('#next-media-batch');dialog=page.locator('#add-dialog');rows=panel.locator('.next-batch-row');confirm=panel.locator('.next-media-split>.next-primary')
 records=[]
 for lang in ('en','fa'):
  page.evaluate('lang=>window.ywdSetLanguage(lang)',lang)
  for width,height in ((1440,900),(1010,660),(800,560)):
   page.set_viewport_size(dict(width=width,height=height))
   for count in (1,2,6):
    links=['https://files.test/archive.zip','https://media.test/watch/2'] if count<=2 else ['https://files.test/archive.zip','https://media.test/watch/2','https://files.test/tone.wav','https://media.test/watch/4','https://files.test/signed.zip?one=1','https://files.test/signed.zip?two=2']
    links=links[:count]
    page.evaluate('window.openPastedDownloads(false)')
    assert page.evaluate('(urls)=>window.ywdMixedBatchOpen(urls)',links)
    expect(rows).to_have_count(count)
    if count<=2:expect(confirm).to_be_enabled()
    else:page.wait_for_function("()=>JSON.parse(document.querySelector('#next-media-batch').dataset.reviewState).needsDecision.includes('signed-06')")
    page.wait_for_timeout(100)
    g=page.evaluate(GEOMETRY)
    row_space=g['list']['height']-sum(r['height'] for r in g['rows'])
    records.append({'design':design,'language':lang,'viewport':[width,height],'rows':count,'measurements':g,'list_unused_height':row_space})
    if not baseline:
     assert g['footer']['bottom']<=g['dialog']['bottom']+.75 and g['list']['bottom']<=g['footer']['y']+.75,(design,lang,width,count,g)
     assert g['list']['scrollWidth']<=g['list']['clientWidth']+2,(design,lang,width,count,g['list'])
     if count<=2:assert row_space<84,(design,lang,width,count,row_space)
     assert g['dialog']['bottom']-g['footer']['bottom']<30,(design,lang,width,count,g['dialog'],g['footer'])
     assert confirm.is_visible() and confirm.evaluate('e=>{const r=e.getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight&&r.left>=0&&r.right<=innerWidth}')
     # List size must be stable when filtering or toggling selection.
     if count==2:
      original=g['dialog']['height'];rows.nth(1).click()
      expect(panel.locator('.next-batch-detail-back')).to_be_visible()
      expect(panel.get_by_role('button',name='WEBM 240p',exact=True)).to_be_visible()
      panel.locator('.next-batch-detail-back').click();expect(rows).to_have_count(2)
      assert abs(dialog.evaluate('e=>e.getBoundingClientRect().height')-original)<2
     if count==6:
      oldheight=g['dialog']['height']
      search=panel.locator('.next-batch-controls>input')
      search.fill('signed');expect(rows).to_have_count(2)
      assert abs(dialog.evaluate('e=>e.getBoundingClientRect().height')-oldheight)<2
      search.fill('')
      expect(rows).to_have_count(count)
    page.screenshot(path=str(out/f'{design}-{lang}-{width}x{height}-rows{count}.png'))
    page.locator('#next-mixed-back').click();page.keyboard.press('Escape');expect(dialog).not_to_be_visible()
 (out/f'{design}-measurements.json').write_text(json.dumps(records,indent=2))
 print('PASS' if not baseline else 'BASELINE',design,len(records),'measured cases')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--baseline',action='store_true');p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start()
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   for design in ('original','v2'):
    page=browser.new_page(viewport={'width':1440,'height':900})
    run(page,f'http://127.0.0.1:{server.server_port}/',design,a.out,a.baseline);page.close()
   browser.close()
