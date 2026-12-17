"""Actual installed MV3 extension in Chrome, with an isolated native-message receiver.

The Linux fixture verifies the real browser service worker/native-message wire.
It does not launch the Windows Wails process; native UI/continuity is separate.
"""
from functools import partial
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
from threading import Thread
import time

from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parents[1]
HOST = '[data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm="selection"]'
CHROME = os.environ.get('YWD_TOOLBAR_CHROME')
OUT = Path(os.environ.get('YWD_TOOLBAR_OUT', '/tmp/ywd-toolbar-evidence'))
EXTENSION = 'bbgoclldighafaailfbnaobahnoagabm'
ORIGIN = 'https://files.example.org'


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        count = self.path.lstrip('/').split('-')[0]
        if count and not count.isdecimal():
            self.send_error(404)
            return
        n = int(count or '1')
        dark = '-dark' in self.path
        rtl = '-rtl' in self.path
        mixed = '-mixed' in self.path
        relative = '-relative' in self.path
        large = '-stress' in self.path
        dirs = ' dir="rtl"' if rtl else ''
        names = [f'Transfer.Dataset.2026.part{i+1:03d}.rar' for i in range(n)]
        names[:3] = (['گزارشِ نمونه ۱۴۰۵.rar', 'الملفّ النهائي.rar', 'Documentation-is-a-very-long-filename-for-the-browser-toolbar-audit-final-copy.rar'] if rtl else names[:3])[:n]
        file_rows = [f'<div class="row"><a href="{escape(("/download/" if relative else ORIGIN+"/download/")+name)}">{escape(name)}</a></div>' for name in names]
        if mixed:
            file_rows += ['<div class="row"><a href="/download/'+escape(names[0])+'#duplicate">Mirror label for first file</a></div>',
                          '<div class="row"><a href="/docs/install">Installation instructions</a></div>',
                          '<div class="row"><a href="http://127.0.0.1/private.zip">Private file</a></div>',
                          '<div class="row"><a href="/fetch?id=opaque" download="package.zip">Verified by download attribute</a></div>']
        filler = '<p>Unrelated website content</p>' * (8500 if large else 0)
        body = f"""<!doctype html><html{dirs}><meta charset="utf-8"><base href="{ORIGIN}/">
        <style>
          body{{margin:44px;background:{'#0e1016' if dark else '#eff2f8'};color:{'#f4f6fb' if dark else '#17213c'};font:16px/1.5 system-ui}}
          article{{background:{'#181d29' if dark else '#ffffff'};border-radius:16px;padding:24px;margin-top:18px}}
          h1{{margin:0;font:650 30px/1.2 system-ui}} h2{{margin:0 0 16px;font:550 18px system-ui}}
          small{{letter-spacing:.13em;color:{'#9eabbd' if dark else '#596684'}}}
          .row{{padding:8px 0}} .row a{{color:{'#b1c8ff' if dark else '#244a9d'}}}
          mark{{color:inherit;background:transparent}}
          button{{font:inherit}}
          #outside{{padding:9px 16px}}
          #first-focus{{position:absolute;left:45px;top:7px}}
          #fixture-list{{margin-top:8px}}
          span[data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm] {{ background:orange!important;font:80px fantasy!important; }}
        </style>
        <a id="first-focus" href="#audit">Browser QA fixture</a>
        <small>CONTROLLED TEST PAGE</small><h1>Transfer archive</h1>
        <article><h2>Files ready to review</h2><div id="fixture-list">{''.join(file_rows)}</div></article>
        <button id="outside" onclick="this.dataset.pressed='yes'">Ordinary page button</button>{filler}</html>"""
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *_):
        pass


def wait_for(predicate, timeout=5):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        result = predicate()
        if result:
            return result
        time.sleep(.025)
    raise AssertionError('Condition not met within fixture timeout')


def install_fixture_native_host(temp):
    """Use only the browser's real dispatch; preserve extension manifest/permissions."""
    manifest = {
        'name': 'com.you_want_download.browser',
        'description': 'Isolated YWD QA Native Messaging receiver',
        'type': 'stdio',
        'allowed_origins': ['chrome-extension://'+EXTENSION+'/'],
    }
    app = temp / 'native-fixture'
    app.write_text('''#!/usr/bin/env python3
from pathlib import Path
import json, os, struct, sys, time
directory=Path(os.environ['YWD_NATIVE_FIXTURE'])
header=sys.stdin.buffer.read(4)
if not header: sys.exit(1)
size=struct.unpack('<I',header)[0]
if not 0<size<=512*1024: sys.exit(1)
message=json.loads(sys.stdin.buffer.read(size))
with (directory/'requests.ndjson').open('a') as log: log.write(json.dumps(message)+'\\n')
time.sleep(1.35) # QA protocol only, long enough to inspect actual pending feedback.
if (directory/'mode').read_text()!='ready': sys.exit(1)
data=b'{"ok":true}'
sys.stdout.buffer.write(struct.pack('<I',len(data))+data)
sys.stdout.buffer.flush()
''')
    app.chmod(0o700)
    manifest['path'] = str(app)
    # Chromium resolves DIR_USER_NATIVE_MESSAGING under DIR_USER_DATA,
    # including when launch_persistent_context supplies a custom profile root.
    # No system or ordinary browser profile configuration is touched.
    folder=temp/'browser'/'NativeMessagingHosts'
    folder.mkdir(parents=True)
    (folder/(manifest['name']+'.json')).write_text(json.dumps(manifest))
    (temp/'mode').write_text('ready')


def scan(page, selector='#fixture-list', start=None, end=None):
    """Use a trusted Shift+Arrow event, preserving an explicit test Range."""
    page.evaluate("""({selector,start,end})=>{
        const el=document.querySelector(selector);
        const r=document.createRange(), s=getSelection();
        r.selectNodeContents(el);
        if(start!==null){r.setStart(el.firstChild,start);r.setEnd(el.firstChild,end);}
        s.removeAllRanges();s.addRange(r);
        const freeze=e=>{if(e.shiftKey && e.key==='ArrowRight'){e.preventDefault();document.removeEventListener('keydown',freeze,true);}};
        document.addEventListener('keydown',freeze,true);
    }""", {'selector':selector,'start':start,'end':end})
    page.keyboard.press('Shift+ArrowRight')


def toolbar(session, statement, arg=None):
    root = session.send('DOM.getDocument', {'depth':1})['root']['nodeId']
    host = session.send('DOM.querySelector', {'nodeId':root,'selector':HOST})['nodeId']
    detail = session.send('DOM.describeNode', {'nodeId':host,'pierce':True})['node']
    shadow = detail['shadowRoots'][0]['backendNodeId']
    ref = session.send('DOM.resolveNode', {'backendNodeId':shadow})['object']['objectId']
    result = session.send('Runtime.callFunctionOn', {'objectId':ref,'functionDeclaration':statement,'returnByValue':True,
                                                      'arguments':[{'value':arg}]})
    assert 'exceptionDetails' not in result, result
    return result['result'].get('value')


def diagnostics(cdp):
    return toolbar(cdp, """function(){
      const bar=this.querySelector('.ywd'), ctl=bar.querySelector('.action');
      return {state:bar.dataset.state,count:bar.querySelector('.count').textContent,label:ctl.getAttribute('aria-label'),
              status:bar.querySelector('.status').textContent,flow:bar.dir,focused:this.activeElement?.className,
              color:getComputedStyle(bar).backgroundColor, countFont:getComputedStyle(bar.querySelector('.count')).fontVariantNumeric};
    }""")


def hit(page, cdp, selector):
    box = toolbar(cdp, 'function(selector){return this.querySelector(selector).getBoundingClientRect().toJSON()}', selector)
    page.mouse.click(box['x']+box['width']/2,box['y']+box['height']/2)


def main(port):
    if not CHROME:
        raise SystemExit('Set YWD_TOOLBAR_CHROME to full Chrome for Testing/Chromium, not the legacy headless shell')
    OUT.mkdir(parents=True, exist_ok=True)
    evidence = {}
    with tempfile.TemporaryDirectory(prefix='ywd-extension-fixture-') as name, sync_playwright() as pw:
        temp = Path(name)
        install_fixture_native_host(temp)
        logs = lambda: [json.loads(row) for row in (temp/'requests.ndjson').read_text().splitlines()] if (temp/'requests.ndjson').exists() else []
        env = dict(os.environ, HOME=str(temp), XDG_CONFIG_HOME=str(temp / '.config'), YWD_NATIVE_FIXTURE=str(temp))
        extension = BASE / 'browser-extension'
        content_script_only=os.environ.get('YWD_TOOLBAR_CONTENT_SCRIPT_ONLY')=='1'
        recording=({'record_video_dir':str(OUT/'recordings'),'record_video_size':{'width':1000,'height':650}}
                   if os.environ.get('YWD_TOOLBAR_RECORD') else {})
        if content_script_only:
            # Fallback covers only content script logic, not the installed-extension
            # lifecycle. Its screenshots and measurements must remain labeled.
            browser=pw.chromium.launch(executable_path=CHROME,headless=True,env=env,args=['--no-sandbox'])
            context=browser.new_context(viewport={'width':1000,'height':650},**recording)
            def receive_fixture(_source,message):
                with (temp/'requests.ndjson').open('a') as log:
                    log.write(json.dumps({'links':message['links']})+'\n')
                # Delay is scheduled by the browser fixture without blocking Playwright.
                return {'ok':(temp/'mode').read_text()=='ready'}
            context.expose_binding('__qaNativeFixture',receive_fixture)
            context.add_init_script("""
                window.chrome={runtime:{sendMessage:async message=>{await new Promise(resolve=>setTimeout(resolve,650));return window.__qaNativeFixture(message);}},storage:{
                  local:{get:async()=>({})},onChanged:{addListener:fn=>{window.qaPopupPreference=fn},removeListener:()=>{}}}};
            """+ "document.addEventListener('DOMContentLoaded',()=>{"+(extension/'selection-button.js').read_text()+"});")
            page=context.new_page()
        else:
            context = pw.chromium.launch_persistent_context(str(temp/'browser'), executable_path=CHROME,
                headless=True, env=env, ignore_default_args=['--disable-extensions'],
                args=['--no-sandbox','--disable-dev-shm-usage',f'--disable-extensions-except={extension}',f'--load-extension={extension}'],
                viewport={'width':1000,'height':650},**recording)
            worker = context.service_workers[0] if context.service_workers else context.wait_for_event('serviceworker', timeout=12000)
            assert worker.url.startswith('chrome-extension://'+EXTENSION+'/'),worker.url
            page=context.pages[0]
        cdp = context.new_cdp_session(page)
        errors = []
        page.on('pageerror',lambda event: errors.append(str(event)))
        root_url = f'http://127.0.0.1:{port}'
        overlay = page.locator(HOST)

        def open_fixture(route):
            page.goto(root_url + route)
            page.wait_for_selector('[data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm-controller="on"]', state='attached')

        def select_count(expected, selector='#fixture-list', start=None, end=None):
            begin = time.perf_counter()
            scan(page, selector,start,end)
            overlay.wait_for(state='visible')
            value = wait_for(lambda: (d if (d:=diagnostics(cdp))['count']==('200+' if expected>200 else str(expected)) and d['state']==('limited' if expected>200 else 'ready') else None))
            evidence.setdefault('selection_round_trip_ms',[]).append({'links': expected,'elapsed_ms':round((time.perf_counter()-begin)*1000,1)})
            assert value['color']=='rgb(22, 24, 30)' and value['countFont']=='tabular-nums'
            return value

        open_fixture('/1')
        # Mouse-down directly on an anchor initiates native link dragging in
        # Chromium. Use an exact partial Range plus a trusted selection chord.
        select_count(1,'.row a',2,14)
        assert not logs()
        page.screenshot(path=OUT/'01-toolbar-light-partial-selection.png')
        base_geometry=page.locator('article').bounding_box()
        cdp.send('Emulation.setPageScaleFactor',{'pageScaleFactor':1.4})
        page.wait_for_timeout(120)
        view=page.evaluate('({x:visualViewport.offsetLeft,y:visualViewport.offsetTop,w:visualViewport.width,h:visualViewport.height})')
        moved=overlay.bounding_box()
        assert moved['x']>=view['x'] and moved['x']+moved['width']<=view['x']+view['w']+.5
        assert moved['y']>=view['y'] and moved['y']+moved['height']<=view['y']+view['h']+.5
        cdp.send('Emulation.setPageScaleFactor',{'pageScaleFactor':1})
        assert page.locator('article').bounding_box()==base_geometry
        hit(page,cdp,'.dismiss');overlay.wait_for(state='hidden')
        scan(page,'.row a',4,13)
        assert not overlay.is_visible(), 'dismissed selection reappeared without a reset'

        open_fixture('/3-dark')
        select_count(3)
        page.screenshot(path=OUT/'02-toolbar-dark-three-links.png')
        grip=toolbar(cdp,"function(){return this.querySelector('.grip').getBoundingClientRect().toJSON()}")
        before_text=page.evaluate("getSelection().toString()")
        page.mouse.move(grip['x']+13,grip['y']+15);page.mouse.down()
        page.mouse.move(998,648,steps=14);page.mouse.up()
        page.wait_for_timeout(80)
        drag=overlay.bounding_box()
        assert drag['x']+drag['width']<=1000 and drag['y']+drag['height']<=650
        assert drag['x']>750 and drag['y']>520
        assert page.evaluate("getSelection().toString()")==before_text
        assert not logs()
        page.screenshot(path=OUT/'03-toolbar-dragged-edge.png')
        page.keyboard.press('Tab')
        for _ in range(10):
            if diagnostics(cdp).get('focused')=='grip':
                break
            page.keyboard.press('Tab')
        assert diagnostics(cdp)['focused']=='grip','Tab cannot reach drag handle'
        page.keyboard.press('ArrowUp')
        assert overlay.bounding_box()['y']<=drag['y']-11
        page.set_viewport_size({'width':650,'height':500})
        wait_for(lambda: (clipped:=overlay.bounding_box()) and clipped['x']+clipped['width']<=650 and clipped['y']+clipped['height']<=500)
        page.set_viewport_size({'width':1000,'height':650})
        page.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
        hit(page,cdp,'.count')
        try:
            wait_for(lambda: len(logs())==1)
            assert diagnostics(cdp)['state']=='opening', diagnostics(cdp)
            page.screenshot(path=OUT/'04-toolbar-opening-native.png')
        except AssertionError:
            (OUT/'browser-toolbar-handoff-diagnostic.json').write_text(json.dumps({
                'state':diagnostics(cdp),'protocol_request_lengths':[len(v['links']) for v in logs()],
                'visible':overlay.is_visible(),'browser':cdp.send('Browser.getVersion')
            },indent=2))
            raise
        hit(page,cdp,'.count');hit(page,cdp,'.count')
        overlay.wait_for(state='hidden',timeout=8000)
        assert len(logs())==1 and len(logs()[0]['links'])==3,logs()
        assert len(context.pages)==1, 'Extension opened another browser tab'

        open_fixture('/13-rtl-relative-dark')
        rtl=select_count(13)
        assert rtl['flow']=='rtl'
        page.screenshot(path=OUT/'05-toolbar-rtl-archive.png')
        hit(page,cdp,'.brand')
        overlay.wait_for(state='hidden')
        assert len(logs())==2 and len(logs()[-1]['links'])==13
        assert logs()[-1]['links'][0].startswith(ORIGIN+'/download/') and '%' in logs()[-1]['links'][0]
        open_fixture('/3-mixed-relative')
        select_count(4)
        hit(page,cdp,'.brand')
        overlay.wait_for(state='hidden')
        assert len(logs())==3 and len(logs()[-1]['links'])==4
        queued=logs()[-1]['links']
        assert queued[-1]==ORIGIN+'/fetch?id=opaque' and all('/docs/' not in link for link in queued)
        page.locator('#outside').click()
        assert page.locator('#outside').get_attribute('data-pressed')=='yes'
        page.evaluate("""() => {let a=document.createElement('a');a.textContent='Inserted dynamically';a.href='/download/new.zip';a.id='new-file';document.querySelector('#fixture-list').append(a);}""")
        select_count(1,'#new-file',2,10)

        for count in (180,200,201):
            open_fixture(f'/{count}-dark'+('-stress' if count==200 else ''))
            select_count(count)
            page.screenshot(path=OUT/f'06-toolbar-{count}-links.png')
            if count==200:
                page.evaluate('scrollTo(0,200)')
                overlay.wait_for(state='visible')
                page.evaluate('scrollTo(0,0)')
                overlay.wait_for(state='visible')
                page.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
            before_count=len(logs())
            hit(page,cdp,'.action')
            if count==201:
                assert diagnostics(cdp)['state']=='limited' and len(logs())==before_count
            else:
                overlay.wait_for(state='hidden')
                assert len(logs())==before_count+1 and len(logs()[-1]['links'])==count

        (temp/'mode').write_text('unavailable')
        open_fixture('/3')
        select_count(3); hit(page,cdp,'.brand')
        wait_for(lambda:diagnostics(cdp)['state']=='error')
        assert 'Open You Want Download' in diagnostics(cdp)['status'] and len(context.pages)==1
        page.screenshot(path=OUT/'07-toolbar-unavailable-retry.png')
        assert len(logs())==6
        (temp/'mode').write_text('ready')
        hit(page,cdp,'.action');overlay.wait_for(state='hidden')
        assert len(logs())==7
        if content_script_only:
            page.evaluate("qaPopupPreference({'ywd-selection-popup':{newValue:false}},'local')")
        else:
            worker.evaluate("chrome.storage.local.set({'ywd-selection-popup': false})")
        page.wait_for_selector('[data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm-controller="off"]', state='attached')
        scan(page)
        assert not overlay.is_visible()
        assert not errors,errors
        evidence.update(mode='content-script-only, mocked native reply' if content_script_only else 'installed extension, actual browser native-message wire',browser=cdp.send('Browser.getVersion'),native_fixture_messages=[len(x['links']) for x in logs()],checks=[
            'MV3 extension and service worker installed on real Chrome','one partial selection and three links','13-part RTL with long filenames, Arabic and Persian plus relative URL resolution',
            '180/200 exact counts and native protocol payloads, larger selections display 200+ and do not send','duplicate fragments and ordinary links excluded, explicit download accepted','dynamic addition', 'scroll and page-scale zoom',
            'mouse drag and edge clamp with no import, keyboard focus and movement','single confirmed native-message request despite repeat clicks',
            'browser-integration unavailability with explicit Retry','default enabled, disable respected','page layout and unrelated buttons unchanged'],
            limitations=['Native receiver in this Linux QA is a controlled protocol fixture, not Wails; verify actual Windows continuation separately.',
                         'Page-scale zoom exercises visualViewport; browser settings UI zoom is separate.', 'Chrome tested in this run; Edge needs its own executable.',
                         'Round trips include Playwright and browser dispatch, not isolated script CPU benchmarks.'])
        if content_script_only:
            evidence['checks'][0]='Actual content script in Chromium with mock extension APIs, not installed'
            evidence['checks'][8]='Single fixture bridge acknowledgement despite repeat clicks; browser native messaging not exercised'
            evidence['limitations'].append('Restricted environment: extension APIs were simulated instead of installing in the browser.')
        context.close()
    (OUT/'browser-toolbar-installed-report.json').write_text(json.dumps(evidence,indent=2))
    print('PASS: '+evidence['mode']+', 1/3/13/180/200 selected, 201 cap, repeated-click gate, RTL and real browser gestures')


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),partial(Fixture)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        main(server.server_port)
