"""Focused P14 renderer fixture: localized Retry/disclosure targets and transfer alignment, not native evidence."""
from functools import partial
from http.server import ThreadingHTTPServer
from threading import Thread
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from design_v2_dialogs import root, fixture, Handler
import os,json
OUT=Path(os.environ.get("YWD_P14_RETRY_EVIDENCE",root/"p14-retry-alignment-evidence"))
OUT.mkdir(parents=True,exist_ok=True)
seed="""app.InterfaceDesign=async()=>'v2';test.items=[
{id:'active',fileName:'Distribution build.zip',url:'https://files.example/a',status:'downloading',total:100*1048576,downloaded:54*1048576,speed:5.4*1048576},
{id:'zero',fileName:'Paused network test while waiting for bytes.iso',url:'https://files.example/b',status:'downloading',total:200*1048576,downloaded:14*1048576,speed:0},
{id:'paused',fileName:'Media resources.7z',url:'https://files.example/c',status:'paused',total:55*1048576,downloaded:34*1048576,speed:0},
{id:'done',fileName:'Reference notes.pdf',url:'https://files.example/d',status:'completed',total:1048576,downloaded:1048576,speed:0},
{id:'fail',fileName:'A particularly long archive filename for a project with an essential distinguishing volume.part09.rar',url:'https://files.example/e',status:'error',total:15*1048576,downloaded:5*1048576,speed:0,error:'network timeout'},
{id:'held',fileName:'Update checklist.txt',url:'https://files.example/f',status:'held',total:2*1048576,downloaded:0,speed:0,queueHeld:true}];"""
with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=root/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  p=b.new_page(viewport={'width':1440,'height':900})
  p.add_init_script(fixture+seed);p.goto(f'http://127.0.0.1:{server.server_port}/');p.evaluate('window.ywdStartupReady')
  expect(p.locator('[data-id=active]')).to_be_visible(timeout=15000)
  reports=[]
  for theme in ['classic','cinema','light','cute','matrix','black']:
   p.evaluate("(t)=>document.documentElement.dataset.theme=t",theme)
   for lang,w,h in [('en',1440,900),('en',800,560),('fa',1440,900),('fa',800,560)]:
    p.evaluate('l=>window.ywdSetLanguage(l)',lang);p.set_viewport_size({'width':w,'height':h});p.wait_for_timeout(120)
    g=p.evaluate("""()=>{const r=e=>{let b=e.getBoundingClientRect();return [b.left,b.top,b.right,b.bottom,b.width,b.height]},rows=[...document.querySelectorAll('#download-list .download-row[data-id]')];return rows.map(e=>({id:e.dataset.id,progress:e.dataset.v2Progress,row:r(e),state:r(e.querySelector('.status-cell')),stats:r(e.querySelector('.v2-row-stats')),track:r(e.querySelector('.v2-card-transfer'))}))}""")
    for x in g:
     if x['progress'] in ['active','retained','indeterminate']:
      assert abs(x['track'][0]-x['stats'][0])<1.1 and abs(x['track'][2]-x['stats'][2])<1.1,x
    states=[x['state'][0] for x in g];assert max(states)-min(states)<1.1,g
    retry=p.locator('[data-id=fail] .row-transfer');more=p.locator('[data-id=fail] .row-more')
    expect(retry).to_be_visible();expect(more).to_be_visible()
    hit=p.locator('[data-id=fail]').evaluate("""e=>{const retry=e.querySelector('.row-transfer'),more=e.querySelector('.row-more'),label=retry.querySelector('.v2-retry-label');const rect=x=>x.getBoundingClientRect();const a=rect(retry),b=rect(more),l=rect(label),icon=rect(retry.querySelector('svg'));const center=x=>document.elementFromPoint(x.x+x.width/2,x.y+x.height/2);return {a:[a.left,a.right,a.width],b:[b.left,b.right,b.width],label:[l.left,l.right],vis:getComputedStyle(label).display,inside:icon.left>=a.left&&icon.right<=a.right&&(getComputedStyle(label).display==='none'||l.left>=a.left&&l.right<=a.right),hitA:retry.contains(center(a)),hitB:more.contains(center(b)),name:retry.getAttribute('aria-label'),title:retry.title}}""")
    assert hit['inside'] and hit['hitA'] and hit['hitB'] and hit['a'][2]>=32 and hit['b'][2]>=32,hit
    assert hit['a'][1]<=hit['b'][0] or hit['b'][1]<=hit['a'][0],hit
    assert hit['name'] and hit['title'],hit
    assert (hit['vis']=='none')==(w==800),hit
    p.screenshot(path=str(OUT/f'v2-{theme}-{lang}-{w}-states.png'))
    reports.append(dict(theme=theme,lang=lang,width=w,rows=g,retry=hit))
  (OUT/'active-alignment.json').write_text(json.dumps(reports,indent=2,ensure_ascii=False))
  print('PASS 24 state/alignment and disjoint Retry-target cases, both widths, six themes, EN/FA; matched metric rail/track; row state column stable',flush=True)
  b.close()
