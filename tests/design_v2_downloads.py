"""Live webview DOM behavior for optional Design V2, with a local app bridge fixture."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import BRIDGE, QuietHandler

BASE=Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=BASE/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    url=f'http://127.0.0.1:{server.server_port}/?existing'
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1440,'height':900})
        page.add_init_script(BRIDGE)
        page.add_init_script("window.__ywdDesignV2Test=true")
        # For isolation run the existing controller and load only the optional download module.
        def route(r):
            response=r.fetch()
            if r.request.url.split('?')[0].endswith('/'):
                body=response.text().replace('</head>','<link rel="stylesheet" href="design-v2-downloads.css"></head>')
                r.fulfill(response=response,body=body)
            elif r.request.url.endswith('/app.js'):
                body=response.text()
                marker='async function startup(){'
                body=body.replace(marker,marker+"""
                   if(!window.ywdV2Downloads) {
                     document.documentElement.dataset.interfaceDesign='v2';
                     await new Promise((ok,no)=>{const s=document.createElement('script');
                       s.src='design-v2-downloads.js';s.onload=ok;s.onerror=no;document.head.append(s)});
                     window.dispatchEvent(new Event('ywd:design-v2'));
                   }
                """,1)
                r.fulfill(response=response,body=body)
            else:
                r.continue_()
        page.route('**/*',route)
        page.goto(url)
        expect(page.locator('.v2-transfer-hero')).to_be_hidden()
        pause_all=page.locator('.v2-transfer-actions').get_by_role('button',name='Pause all')
        resume_paused=page.locator('.v2-transfer-actions').get_by_role('button',name='Resume paused')
        backing_pause=page.locator('[data-command="pause-all"]')
        backing_resume=page.locator('[data-command="resume-all"]')
        page.evaluate('''() => {
          window.savedBulkFixture=fixture.jobs;
          fixture.jobs=[{id:'held-scheduled',fileName:'Held.zip',status:'held',queueHeld:true}];
          window.go.main.App.PauseAll=async()=>fixture.calls.push(['bulk-pause']);
          window.go.main.App.ResumeAll=async()=>fixture.calls.push(['bulk-resume']);
          fixture.emit();
        }''')
        for action in (pause_all,resume_paused,backing_pause,backing_resume):expect(action).to_be_disabled()
        page.evaluate('''() => {
          fixture.jobs.push({id:'paused-alone',fileName:'Paused.zip',status:'paused'},
                            {id:'held-queued',fileName:'Held queued.zip',status:'queued',queueHeld:true});
          fixture.emit();
        }''')
        expect(pause_all).to_be_disabled()
        expect(resume_paused).to_be_enabled()
        expect(backing_resume).to_be_enabled()
        resume_paused.click()
        page.wait_for_function("fixture.calls.some(c=>c[0]==='bulk-resume')")
        page.evaluate('''() => {
          fixture.jobs.push({id:'ready-alone',fileName:'Ready.zip',status:'queued'});
          fixture.emit();
        }''')
        expect(pause_all).to_be_enabled()
        expect(backing_pause).to_be_enabled()
        pause_all.click()
        page.wait_for_function("fixture.calls.some(c=>c[0]==='bulk-pause')")
        page.evaluate("fixture.jobs=window.savedBulkFixture;fixture.emit()")
        page.evaluate("""() => {
            for(let i=1;i<=3;i++)fixture.jobs.push({id:'linux-'+i,fileName:'Ubuntu Offline Image.part0'+i+'.rar',
                url:'https://fixture.example/series/image'+i,directory:'/downloads',status:'downloading',total:200000,downloaded:100000,speed:5000});
            for(let i=0;i<1000;i++)fixture.jobs.push({id:'more-'+i,fileName:'Basic item '+i+'.zip',url:'https://fixture.example/'+i,status:'queued'});
            fixture.emit();
        }""")
        pack=page.locator('.v2-package-row')
        expect(pack).to_have_count(1)
        expect(pack.locator('progress')).to_have_count(3)
        expect(page.locator('.v2-filter[data-filter="downloading"] .v2-filter-count')).to_have_text('4')
        # A speed update with the same four active transfers does not replace visible cards.
        page.evaluate('''()=>{
            window.qaMountedCard=document.querySelector('[data-id="group:linux-1"]');
            if(!window.qaMountedCard)throw Error('archive is not mounted');
            for(const item of fixture.jobs.filter(x=>x.id.startsWith('linux-'))){
                item.downloaded+=5000;item.speed+=1000;
            }
            fixture.emit();
        }''')
        page.wait_for_function("() => document.querySelector('[data-id=\"group:linux-1\"]').querySelector('progress').value===53")
        assert page.evaluate("window.qaMountedCard===document.querySelector('[data-id=\"group:linux-1\"]')")
        expect(page.locator('.v2-transfer-actions #new-download')).to_be_visible()
        assert page.locator('.v2-transfer-hero #new-download').count()==0
        assert page.locator('.v2-transfer-speed').inner_text() not in ('—', '0 B/s')
        page.locator('.v2-secondary-trigger').click()
        page.locator('.v2-sort-tools [data-value=name]').click()
        expect(page.locator('.v2-sort-tools button[data-direction="Ascending"]')).to_be_enabled()
        page.locator('.v2-sort-tools button[data-direction="Ascending"]').click()
        expect(page.locator('.v2-sort-tools button[data-direction="Descending"]')).to_be_enabled()
        page.locator('.v2-sort-tools [data-value=""]').click()
        page.locator('.v2-secondary-trigger').click()

        expect(page.locator('[data-id="linux-1"]')).to_have_count(0)
        pack.get_by_role('button',name='Ubuntu Offline Image',exact=True).click()
        expect(page.locator('[data-id="linux-1"]')).to_be_visible()
        assert page.locator('[data-id="linux-1"]').evaluate('el => el.offsetHeight')==40
        assert page.locator('[data-id="older"]').evaluate('el => el.offsetHeight')==58
        assert page.locator('#download-list .download-row').count()<90
        page.locator('[data-id="linux-1"]').click()
        expect(page.locator('#details')).to_be_visible()
        # Constant measured traffic stays flat, while a brief partial sample
        # never extrapolates fake graph history over the full chart.
        page.evaluate("""() => {
          window.qaCopyControl=document.querySelector('.v2-details-actions button');
          const item=fixture.jobs.find(j=>j.id==='linux-1');
          item.downloaded+=500;
          fixture.emit();
        }""")
        page.wait_for_timeout(1050) # The two measurements use the chart's real sample cadence.
        page.evaluate('fixture.emit()')
        page.wait_for_function(r"""() => {
          const path=document.querySelector('.v2-details-live .v2-chart-line');
          const points=(path?.getAttribute('d')||'').trim().match(/-?\d+(?:\.\d+)?,-?\d+(?:\.\d+)?/g)||[];
          return points.length>=2 && new Set(points.map(p=>p.split(',')[1])).size===1;
        }""")
        assert page.evaluate("window.qaCopyControl===document.querySelector('.v2-details-actions button')")
        # A single real terminal snapshot must make the overview idle, not rely on heartbeat events.
        page.evaluate("""() => {
            for(const job of fixture.jobs)if(job.status==="downloading"){job.status="completed";job.downloaded=job.total;job.speed=0;}
            fixture.emit();
        }""")
        expect(page.locator(".v2-transfer-speed")).to_have_text("0 B/s")
        expect(page.locator(".v2-hero-chart svg")).to_be_hidden()
        expect(page.locator(".v2-hero-chart .v2-chart-state")).to_have_text("Waiting for an active download")
        inspector_tabs=page.locator('.v2-details-tabs')
        for label in ('Details','Advanced','Parts'):
            selected=inspector_tabs.get_by_role('button',name=label)
            selected.click()
            expect(selected).to_have_attribute('aria-pressed','true')
            assert inspector_tabs.locator('[aria-pressed=true]').count()==1
            assert selected.evaluate("""el=>{
                const active=getComputedStyle(el);
                const inactive=getComputedStyle(el.parentElement.querySelector('[aria-pressed=false]'));
                return active.backgroundColor!==inactive.backgroundColor && active.boxShadow!=='none';
            }""")

        expect(page.locator('.v2-details-parts button')).to_have_count(3)
        page.locator('#close-details').click()
        page.locator('.v2-secondary-trigger').click()
        page.locator('.v2-filter[data-filter="error"]').click()
        expect(page.locator('[data-id="failed"]')).to_be_visible()
        page.locator('[data-id="failed"]').click()
        expect(page.get_by_role('button',name='Copy error details')).to_be_visible()
        for width in [800, 1024, 1280, 1440, 1920]:
            page.set_viewport_size({'width':width,'height':560 if width==800 else 900})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
            assert page.locator('#download-list').evaluate('el => el.scrollWidth <= el.clientWidth + 2'), width
            expect(page.locator('#details')).to_be_visible()
            geo=page.evaluate("""() => {
                const pane=document.querySelector('#downloads-screen');
                const table=pane.querySelector('.table-wrap');
                const list=pane.querySelector('#download-list');
                const details=pane.querySelector('#details');
                return {pane:pane.offsetWidth, table:table.offsetWidth, listHeight:list.clientHeight,
                    box:details.offsetWidth, position:getComputedStyle(details).position,
                    tableRight:table.getBoundingClientRect().right, panelLeft:details.getBoundingClientRect().left,
                    reserve:parseFloat(getComputedStyle(pane).paddingInlineEnd)};
            }""")
            assert geo['listHeight']>95, (width,geo)
            if width>=1280:
                assert geo['position']=='static' and 320<=geo['box']<=376, geo
                assert geo['tableRight']<=geo['panelLeft'] and geo['reserve']<=16, geo
                assert abs(geo['pane']-geo['table']-geo['box'])<30, geo
            else:
                assert geo['position']=='absolute', geo
                assert abs(geo['pane']-geo['table'])<30, geo
            if width>=1440:
                assert page.locator('.v2-transfer-actions').evaluate("el => new Set([...el.children].filter(c=>c.getClientRects().length).map(c=>c.offsetTop)).size === 1"),width
        page.locator('.v2-secondary-trigger').click()
        page.locator('.v2-filter[data-filter="all"]').click()
        files={
            'zip':'Capitalize.zip','rar':'Bundle.rar','7z':'Media.7z','part':'کتاب فارسی and English extra-long نام فایل .part۰۲.rar',
            'exe':'Setup.exe','iso':'Disk.iso','pdf':'Report.pdf','text':'Read Me.txt','image':'Photo.png',
            'video':'Preview.mkv','audio':'Chapter.flac','unknown':'Binary.xyz'
        }
        page.evaluate("""files=>{
            for(const [kind,fileName] of Object.entries(files)) fixture.jobs.unshift({
                id:'glyph-'+kind,fileName,url:'https://fixture.example/standalone/'+kind,status:'paused',total:1000,downloaded:147
            });
            fixture.emit();
        }""",files)
        for width in (800,1440):
            page.set_viewport_size({'width':width,'height':650 if width==800 else 900})
            for kind,name in files.items():
                card=page.locator(f'[data-id="glyph-{kind}"]')
                if not card.count():
                    page.locator('#download-list').evaluate('list=>{list.scrollTop=128;list.dispatchEvent(new Event("scroll"))}')
                expect(card.locator('.file-icon')).to_have_attribute('data-v2-file-glyph',kind)
                expect(card.locator('.file-icon use')).to_have_attribute('href',f'#i-v2-file-{kind}')
                expect(card.locator('.file-text strong')).to_have_text(name)
            card=page.locator('[data-id="glyph-part"]')
            expect(card.locator('.multipart-suffix')).to_contain_text('۰۲.rar')
            assert card.locator('.file-text').evaluate("""node=>{
                const name=node.querySelector('strong').getBoundingClientRect();
                const track=node.closest('.download-row').querySelector('.progress-wrapper').getBoundingClientRect();
                return name.bottom<=track.top+1 || name.right<=track.left;
            }""")
            expect(card.locator('.status-chip')).to_have_text('Paused')
            expect(card.locator('.progress-description')).to_contain_text('15%')
            assert page.locator('#download-list').evaluate('el => el.scrollWidth <= el.clientWidth + 2')
        reduced=browser.new_page(viewport={'width':1024,'height':800},reduced_motion='reduce')
        reduced.add_init_script(BRIDGE)
        reduced.route('**/*',route)
        reduced.goto(url)
        assert reduced.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
        expect(reduced.locator('.v2-transfer-hero')).to_be_hidden()
        assert reduced.locator('#download-list .download-row').count()>0
        reduced.close()
        screenshot=os.environ.get('YWD_DOWNLOADS_LAYOUT_CAPTURE')
        if screenshot:
            page.set_viewport_size({'width':1440,'height':900})
            page.locator('.v2-secondary-trigger').click()
            page.locator('.v2-filter[data-filter="all"]').click()
            page.locator('.v2-package-row button[aria-expanded]').evaluate("el => {if(el.getAttribute('aria-expanded')==='false')el.click();}")
            page.locator('[data-id="linux-1"]').click()
            page.screenshot(path=screenshot)
        page.evaluate("""() => {
          fixture.jobs=Array.from({length:13},(_,i)=>({id:'group-members-'+i,
            fileName:'Thirteen part archive.part'+String(i+1).padStart(2,'0')+'.rar',
            url:'https://fixture.example/thirteen/'+i, directory:'/downloads',status:i===0?'downloading':'paused',total:1000,downloaded:147,speed:i===0?300:0}));
          fixture.jobs.push({id:'unrelated',fileName:'Follow-on.iso',url:'https://fixture.example/follow.iso',status:'downloading',total:1000,downloaded:147,speed:30});
          fixture.emit();
        }""")
        page.locator('.v2-package-row button[aria-expanded]').click()
        expect(page.locator('.v2-package-row progress')).to_have_count(13)
        expect(page.locator('.v2-package-child:not(.v2-package-more)')).to_have_count(6)
        expect(page.locator('[data-id="unrelated"]')).to_be_visible()
        # Native review found a child progress rail over the metadata
        # baseline. Check the real DOM boxes, not only the virtualizer height.
        page.locator('[data-id="group-members-0"]').click()
        expect(page.locator('#details')).to_be_visible()
        for w,h in ((800,560),(1024,690),(1280,720),(1366,768),(1440,900),(1920,1080)):
            page.set_viewport_size(dict(width=w,height=h))
            for idx in (0,1):
                child=page.locator(f'[data-id="group-members-{idx}"]')
                bounds=child.evaluate('''r=>{
                    const box=n=>n.getBoundingClientRect();
                    const [row,name,meta,rail,stats,status]=[
                      r,r.querySelector('.file-text strong'),r.querySelector('.v2-file-context'),
                      r.querySelector('.bar-track'),r.querySelector('.v2-row-stats'),r.querySelector('.status-cell')
                    ].map(box);
                    return {height:row.height, rail:rail.height,
                      nameInRow:name.top>=row.top, metaInRow:meta.bottom<=row.bottom,
                      separate:Math.max(name.right,meta.right)<=rail.left,
                      metricColumn:rail.left>=stats.left && rail.right<=stats.right+1 &&
                        (rail.right<=status.left || rail.left>=status.right),
                      within:rail.bottom<=row.bottom && stats.bottom-6<=rail.top+1};
                }''')
                assert bounds['height']==40 and bounds['rail']==4 and all(
                    bounds[k] for k in ('nameInRow','metaInRow','separate','metricColumn','within')), (w,h,idx,bounds)
        page.locator('#close-details').click()
        more=page.get_by_role('button',name='Show 7 more parts')
        expect(more).to_have_attribute('aria-expanded','false')
        assert more.locator('xpath=../..').evaluate('el => el.offsetHeight')==40
        more.focus();more.press('Enter')
        expect(page.locator('.v2-package-child:not(.v2-package-more)')).to_have_count(13)
        expect(page.locator('[data-id="group-members-6"]')).to_be_focused()
        page.get_by_role('button',name='Show fewer parts').click()
        expect(more).to_be_focused()
        expect(page.locator('.v2-package-child:not(.v2-package-more)')).to_have_count(6)
        print('PASS: V2 multipart preview and keyboard disclosure, variable-size rows, dock/overlay, single-line actions and 800/1024/1280/1440/1920 widths.')
        browser.close()
