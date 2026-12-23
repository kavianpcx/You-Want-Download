"""Current renderer fixture only; separate from Windows tagged/production QA.

Checks the regression after End/range THEN revealing the selection summary,
real rectangles and hit testing, row focus, both scroll directions and pager.
Halved CSS viewport with DPR 2 is explicitly 200% renderer emulation, not OS DPI verification.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,json,argparse
from playwright.sync_api import sync_playwright,expect
from p8_playlist_route import BRIDGE,NEXT_BRIDGE,PHASE2,FIXTURE,QuietHandler,route
BASE=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('P11_PLAYLIST_OUT','/tmp/ywd-p11-playlist'))
OUT.mkdir(parents=True,exist_ok=True)
MEASURE=r'''()=> {
 const body=document.querySelector('#next-media-review-body'),list=document.querySelector('#next-media-items'), pager=document.querySelector('#next-playlist-pager'),footer=document.querySelector('#next-media-results>.next-media-confirm'), rows=[...list.querySelectorAll('.next-playlist-row')];
 const rect=e=>{let b=e.getBoundingClientRect();return {x:b.x,y:b.y,right:b.right,bottom:b.bottom,width:b.width,height:b.height}};
 const intersection=(a,b)=>{if(!a||!b)return null;const x=Math.max(a.x,b.x),y=Math.max(a.y,b.y),right=Math.min(a.right,b.right),bottom=Math.min(a.bottom,b.bottom);return right-x>0.1&&bottom-y>0.1?{x,y,right,bottom,width:right-x,height:bottom-y}:null};
 const fallback=body.classList.contains('next-playlist-short'), viewport=intersection(intersection(rect(body),rect(list)),{x:0,y:0,right:innerWidth,bottom:innerHeight});
 const footerRect=rect(footer),pagerRect=rect(pager);
 const active=document.activeElement,activeRow=active?.closest('.next-playlist-row');const targetRect=activeRow&&rect(active);
 const hitRows=rows.filter(row=>{let b=rect(row);return viewport&&b.y>=viewport.y-.5&&b.bottom<=viewport.bottom+.5});
 const clipped=rows.map(row=>({ordinal:row.dataset.ordinal,visible:intersection(rect(row),viewport)})).filter(e=>e.visible);
 const bad=clipped.filter(e=>intersection(e.visible,pagerRect)||intersection(e.visible,footerRect)).map(e=>e.ordinal);
 const hit=hitRows.at(-1), probes=[];
 if(hit){const r=rect(hit),x=Math.max(viewport.x+8,Math.min(r.x+r.width*.5,viewport.right-16));for(const y of [r.y+2,r.y+r.height/2,r.bottom-2]){const e=document.elementFromPoint(x,y);probes.push({x,y,hit:e?.closest('.next-playlist-row')?.dataset.ordinal||null,expected:hit.dataset.ordinal,id:e?.id||'',tag:e?.tagName||''})}}
 const style=e=>({overflow:getComputedStyle(e).overflow,position:getComputedStyle(e).position,clientHeight:e.clientHeight,scrollHeight:e.scrollHeight,scrollTop:e.scrollTop});
 const scale=rect(body).height/(body.offsetHeight||rect(body).height||1);const focusStyle=active&&getComputedStyle(active),ring=focusStyle&&focusStyle.outlineStyle!=='none'?(parseFloat(focusStyle.outlineWidth||'0')+Math.max(0,parseFloat(focusStyle.outlineOffset||'0')))*scale:0;
 return {fallback,body:rect(body),list:rect(list),viewport,pager:pagerRect,footer:footerRect,bodyStyle:style(body),listStyle:style(list),bad,visibleRows:clipped.map(e=>e.ordinal),completeRows:hitRows.map(e=>e.dataset.ordinal),probes,focus:targetRect&&{ordinal:activeRow.dataset.ordinal,rect:targetRect,ring,inside:viewport&&targetRect.y-ring>=viewport.y-1&&targetRect.bottom+ring<=viewport.bottom+1&&targetRect.x-ring>=viewport.x-1&&targetRect.right+ring<=viewport.right+1},selection:document.querySelector('#next-media-items-summary').textContent,page:document.querySelector('#next-playlist-page-indicator').textContent,screen:[innerWidth,innerHeight],scale}
}'''
def settle(page):
    page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
def inspect(page,tag,focus=False,hit=True):
    settle(page)
    g=page.evaluate(MEASURE)
    assert not g['bad'],(tag,'row intersects pager/footer',g)
    assert g['footer']['bottom']<=g['screen'][1]+1,(tag,'footer clipped',g)
    assert g['pager']['bottom']<=g['footer']['y']+1 or g['fallback'],(tag,'pager overlaps footer',g)
    if not g['fallback']:
        assert 'auto' in g['listStyle']['overflow'] and g['bodyStyle']['overflow']=='hidden',(tag,'unexpected scroll plane',g)
        assert abs(g['bodyStyle']['scrollHeight']-g['bodyStyle']['clientHeight'])<=1,(tag,'body overflow',g)
    if focus:
        assert g['focus'] and g['focus']['inside'],(tag,'focus target/ring cropped',g)
    if hit:
        assert g['completeRows'],(tag,'no full target row',g)
        assert len(g['probes'])==3 and all(probe['expected']==probe['hit'] for probe in g['probes']),(tag,'hit-test intercepted',g)
    return dict(tag=tag,**g)
def scroll_list(page,amount,absolute=False):
    page.evaluate('''([amount,absolute])=>{const b=document.querySelector('#next-media-review-body'),e=b.classList.contains('next-playlist-short')?b:document.querySelector('#next-media-items');e.scrollTop=absolute?amount:e.scrollTop+amount}''',[amount,absolute])
    settle(page)
def open_selection(page):
    t=page.locator('#next-playlist-selection-toggle')
    if t.is_visible() and t.get_attribute('aria-expanded')!='true':t.click()
def run(page,url,design,lang,width,height,theme,zoom,counts):
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+FIXTURE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
    page.goto(url);expect(page.locator('[data-id=older]')).to_be_visible()
    page.evaluate('([lang,theme])=>{window.ywdSetLanguage(lang);document.documentElement.dataset.theme=theme}',[lang,theme])
    results=[]
    for count in counts:
        page.keyboard.press('Control+n');field=page.locator('#add-url');expect(field).to_be_visible();field.fill('https://www.youtube.com/playlist?list='+str(count));page.keyboard.press('Control+Enter')
        rows=page.locator('#next-media-items li.next-playlist-row');expect(rows).to_have_count(25)
        summary=page.locator('#next-media-items-summary')
        # Native-like keyboard focus/range across page boundaries.
        rows.first.locator('.next-playlist-identity').focus();page.keyboard.press('Space');page.keyboard.press('End')
        expect(rows.last).to_have_attribute('data-ordinal',str(count));expect(rows.last.locator('.next-playlist-identity')).to_be_focused()
        page.keyboard.press('Shift+Space')
        expected=page.evaluate('n=>new Intl.NumberFormat(document.documentElement.lang).format(n)',count-2)
        expect(summary).to_contain_text(expected)
        stem=f'{design}-{lang}-{theme}-{width}x{height}-zoom{zoom}-{count}'
        g=inspect(page,stem+'-end',focus=True)
        assert g['focus']['ordinal']==str(count),(stem,g)
        results.append(g)
        # Reproduce owner screenshot after bringing summary back into view.
        summary.evaluate('e=>e.scrollIntoView({block:"start"})')
        g=inspect(page,stem+'-summary',hit=False)
        results.append(g)
        if not g['fallback']:
            assert g['completeRows'] and len(g['probes'])==3 and all(probe['expected']==probe['hit'] for probe in g['probes']),(stem,'summary hit-test regression',g)
        assert ('40' in g['page'] or '۴۰' in g['page']) if count==1000 else ('4' in g['page'] or '۴' in g['page']),g
        page.screenshot(path=OUT/(stem+'-summary.png'))
        # Explicit down/up scrolling; at least one full row must be hit-testable
        # at each tested intermediate scroll position.
        rows.nth(5).locator('.next-playlist-identity').focus()
        results.append(inspect(page,stem+'-up-focus',focus=True))
        scroll_list(page,100);results.append(inspect(page,stem+'-scroll-down'))
        scroll_list(page,-80);results.append(inspect(page,stem+'-scroll-up'))
        page.locator('#next-media-items-previous').click()
        expect(rows.last).to_have_attribute('data-ordinal',str(count-25))
        page.locator('#next-media-items-next').click();expect(rows.last).to_have_attribute('data-ordinal',str(count))
        open_selection(page);page.locator('#next-media-items-clear').click()
        toggle=page.locator('#next-playlist-selection-toggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded')=='true':
            toggle.focus();page.keyboard.press('Escape');expect(toggle).to_have_attribute('aria-expanded','false');expect(page.locator('#add-dialog')).to_be_visible();expect(toggle).to_be_focused()
        search=page.locator('#next-media-items-search');search.fill('QA track 0002');expect(rows).to_have_count(1)
        rows.first.get_by_role('checkbox').check();search.fill(f'QA track {count:04}');expect(rows).to_have_count(1)
        # The hidden selection survives. Pager disappears for one matching page.
        expect(page.locator('#next-playlist-pager')).to_be_hidden()
        search.fill('QA track 0002');expect(rows.first.get_by_role('checkbox')).to_be_checked()
        results.append(inspect(page,stem+'-filtered',hit=False))
        rows.first.locator('.next-playlist-identity').focus();page.keyboard.press('ArrowDown');results.append(inspect(page,stem+'-filtered-focus',focus=True,hit=True))
        menu=rows.first.locator('.next-playlist-actions');trigger=menu.locator('summary');trigger.click()
        assert menu.evaluate('e=>e.open'),stem
        page.keyboard.press('Escape');assert not menu.evaluate('e=>e.open'),stem
        expect(trigger).to_be_focused();expect(page.locator('#add-dialog')).to_be_visible()
        page.keyboard.press('Escape');expect(page.locator('#add-dialog')).not_to_be_visible()
    print('PASS',design,lang,theme,width,height,'zoom',zoom,counts,flush=True)
    return results
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--quick',action='store_true');ap.add_argument('--design',choices=['original','v2']);ap.add_argument('--other-themes',action='store_true');args=ap.parse_args()
    results=[]
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
        Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/?existing'
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
            for design in (args.design,) if args.design else ('original','v2'):
                if args.other_themes:
                    for theme in ('cinema','cute','matrix','black'):
                        page=browser.new_page(viewport=dict(width=1010,height=660));page.set_default_timeout(10000)
                        results+=run(page,url,design,'en',1010,660,theme,1,(1000,));page.close()
                    continue
                for lang in ('en','fa'):
                    for width,height in ((800,560),(1010,660),(1440,900)):
                        for theme in ('classic','light'):
                            if args.quick and theme!='classic':continue
                            page=browser.new_page(viewport=dict(width=width,height=height));page.set_default_timeout(10000)
                            results+=run(page,url,design,lang,width,height,theme,1,(100,1000));page.close()
                        # CSS zoom emulation exercised separately; it is not native DPI.
                        page=browser.new_page(viewport=dict(width=width//2,height=height//2),device_scale_factor=2);page.set_default_timeout(10000)
                        results+=run(page,url,design,lang,width,height,'classic',2,(1000,));page.close()
            browser.close()
    (OUT/'report.json').write_text(json.dumps({'method':'Chromium source renderer, deterministic controlled fixture; 200% emulation uses half logical viewport + DPR 2, not native DPI','cases':results},indent=2))
    print('PASS',len(results),'geometry states')
