"""Renderer fixture: P11 shell controls/locale/group state, not packaged application."""
from functools import partial
from pathlib import Path
from http.server import ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
import os,json
BASE=Path(os.environ.get("YWD_SHELL_BASE",Path(__file__).resolve().parents[1]))
OUT=Path(os.environ.get("YWD_SHELL_OUT",BASE/"p11-shell-evidence"));OUT.mkdir(parents=True,exist_ok=True)
ASSERT=os.environ.get("YWD_SHELL_BASELINE")!="1"
SEED=r"""
fixture.jobs=[
{ id:'compact-fixture-1',fileName:'Distribution build with a very long descriptive filename.part01.zip',status:'queued',queueHeld:true,queueId:'fixture-q',total:4096,downloaded:0,speed:0,url:'https://files.example/a.zip'},
{ id:'compact-fixture-2',fileName:'Media resources with a distinguishing suffix.7z',status:'queued',queueHeld:true,queueId:'fixture-q',total:4096,downloaded:0,speed:0,url:'https://files.example/b.zip'},
{ id:'compact-fixture-3',fileName:'Reference notes.pdf',status:'queued',queueHeld:true,queueId:'fixture-q',total:4096,downloaded:0,speed:0,url:'https://files.example/c.pdf'},
{ id:'compact-fixture-4',fileName:'Test renders.mov',status:'queued',queueHeld:true,queueId:'fixture-q',total:4096,downloaded:0,speed:0,url:'https://files.example/d.mov'},
{ id:'compact-fixture-5',fileName:'Update checklist.txt',status:'queued',queueHeld:true,queueId:'fixture-q',total:4096,downloaded:0,speed:0,url:'https://files.example/e.txt'},
];
const common={publicMedia:true,mediaGroupId:'0123456789abcdef0123456789abcdef',mediaGroupName:'Test playlist',mediaGroupTotal:2,directory:'/downloads'};
fixture.jobs.push({...common,id:'track-2',fileName:'Test track 2.mp4',url:'https://fixture.example/first',mediaGroupIndex:2,status:'completed',total:100,downloaded:100,speed:0},{...common,id:'track-7',fileName:'Test track 7.webm',url:'https://fixture.example/last',mediaGroupIndex:7,status:'completed',total:300,downloaded:300,speed:0});
"""
GEOMETRY="""() => {
const rect=e=>{let r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom,r.width,r.height]};
const row=document.querySelector('[data-id=compact-fixture-1]'),name=row.querySelector('.file-text strong'),suffix=name.querySelector('.multipart-suffix'),status=row.querySelector('.status-cell'),more=row.querySelector('.row-more'),group=document.querySelector('.media-group-row'),progress=group.querySelector('.media-group-progress'),speed=document.querySelector('.v2-global-speed')||document.getElementById('global-speed');
return {row:rect(row),name:rect(name),suffix:suffix?rect(suffix):null,status:rect(status),more:rect(more),statusBar:(document.documentElement.dataset.interfaceDesign==='v2'?document.querySelector('.v2-global-counts'):document.getElementById('summary')).innerText,groupSummary:group.querySelector('.media-group-meta').innerText,groupStatus:group.querySelector('.media-group-state').innerText,groupProgressVisible:progress.getClientRects().length>0,groupPercentVisible:group.querySelector('.media-group-percent').getClientRects().length>0&&group.querySelector('.media-group-percent').innerText!=='',numericDir:getComputedStyle(speed).direction,viewport:[innerWidth,innerHeight],pauseDisabled:document.querySelector('[data-command=pause-all]').disabled,resumeDisabled:document.querySelector('[data-command=resume-all]').disabled}; }"""
reports=[]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for mode in ('original','v2'):
   p=b.new_page(viewport={'width':1440,'height':900})
   p.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+SEED+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{mode}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
   p.goto(f'http://127.0.0.1:{server.server_port}/?existing')
   expect(p.locator('.media-group-row')).to_be_visible(timeout=15000)
   for theme in ('classic','light'):
    p.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
    for lang in ('en','fa'):
     p.evaluate('lang=>window.ywdSetLanguage(lang)',lang)
     for width,height in ((800,560),(1010,660),(1440,900)):
      p.set_viewport_size({'width':width,'height':height});p.wait_for_timeout(250)
      g=p.evaluate(GEOMETRY);g.update(mode=mode,theme=theme,lang=lang)
      p.screenshot(path=str(OUT/f'{mode}-{theme}-{lang}-{width}x{height}.png'))
      reports.append(g)
      if ASSERT:
       assert g['row'][0]<=g['name'][0]<g['name'][2]<=g['row'][2] and g['row'][0]<=g['more'][0]<g['more'][2]<=g['row'][2],g
       assert not g['groupProgressVisible'] and not g['groupPercentVisible'],g
       assert g['pauseDisabled'] and g['resumeDisabled'],g
       if lang=='fa':assert not any(x in g['statusBar'].lower() for x in ('active','queued','waiting','paused','download')),g
       if mode=='original' and width==800:
        assert g['name'][4]>=180,g
        assert g['suffix'] and g['suffix'][2]<=g['name'][2]+1,g
   p.evaluate("window.ywdSetLanguage('en');document.documentElement.dataset.theme='classic'")
   if ASSERT:
    group=p.locator('.media-group-row')
    if mode=='v2':
     p.evaluate("window.beforeHistoryPhase=historyBoot.phase;setHistoryPhase('paging');renderList();window.ywdDesignV2UpdateShell()")
     expect(group.locator('.media-group-state')).to_have_text('History incomplete')
     expect(group.locator('.media-group-completion')).to_be_hidden()
     expect(p.locator('.v2-global-active')).to_have_text('History incomplete')
     p.evaluate("setHistoryPhase(window.beforeHistoryPhase);renderList();window.ywdDesignV2UpdateShell()")
     expect(group.locator('.media-group-state')).to_have_text('Completed')
    group.get_by_role('button',name='Media collection: Test playlist').click()
    expect(p.locator('.media-group-child')).to_have_count(2)
    p.evaluate("Object.assign(fixture.jobs.find(j=>j.id==='track-2'),{status:'downloading',downloaded:20,speed:30});fixture.emit()")
    expect(group.locator('.media-group-progress')).to_be_visible()
    expect(group.locator('.media-group-summary')).to_contain_text('1 active')
    assert group.get_by_role('button',name='Media collection: Test playlist').evaluate('e=>document.activeElement===e')
    p.evaluate("Object.assign(fixture.jobs.find(j=>j.id==='track-2'),{status:'error',speed:0});fixture.emit()")
    expect(group.locator('.media-group-progress')).to_be_hidden()
    expect(group.locator('.media-group-summary')).to_contain_text('1 failed')
    group.get_by_role('button',name='More actions for visible collection items').click()
    p.locator('#download-context').get_by_role('menuitem',name='Retry failed',exact=True).click()
    p.wait_for_function("fixture.calls.some(c=>c[0]==='resume')")
    assert p.evaluate("fixture.calls.filter(c=>c[0]==='resume').map(c=>c[1])")==['track-2']
    assert p.evaluate("fixture.jobs.find(j=>j.id==='track-7').status")== 'completed'
   p.close()
  b.close()
(OUT/'report.json').write_text(json.dumps(reports,indent=2,ensure_ascii=False))
print('PASS' if ASSERT else 'BASELINE',len(reports),'shell visual geometry fixtures',OUT)
