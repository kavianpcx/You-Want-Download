"""Next Generation: both real frontend entries with deterministic native bridge.

This is a renderer test, not packaged Windows or native-DPI verification.
Set YWD_NEXT_SCREENSHOTS to capture unretouched renderer evidence.
"""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler

ROOT = Path(os.environ.get('YWD_NEXT_TEST_ROOT', Path(__file__).resolve().parents[1]))
CAPTURE = os.getenv('YWD_NEXT_SCREENSHOTS')
BASELINE = os.getenv('YWD_NEXT_BASELINE') == '1'
THEMES = ('classic', 'cinema', 'light', 'cute', 'matrix', 'black')
SIZES = ((800,560), (1000,660), (1024,690), (1024,768), (1280,720), (1440,900), (1920,1080))
SEED = '''
fixture.jobs=[
{id:'job0',fileName:'Distribution build.zip',url:'https://downloads.example.net/build.zip',status:'downloading',total:24000000,downloaded:12300000,speed:10100000,connections:4},
{id:'job1',fileName:'A deliberately long filename with Persian نمونه and English text.mp4',url:'https://downloads.example.net/movie.mp4',status:'paused',total:56000000,downloaded:20000000},
{id:'job2',fileName:'Reference notes.pdf',url:'https://docs.example.net/notes.pdf',status:'completed',total:4100000,downloaded:4100000},
{id:'job3',fileName:'Daily exports.zip',url:'https://docs.example.net/export.zip',status:'queued',queueHeld:true,total:8000000},
{id:'job4',fileName:'Test renders.mov',url:'https://downloads.example.net/test.mov',status:'error',error:'Fixture connection interrupted',total:48000000,downloaded:35000000},
{id:'job5',fileName:'Update checklist.txt',url:'https://docs.example.net/checklist.txt',status:'completed',total:1000000,downloaded:1000000}];
'''

def verify_geometry(page, mode, size, lang, theme):
    row_height = (64 if mode == 'v2' else 48) if BASELINE else (58 if mode == 'v2' else 42)
    observed = page.evaluate('''() => {
      const list=document.querySelector('#download-list');
      const row=Array.from(list.querySelectorAll('.download-row')).find(e=>e.dataset.id==='job0');
      const box = e => {const r=e.getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,height:r.height}};
      const bounds = box(row), file=box(row.querySelector('.file-cell')), progress=box(row.querySelector('.bar-track')),
       compact=node=>node&&node.getClientRects().length?box(node):null,compactProgress=compact(row.querySelector('.original-compact-transfer')),
       status=box(row.querySelector('.status-cell')), actions=box(row.querySelector('.row-controls'));
      return {bounds,file,progress,compactProgress,status,actions,scrollWidth:list.scrollWidth,clientWidth:list.clientWidth,
       outside:document.documentElement.scrollWidth>innerWidth+1,
       overlap: [file,progress,status,actions].some((a,i,all)=>all.slice(i+1).some(b=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>1 && Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1)),
       text: getComputedStyle(row.querySelector('.file-text strong')).fontSize,
       nav:document.querySelector('.rail').getBoundingClientRect().width,
       top:box(document.querySelector('.window-chrome')),
       list:box(list)};
    }''')
    assert observed['bounds']['height'] == row_height, (mode, size, lang, theme, observed)
    assert not observed['outside'] and observed['scrollWidth']<=observed['clientWidth']+1, (mode,size,lang,theme,observed)
    assert not observed['overlap'], (mode,size,lang,theme,observed)
    for key in ('file','progress','status','actions'):
        a, b = observed[key], observed['bounds']
        if key=='progress' and a['height']==0 and mode=='original':
            # P11 compact table merges the active percentage/speed into the status
            # cell. Assert that alternate real indicator is visible and contained.
            metric=observed['compactProgress'];cell=observed['status']
            assert metric and metric['height']>0 and metric['left']>=cell['left']-1 and metric['right']<=cell['right']+1, observed
            assert metric['top']>=cell['top']-1 and metric['bottom']<=cell['bottom']+1
        else:
            assert a['top']>=b['top']-1 and a['bottom']<=b['bottom']+1, (key,mode,size,lang,theme,observed)
    if not BASELINE and mode=='v2' and size[0]>=1280:
        assert observed['nav']==220 and observed['top']['height']==48, observed
    return observed

with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        for mode in ('original','v2'):
            page=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
            page.add_init_script(BRIDGE+SEED+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{mode}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
            page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
            expect(page.locator('#download-list [data-id="job0"]')).to_be_visible()
            if not BASELINE:
                expect(page.locator('#download-list [data-id="job3"] .status-cell')).to_contain_text('Ready to start')
            for theme in THEMES:
                page.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
                for lang in ('en','fa'):
                    page.evaluate('(lang)=>window.ywdSetLanguage(lang)',lang)
                    for w,h in SIZES:
                        page.set_viewport_size({'width':w,'height':h})
                        verify_geometry(page,mode,(w,h),lang,theme)
                        if CAPTURE and lang=='en' and (w,h) in ((800,560),(1440,900)):
                            p=Path(CAPTURE)/mode/theme/f'{w}x{h}.png';p.parent.mkdir(parents=True,exist_ok=True)
                            page.screenshot(path=p)
            # Transfer speed is in the permanent status bar, no competing hero.
            page.evaluate("document.documentElement.dataset.theme='classic';window.ywdSetLanguage('en')")
            page.set_viewport_size({'width':1440,'height':900})
            if mode=='v2':
                expect(page.locator('.v2-transfer-hero')).to_be_hidden()
                expect(page.locator('#new-download')).to_be_visible()
                expect(page.locator('.v2-global-speed')).to_be_visible();expect(page.locator('.v2-global-speed')).to_contain_text('MB/s')
                if CAPTURE:page.screenshot(path=Path(CAPTURE)/mode/'classic'/'live-activity.png')
            page.evaluate("window.activeFixture=fixture.jobs.map(j=>({...j}));fixture.jobs[0].status='paused';fixture.jobs[0].speed=0;fixture.emit()")
            if mode=='v2':
                expect(page.locator('.v2-transfer-hero')).to_be_hidden()
                expect(page.locator('#new-download')).to_be_visible()
                expect(page.locator('.v2-global-speed')).to_be_visible();expect(page.locator('.v2-global-speed')).to_contain_text('0 B/s')
            if CAPTURE:
                page.screenshot(path=Path(CAPTURE)/mode/'classic'/'idle.png')
            page.evaluate('fixture.jobs=window.activeFixture;fixture.emit()')
            # Virtual list offsets equal actual DOM layout. Scrolling and a transfer
            # sample preserve DOM identity at that scroll position.
            page.evaluate("document.documentElement.dataset.theme='classic';window.ywdSetLanguage('en')")
            page.set_viewport_size({'width':1440,'height':900})
            row_height = (64 if mode == 'v2' else 48) if BASELINE else (58 if mode == 'v2' else 42)
            page.evaluate('''()=>{for(let i=6;i<240;i++)fixture.jobs.push({id:'job'+i,fileName:'File '+i+'.bin',url:'https://fixture.example/'+i,status:'downloading',downloaded:15,total:100,speed:1000});fixture.emit()}''')
            expect(page.locator('#download-list')).to_have_class('download-list is-windowed')
            page.evaluate('(h)=>document.querySelector("#download-list").scrollTop=h*100',row_height)
            expect(page.locator('#download-list .download-row[data-list-index="100"]')).to_have_count(1)
            assert page.evaluate('''h=>{
                const list=document.querySelector('#download-list'),rows=[...list.querySelectorAll('.download-row')];
                const first=+rows[0].dataset.listIndex, last=+rows.at(-1).dataset.listIndex;
                const spacer=list.firstElementChild, end=list.lastElementChild;
                const consistent=rows.every(r=>r.offsetHeight===h) && spacer.offsetHeight===h*first && end.offsetHeight===h*(239-last) && Math.abs(list.scrollHeight-240*h)<=1;
                const focused=rows[8], top=list.scrollTop, identity=focused.dataset.id;fixture.jobs.find(j=>j.id===identity).downloaded+=10;fixture.emit();
                return consistent && top===list.scrollTop && focused===list.querySelector(`[data-id="${identity}"]`);
            }''',row_height), mode
            page.close()
        browser.close()
    print('PASS: 168 mode/theme/language/viewport geometry combinations, active progress bounds, 240-row virtual offsets and stable live update for both modes')
