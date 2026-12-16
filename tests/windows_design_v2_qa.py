"""Isolated Windows QA: exact production webview, real Wails bindings and local files."""
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time
from urllib.request import build_opener, ProxyHandler
from playwright.sync_api import sync_playwright, expect

ARCHIVE = 'Debian workstation recovery'
FIXTURE = bytes(range(256)) * 65536
fast = Event()
requests = []

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_HEAD(self): self.respond(False)
    def do_GET(self): self.respond(True)
    def respond(self, write):
        if self.path.startswith('/missing'): self.send_error(404); return
        start, stop = 0, len(FIXTURE)-1
        span = re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
        if span:
            start=int(span[1]); stop=min(int(span[2]) if span[2] else stop,stop)
            if start>stop: self.send_error(416);return
        requests.append((self.path, start, write))
        self.send_response(206 if span else 200)
        if span: self.send_header('Content-Range',f'bytes {start}-{stop}/{len(FIXTURE)}')
        self.send_header('Content-Length',str(stop-start+1))
        self.send_header('Content-Type','application/octet-stream')
        self.send_header('Accept-Ranges','bytes')
        self.send_header('ETag','"design-v2-qa-fixture-v1"')
        self.end_headers()
        if write:
            try:
                for i in range(start,stop+1,32768):
                    self.wfile.write(FIXTURE[i:min(i+32768,stop+1)])
                    if self.path=='/switch-proof.bin' and not fast.is_set(): time.sleep(.095)
            except (OSError,ConnectionError): pass

def wait(check, why, seconds=30):
    end=time.monotonic()+seconds
    err=None
    while time.monotonic()<end:
        try:
            if result:=check(): return result
        except Exception as e: err=e
        time.sleep(.25)
    raise AssertionError(f'{why} ({err})')

def main():
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':
        raise RuntimeError('Native QA requires a disposable Windows GitHub runner.')
    out=Path('qa-design-v2').resolve();out.mkdir(exist_ok=True)
    exe=Path(sys.argv[1]).resolve(strict=True)
    opener=build_opener(ProxyHandler({}))
    with tempfile.TemporaryDirectory(prefix='ywd-v2-native-',ignore_cleanup_errors=True) as temp, sync_playwright() as pw, ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        host=f'http://127.0.0.1:{server.server_port}'
        profile=Path(temp)
        downloads=profile/'Downloads'; downloads.mkdir()
        config=profile/'AppData'/'Roaming'/'YouWantDownload';config.mkdir(parents=True)
        (config/'startup-choice-v1').write_text('dismissed\n')
        rows=[]
        for i in range(1,4):
            name=f'{ARCHIVE}.part{i:02d}.rar'
            p=downloads/name;p.write_bytes(bytes(i*3000))
            rows.append(dict(id=f'part-{i}',url=f'{host}/part{i}',fileName=name,directory=str(downloads),target=str(p),status='completed',total=i*3000,downloaded=i*3000,createdAt='2026-12-01T10:00:00Z'))
        for i,(name,status) in enumerate([('Graphics driver.exe','completed'),('Archived project notes.pdf','completed'),('Resource artwork.zip','paused'),('Conference videos.mp4','paused'),('Missing report.pdf','error')]):
            p=downloads/name
            if status=='completed':p.write_bytes(bytes(1024))
            rows.append(dict(id=f'file-{i}',url=f'{host}/archive-{i}',fileName=name,directory=str(downloads),target=str(p),status=status,total=1024,downloaded=1024 if status=='completed' else 0,error='HTTP 404' if status=='error' else '',createdAt='2026-12-01T11:00:00Z'))
        settings=dict(concurrency=3,segments=1,downloadDirectory=str(downloads),networkMode='system',interfaces=[],retries=2,autoPaste=False)
        (config/'downloads.json').write_text(json.dumps({'items':rows,'settings':settings,'queues':[]}),encoding='utf-8')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        endpoint=f'http://127.0.0.1:{port}'
        env=dict(os.environ,APPDATA=str(config.parent),USERPROFILE=str(profile),
                 WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f'--remote-debugging-address=127.0.0.1 --remote-debugging-port={port}')
        proc=subprocess.Popen([str(exe)],env=env)
        errors=[]
        def ready(expected):
            def candidate():
                targets=json.load(opener.open(endpoint+'/json/list',timeout=1))
                if not any(t.get('type')=='page' and 'wails.localhost' in t.get('url','') for t in targets): return
                b=pw.chromium.connect_over_cdp(endpoint,timeout=3000)
                for c in b.contexts:
                    for p in c.pages:
                        if 'wails.localhost' not in p.url:continue
                        if p.evaluate('async () => {if(!window.ywdStartupReady)return "";await window.ywdStartupReady;return document.documentElement.dataset.interfaceDesign||"original"}')==expected:
                            p.on('pageerror',lambda e: errors.append(str(e)))
                            return p
            return wait(candidate,f'app did not restart into {expected}',45)
        def pic(page,name):
            page.wait_for_timeout(120)
            page.screenshot(path=str(out/(name+'.png')),animations='disabled')
        def change(page, design):
            page.locator('[data-view="settings"]').click()
            if design=='v2':
                page.locator('#v2-design-picker button').nth(1).click()
            else:
                page.get_by_role('tab',name='Appearance').click()
                page.locator('#v2-design-picker').get_by_role('button',name='Back to Original design').click()
            page.locator('.v2-switch-dialog .primary-btn').click(no_wait_after=True)
        def job(page):
            return page.evaluate('async ()=>(await window.go.main.App.State()).items.find(j=>j.fileName==="switch-proof.bin")')
        def active(page):
            j=job(page);return j and j.get('status')=='downloading' and j.get('downloaded',0)>0
        def zoom(page,width,height,scale=1):
            cdp=page.context.new_cdp_session(page)
            cdp.send('Emulation.setDeviceMetricsOverride',{'width':width,'height':height,'deviceScaleFactor':scale,'mobile':False,'screenWidth':width,'screenHeight':height})
            page.evaluate('() => new Promise(requestAnimationFrame)')
            assert page.evaluate('innerWidth')==width
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
            return cdp
        try:
            old=ready('original')
            assert len(old.locator('.v2-transfer-hero').all())==0
            old.evaluate('(url)=>window.go.main.App.Add({url,fileName:"switch-proof.bin"})',host+'/switch-proof.bin')
            wait(lambda:active(old),'test transfer never started',20)
            change(old,'v2');proc.wait(timeout=25)
            v2=ready('v2');wait(lambda:active(v2),'transfer was not resumed after V2 restart',25)
            change(v2,'original');old=ready('original')
            wait(lambda:active(old),'transfer was not resumed after Original restart',25)
            fast.set()
            wait(lambda:(downloads/'switch-proof.bin').exists() and (downloads/'switch-proof.bin').stat().st_size==len(FIXTURE),'test transfer did not complete',25)
            assert sha256((downloads/'switch-proof.bin').read_bytes()).digest()==sha256(FIXTURE).digest()
            assert any(start>0 and write for name,start,write in requests if name=='/switch-proof.bin'),requests
            assert old.evaluate('async()=> (await window.go.main.App.State()).items.find(j=>j.id==="file-2").status')=='paused'
            print('PASS: Original → V2 → Original with active real transfer; verified exact bytes and paused job unchanged.',flush=True)
            pic(old,'00-original')
            change(old,'v2');v2=ready('v2')
            cdp=zoom(v2,1440,900)
            v2.locator('[data-view="all"]').click()
            pic(v2,'01-downloads-classic-1440')
            for theme in ['cinema','light','cute','matrix','black']:
                v2.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
                pic(v2,'theme-'+theme)
            v2.evaluate('delete document.documentElement.dataset.theme')
            group=v2.locator('.v2-package-row button').first
            expect(group).to_be_visible(timeout=5000)
            group.click()
            v2.locator('[data-id="part-1"]').click()
            expect(v2.locator('#details')).to_be_visible()
            pic(v2,'02-expanded-package-and-details')
            v2.locator('#close-details').click()
            v2.locator('#new-download').click()
            pic(v2,'03-add-url')
            v2.keyboard.press('Escape')
            assert v2.evaluate('(host)=>window.openYwdBrowserBatch([host+"/sample.zip",host+"/logo.png",host+"/notes.pdf"])',host)
            pic(v2,'04-browser-import')
            v2.keyboard.press('Escape')
            q=v2.evaluate('()=>window.go.main.App.CreateQueue("Workstation setup",2)')
            v2.locator('#open-named-queues').click()
            expect(v2.locator('.v2-queues-page')).to_be_visible()
            pic(v2,'05-queues')
            v2.locator('[data-view="settings"]').click()
            for tab in ['general','appearance','downloads','save','proxy']:
                v2.locator(f'[data-settings-tab="{tab}"]').click()
                pic(v2,'settings-'+tab)
            v2.locator('[data-view="updates"]').click()
            pic(v2,'06-updates')
            v2.locator('[data-view="all"]').click()
            for width,height,scale in [(800,560,1),(1024,690,1),(1440,900,1),(1024,690,1.5),(800,560,2)]:
                cdp.send('Emulation.setDeviceMetricsOverride',{'width':width,'height':height,'deviceScaleFactor':scale,'mobile':False})
                assert v2.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(width,scale)
                pic(v2,f'viewport-{width}-scale-{scale}')
            cdp.send('Emulation.setDeviceMetricsOverride',{'width':1024,'height':690,'deviceScaleFactor':1,'mobile':False})
            v2.evaluate("window.ywdSetLanguage('fa')")
            expect(v2.locator('html')).to_have_attribute('dir','rtl')
            pic(v2,'rtl-persian')
            (out/'run-notes.json').write_text(json.dumps({'engine':'Wails WebView2, real download engine','seed':'local isolated download fixture','viewport':'CDP effective viewport and device scale; not physical monitors','page_errors':errors,'images':[p.name for p in out.glob('*.png')]},indent=2))
            assert not errors,errors
            print('PASS: native screenshots and effective width/scale checks.',flush=True)
        finally:
            subprocess.run(['taskkill','/IM',exe.name,'/F'],capture_output=True,check=False)

if __name__=='__main__': main()
