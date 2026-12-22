"""Hosted Chromium + packaged native app, direct-capture §66 evidence.
The local DNS mapping is Chromium-only and expires with its disposable process.
It is not a public-origin proof and must never be permitted by the native public URL guard.
"""
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread, Lock
from contextlib import contextmanager
import json, time

CAPTURE_HOST='qa-ywd-download.example.org'
CAPTURE_ORIGIN='http://'+CAPTURE_HOST
BODY=bytes(range(256))*117

class CaptureFixture(BaseHTTPRequestHandler):
    def log_message(self,*_): pass
    def do_GET(self): self.respond(True)
    def do_HEAD(self): self.respond(False)
    def respond(self,write):
        path=self.path
        with self.server.lock: self.server.observed.append((self.command,path))
        if path.startswith('/direct-page'):
            data=b'<!doctype html><meta charset=utf-8><title>YWD owned direct fixture</title><h1>Owned download fixture</h1><a id="plain" download href="/qa-cancel.zip">Cancel review</a><p><a id="browser" download href="/qa-browser.zip">Browser mode download</a></p><p><a id="signed" download href="/qa-expiring.zip?token=fixture-only">Opaque query fallback</a></p><p><a id="redirect" download href="/qa-redirect.zip">Redirect fallback</a></p><p><a id="automatic" download href="/qa-automatic.zip">Automatic restricted fixture</a></p>'
            typ='text/html; charset=utf-8'
        elif path.startswith('/qa-redirect.zip'):
            self.send_response(302);self.send_header('Location','/qa-target.zip');self.send_header('Content-Length','0');self.end_headers();return
        elif path.startswith('/qa-'):
            data=BODY;typ='application/zip'
        else: self.send_error(404);return
        self.send_response(200);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(data)))
        if path.startswith('/qa-'):
            self.send_header('Content-Disposition','attachment; filename="'+path.partition('?')[0][1:]+'"')
            self.send_header('ETag','"ywd-fixture-v1"')
        self.end_headers()
        if write: self.wfile.write(data)

@contextmanager
def start_fixture():
    # Windows hosted CI only and an owned loopback listener. No hosts-file edit,
    # no external service, and specifically no exemption to native SSRF policy.
    with ThreadingHTTPServer(('127.0.0.1',0),CaptureFixture) as server:
        server.lock=Lock();server.observed=[]
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try: yield server
        finally: server.shutdown();thread.join(6)

def count(server,method,prefix):
    with server.lock: return sum(m==method and p.startswith(prefix) for m,p in server.observed)

def history(db):
    return {i['id'] for i in json.loads(db.read_text('utf-8'))['items']}

def browser_downloads(context,page,locator,expected):
    with page.expect_download(timeout=20000) as event:
        locator.click()
    download=event.value
    assert download.failure() is None,download.failure()
    assert sha256(Path(download.path()).read_bytes()).hexdigest()==sha256(expected).hexdigest()
    download.delete()


def exercise_capture(*,context,page,desktop,app,main,profile,config,source,commit,out,manifest,extension,server,report,wait,pick,mouse,COMError,psutil,extension_icon_point):
    """Native browser menu and clicks, without setting extension storage or injecting host calls."""
    from windows_nova_browser_handoff import ATTR, REVIEW
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, Error as PlaywrightError
    db=config/'downloads.json';before=history(db)
    observed=[]
    page.on('download',lambda dl: observed.append(dl.url))
    def browser_window():
        page.bring_to_front()
        return wait(lambda:next((w for w in desktop.windows() if w.is_visible() and w.window_text().startswith(page.title()) and psutil.Process(w.element_info.process_id).name().lower() in ('chrome.exe','chromium.exe','chrome-for-testing.exe')),None),'Owned fixture Chromium window unavailable',12)
    def mode(label):
        chrome=browser_window();chrome.set_focus();top=chrome.rectangle().top
        action=next((c for c in chrome.descendants() if 'you want download' in c.window_text().lower() and c.is_visible() and c.rectangle().top<top+105),None)
        if action:action.click_input(button='right')
        else:mouse.click(button='right',coords=wait(lambda:extension_icon_point(chrome,extension/'appicon-16.png'),'Pinned extension icon',12))
        def locate():
            for wnd in [chrome,*desktop.windows()]:
                try:
                    if wnd.element_info.process_id!=chrome.element_info.process_id or not wnd.is_visible():continue
                    for item in [wnd,*wnd.descendants(control_type='MenuItem')]:
                        if item.is_visible() and item.window_text()==label:return item
                except (COMError,KeyError):continue
        wait(locate,'Native capture menu did not offer '+label,12).click_input()
        time.sleep(.5)
    def explicit_fallback(locator,expected):
        locator.click()
        chrome=browser_window()
        action=wait(lambda:next((c for c in chrome.descendants() if c.is_visible() and c.window_text()=='Open in browser'),None),'Explicit browser fallback missing',10)
        with page.expect_download(timeout=20000) as event:action.click_input()
        dl=event.value;assert dl.failure() is None,dl.failure()
        assert sha256(Path(dl.path()).read_bytes()).hexdigest()==sha256(expected).hexdigest();dl.delete()
        # A consumed explicit fallback must not persist over another link.
        page.locator(f'[{ATTR}="direct"]').wait_for(state='detached',timeout=8000)
    def modal_now():
        return [w for w in desktop.windows(title=REVIEW) if w.is_visible() and psutil.Process(w.element_info.process_id).ppid()==app.pid]
    def modal():
        return wait(lambda:modal_now()[0] if modal_now() else None,'Native direct capture import absent',18)
    def capture_window(w,name):
        w.set_focus();image=out/(name+'.png');w.capture_as_image().save(image);manifest.add_window(image,w,name,'classic','en');manifest.flush()
    page.goto(CAPTURE_ORIGIN+'/direct-page',wait_until='domcontentloaded');page.locator(f'[{ATTR}-controller="on"]').wait_for(state='attached',timeout=8000)
    # Fresh profile default Ask should work without any popup or command.
    page.locator('#plain').dblclick(delay=25)
    first=modal();pick(first,'qa-cancel.zip',('CheckBox','Text','DataItem'),True,10)
    assert len(modal_now())==1 and not observed and count(server,'GET','/qa-cancel.zip')==0 and count(server,'HEAD','/qa-cancel.zip')==1
    capture_window(first,'direct-click-default-ask-native-import')
    first.close();wait(lambda:not modal_now(),'Cancellation did not close the native import',10);time.sleep(1.25)
    assert count(server,'GET','/qa-cancel.zip')==0 and not observed and history(db)==before,'Cancel incorrectly started browser/desktop transfer'
    report['checks']['direct-default-ask-native-import-cancel']='pass'
    # With Ask active, query-bearing/redirect links retain original browser ownership.
    page.bring_to_front();browser_downloads(context,page,page.locator('#signed'),BODY)
    assert count(server,'GET','/qa-expiring.zip')==1 and not modal_now() and history(db)==before
    report['checks']['direct-query-browser-fallback']='pass'
    explicit_fallback(page.locator('#redirect'),BODY)
    assert count(server,'GET','/qa-target.zip')==1 and not modal_now() and history(db)==before
    report['checks']['direct-redirect-browser-fallback']='pass'
    mode('Use browser download manager');browser_downloads(context,page,page.locator('#browser'),BODY)
    assert count(server,'GET','/qa-browser.zip')==1 and not modal_now() and history(db)==before
    report['checks']['direct-browser-mode-native-menu']='pass'
    mode('Download automatically');page.locator('#automatic').click()
    # The fixture host maps to loopback in Chromium only; the native guarded
    # public route must reject it. It may offer explicit browser fallback, but
    # must never quietly start either transfer when receipt is uncertain.
    chrome=browser_window()
    fallback=wait(lambda:next((c for c in chrome.descendants() if c.is_visible() and c.window_text() in ('Open in browser','Desktop receipt not confirmed. Check You Want Download before retrying.','This link could not be captured safely.')),None),'Restricted automatic result did not surface',30)
    time.sleep(.8);assert count(server,'GET','/qa-automatic.zip')==0 and history(db)==before and not modal_now()
    report['checks']['direct-automatic-mode-restricted-origin-no-transfer']='pass'
    mode('Ask before downloading')
    # Real external positive fixture from this repository's exact public source.
    # Never substitute local route, resolver rules, certificate override, or test bridge.
    origin='https://raw.githubusercontent.com/kavianpcx/You-Want-Download/'+commit
    fixture=origin+'/tests/fixtures/browser-capture-fixture.zip'
    try:
        response=page.goto(origin+'/README.md',wait_until='domcontentloaded',timeout=20000)
        assert response and response.ok and page.url.startswith(origin),f'Raw document unavailable: {response.status if response else None}'
        page.locator(f'[{ATTR}-controller="on"]').wait_for(state='attached',timeout=8000)
        # Test-only DOM anchor, same document and real public URL; no network interception.
        page.evaluate('''u=>{const a=document.createElement('a');a.id='ywd-owned-public-fixture';a.download='browser-capture-fixture.zip';a.href=u;a.textContent='Download exact repository QA fixture';Object.assign(a.style,{display:'block',fontSize:'24px',position:'fixed',top:'20px',left:'20px',background:'white',padding:'12px',zIndex:'9999'});document.body.appendChild(a)}''',fixture)
        probe=page.request.head(fixture,max_redirects=0,timeout=15000)
        headers={k.lower():v for k,v in probe.headers.items()}
        # A known ZIP extension plus explicit download attribute and anonymous binary MIME is eligible only if all header guards pass.
        eligible=probe.status==200 and 'vary' not in headers and (headers.get('content-disposition','').strip().lower().startswith('attachment') or headers.get('content-type','').split(';')[0].lower() in ('application/zip','application/x-zip-compressed','application/octet-stream')) and headers.get('content-encoding','identity').lower()=='identity' and int(headers.get('content-length','0'))>0
        report['public_fixture']={'url':fixture,'status':probe.status,'mime':headers.get('content-type'),'vary':headers.get('vary'),'length':headers.get('content-length'),'expected_sha256':sha256((source/'tests'/'fixtures'/'browser-capture-fixture.zip').read_bytes()).hexdigest(),'eligible_headers':eligible}
    except (TimeoutError,PlaywrightError,AssertionError) as err:
        report['limits'].append('Actual public repository source unavailable: '+str(err))
        report['checks']['direct-real-public-source']='unverified-source-unavailable'
        return
    if not eligible:
        # Browser fallback is legitimate, but not a positive desktop-handoff proof.
        explicit_fallback(page.locator('#ywd-owned-public-fixture'),(source/'tests'/'fixtures'/'browser-capture-fixture.zip').read_bytes())
        assert not modal_now() and history(db)==before
        report['checks']['direct-real-public-source']='not-eligible-public-headers-browser-fallback-passed'
        return
    # Do NOT catch failures here as source-unavailable; an eligible actual source must fulfill.
    page.locator('#ywd-owned-public-fixture').click();public=modal();pick(public,'browser-capture-fixture.zip',('CheckBox','Text','DataItem'),True,10)
    capture_window(public,'direct-real-public-source-native-import')
    assert not any(url==fixture for url in observed),'Browser started eligible source before confirmation'
    # Exact visible action label is linked to current native import; component
    # implementation may expose more specific wording, but never click an ambiguous control.
    action=wait(lambda:next((c for c in public.descendants(control_type='Button') if c.is_visible() and c.is_enabled() and c.window_text() in ('Start download','Start 1 download','Start selected now')),None),'Explicit native confirmation action missing',12)
    action.click_input()
    target=profile/'Downloads'/'browser-capture-fixture.zip'
    wait(lambda:target.is_file() and sha256(target.read_bytes()).hexdigest()==sha256((source/'tests'/'fixtures'/'browser-capture-fixture.zip').read_bytes()).hexdigest(),'Exact authorized public direct capture did not complete',40)
    wait(lambda:len(history(db)-before)==1,'Expected one native download entry',12)
    assert not any(url==fixture for url in observed),'Browser downloaded owned desktop capture too'
    report['checks']['direct-real-public-source']='pass-one-native-completion-no-browser-copy'
