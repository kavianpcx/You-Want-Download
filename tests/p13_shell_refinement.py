"""Renderer-only exact source queue/download visual refinement, no transfer engine."""
from functools import partial
from pathlib import Path
from http.server import ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from design_v2_dialogs import fixture, Handler
import os,json
BASE=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('P13_SHELL_OUT',BASE/'p13-shell-evidence'));OUT.mkdir(parents=True,exist_ok=True)
ASSERT=os.environ.get('P13_BASELINE')!='1'
SEED=r"""
test.queues=[{id:'q',name:'Weekly archive',concurrency:2,weeklySchedule:{localTime:'08:30',endLocalTime:'14:00',weekdays:[5],timeZone:'UTC'}}];
const names=['Distribution build.zip','Media resources.7z','Reference notes.pdf','A particularly long archive filename for a project with an essential distinguishing volume.part09.rar','Test renders.mov','Update checklist.txt'];
test.items=names.map((fileName,i)=>({id:'job-'+i,fileName,url:'https://files.example/'+i,queueId:'q',queuePosition:i+1,queueHeld:true,status:'held',total:(i+1)*1048576,downloaded:0,speed:0}));
"""
GEOM=r"""()=>{const r=e=>{let b=e.getBoundingClientRect();return [b.left,b.top,b.right,b.bottom,b.width,b.height]},member=document.querySelector('[data-queue-member=job-0] .queue-file-name'),title=member.querySelector('.multipart-name'),glyph=member.querySelector('.queue-file-icon,.v2-queue-file-icon'),prefix=title.querySelector('.multipart-prefix'),tail=title.querySelector('.multipart-suffix'),long=document.querySelector('[data-queue-member=job-3] .multipart-name'),longtail=long.querySelector('.multipart-suffix');
return {member:r(member),title:r(title),identity:r(member.querySelector(".v2-queue-member-label")||title),glyph:r(glyph),prefix:r(prefix),tail:r(tail),long:r(long),longTail:r(longtail),text:title.textContent,tailText:longtail.textContent,days:[...document.querySelectorAll('.scheduler-weekdays label')].map(e=>({label:e.textContent,rect:r(e),text:r(e.querySelector('.queue-weekday-label')),selected:e.querySelector('input').checked})),start:r(document.querySelector('#queue-start-clock')),end:r(document.querySelector('#queue-end-clock'))}}"""
reports=[]
with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=BASE/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for mode in ('original','v2'):
   p=b.new_page(viewport={'width':1440,'height':900})
   p.add_init_script(fixture+SEED+f"\napp.InterfaceDesign=async()=>'{mode}';")
   p.goto(f'http://127.0.0.1:{server.server_port}/');p.evaluate('window.ywdStartupReady')
   expect(p.locator('[data-id=job-0]')).to_be_visible(timeout=15000)
   if mode=='v2':
    for theme in ['classic','light']:
     p.evaluate("(t)=>document.documentElement.dataset.theme=t",theme)
     for lang in ['en','fa']:
      p.evaluate('l=>window.ywdSetLanguage(l)',lang)
      for w,h in [(1440,900),(800,560)]:
       p.set_viewport_size({'width':w,'height':h});p.wait_for_timeout(150)
       g=p.locator('[data-id=job-0]').evaluate("""e=>{const r=x=>{let b=x.getBoundingClientRect();return [b.left,b.top,b.right,b.bottom,b.width,b.height]};return {row:r(e),file:r(e.querySelector('.file-cell')),state:r(e.querySelector('.status-cell')),stats:r(e.querySelector('.v2-row-stats')),actions:r(e.querySelector('.row-controls'))}}""")
       reports.append(dict(mode=mode,theme=theme,lang=lang,width=w,view='downloads',geometry=g))
       p.screenshot(path=str(OUT/f'{mode}-{theme}-{lang}-{w}-downloads.png'))
       if ASSERT:
        coords=[g[key] for key in ('file','state','stats','actions')]
        assert all(g['row'][0]<=box[0]<box[2]<=g['row'][2] for box in coords),g
        # The adjacent state and transfer stats are separate stable tracks.
        assert (g['file'][2]<=g['state'][0]<=g['stats'][0] if lang=='en' else g['file'][0]>=g['state'][2]>=g['stats'][2]),g
    p.evaluate("window.ywdSetLanguage('en');document.documentElement.dataset.theme='classic'")
   p.set_viewport_size({'width':1440,'height':900})
   p.locator('#open-named-queues').click();p.locator('.queue-overview-card-open').first.click()
   for theme in ['classic','light']:
    p.evaluate("(t)=>document.documentElement.dataset.theme=t",theme)
    for lang in ['en','fa']:
     p.evaluate('l=>window.ywdSetLanguage(l)',lang)
     p.set_viewport_size({'width':1440,'height':900})
     # The wide layout shows both files and schedule. Preserve real names and values.
     expect(p.locator('#queue-files-panel')).to_be_visible();expect(p.locator('#queue-schedule-panel')).to_be_visible()
     p.wait_for_timeout(180)
     g=p.evaluate(GEOM);reports.append(dict(mode=mode,theme=theme,lang=lang,width=1440,view='queue',geometry=g))
     p.screenshot(path=str(OUT/f'{mode}-{theme}-{lang}-1440-queue.png'))
     if ASSERT:
      assert abs((g['glyph'][1]+g['glyph'][3]-g['identity'][1]-g['identity'][3])/2)<4,g
      assert abs(g['prefix'][2]-g['tail'][0])<2,g
      assert g['longTail'][2]<=g['long'][2]+1 and g['tailText']=='.part09.rar',g
      assert all(d['rect'][0]<=d['text'][0]<=d['text'][2]<=d['rect'][2]+1 and d['rect'][1]<=d['text'][1]<=d['text'][3]<=d['rect'][3]+1 for d in g['days']),g
      assert sum(d['selected'] for d in g['days'])==1 and g['days'][5]['selected'],g
      assert abs(g['start'][0]-g['end'][0])<2 and abs(g['start'][4]-g['end'][4])<2,g
     p.set_viewport_size({'width':800,'height':560})
     if p.locator('#queue-tab-schedule').is_visible():p.locator('#queue-tab-schedule').click()
     expect(p.locator('#queue-schedule-panel')).to_be_visible();p.wait_for_timeout(180)
     p.screenshot(path=str(OUT/f'{mode}-{theme}-{lang}-800-queue-schedule.png'))
     if ASSERT:
      day=[p.locator('.scheduler-weekdays label').nth(i).bounding_box() for i in range(7)]
      assert all(x['width']>=30 and x['height']>=28 for x in day),day
     if p.locator('#queue-tab-files').is_visible():p.locator('#queue-tab-files').click()
     expect(p.locator('#queue-files-panel')).to_be_visible();p.wait_for_timeout(100)
     p.screenshot(path=str(OUT/f'{mode}-{theme}-{lang}-800-queue-files.png'))
   p.close()
  b.close()
(OUT/'report.json').write_text(json.dumps(reports,indent=2,ensure_ascii=False))
print('PASS' if ASSERT else 'BASELINE',len(reports),'matched geometry cases')
