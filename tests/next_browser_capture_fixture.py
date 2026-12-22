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
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import URLError, HTTPError

# Official public network test fixture, specifically offered for scripted curl
# transfer/integrity tests: https://sse-testcenter.org/download.html
SSE_PAGE='https://sse-testcenter.org/download.html'
SSE_FILE='https://sse-testcenter.org/download/1k.bin'
SSE_BYTES=1024
SSE_SHA256='c437c3246ed9644c1b3918b8923f7b22220d8e1ca6398dd0f2bba34e620a105c'

class NoFixtureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def expected_sse_bytes():
    # Independently derive bytes from the publisher's documented algorithm,
    # not from an observed file: block i = SHA256(big-endian uint32 i).
    data=b''.join(sha256(i.to_bytes(4,'big')).digest() for i in range(SSE_BYTES//32))
    assert len(data)==SSE_BYTES and sha256(data).hexdigest()==SSE_SHA256
    return data

def sse_metadata(status,url,headers):
    h={k.lower():v for k,v in headers.items()}
    forbidden=('vary','set-cookie','www-authenticate','proxy-authenticate','content-range','location')
    cache=h.get('cache-control','').lower()
    return (status==200 and url==SSE_FILE and h.get('content-length')==str(SSE_BYTES)
            and h.get('content-type','').split(';',1)[0].strip().lower()=='application/octet-stream'
            and h.get('content-encoding','identity').lower()=='identity'
            and not any(k in h for k in forbidden) and 'private' not in cache and 'no-store' not in cache)

def public_sse_reference():
    expected=expected_sse_bytes()
    # Fresh standard HTTPS client, no CookieJar or authorization, no redirect
    # or certificate override; honors runner proxy environment if configured.
    client=build_opener(NoFixtureRedirect())
    metadata=[]
    for method in ('HEAD','GET'):
        req=Request(SSE_FILE,headers={'Accept-Encoding':'identity','User-Agent':'YouWantDownload/0.6 QA'},method=method)
        with client.open(req,timeout=12) as res:
            h=res.headers
            duplicate=any(len(h.get_all(k,[]))>1 for k in ('ETag','Content-Type','Content-Disposition','Content-Encoding','Content-Range'))
            eligible=sse_metadata(res.status,res.geturl(),h) and not duplicate
            metadata.append({'method':method,'status':res.status,'mime':h.get('Content-Type'),
                             'length':h.get('Content-Length'),'vary_present':h.get('Vary') is not None,
                             'eligible_headers':eligible})
            if method=='GET':
                actual=res.read(SSE_BYTES+1)
                if actual!=expected:
                    raise ValueError('Public reference bytes differ from the documented deterministic fixture')
    return expected,metadata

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
    def explicit_fallback(locator,expected,already_clicked=False):
        if not already_clicked:locator.click()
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
    # Real external positive fixture, separate from the repository raw fallback.
    # A missing/changed external source is an explicit limitation, but once
    # source and browser admission are established any native failure is fatal.
    def sse_positive():
        start_history=history(db)
        start_browser_events=len(observed)
        fixture_record={'url':SSE_FILE,'document':SSE_PAGE,'expected_bytes':SSE_BYTES,
                        'expected_sha256':SSE_SHA256,'publisher_algorithm_verified':True}
        report['sse_public_fixture']=fixture_record
        try:
            expected,headers=public_sse_reference()
            fixture_record['reference_checks']=headers
            fixture_record['independent_reference_bytes_verified']=True
            if not all(x['eligible_headers'] for x in headers):
                report['checks']['direct-sse-public-source']='not-eligible-public-headers'
                report['limits'].append('Official SSE direct fixture has restricted response headers; no positive native capture asserted.')
                return
            response=page.goto(SSE_PAGE,wait_until='domcontentloaded',timeout=20000)
            if not response or not response.ok or page.url!=SSE_PAGE:
                raise ValueError('Official same-origin test document unavailable or redirected')
            # Exact anonymous real browser HEAD in the actual official origin.
            browser_head=page.evaluate('''async u=>{const c=new AbortController();const timer=setTimeout(()=>c.abort(),3500);try{const r=await fetch(u,{method:'HEAD',credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer',signal:c.signal});return {status:r.status,url:r.url,redirected:r.redirected,headers:Object.fromEntries(r.headers.entries())};}finally{clearTimeout(timer)}}''',SSE_FILE)
            eligible=not browser_head['redirected'] and sse_metadata(browser_head['status'],browser_head['url'],browser_head['headers'])
            fixture_record['anonymous_browser_head']={'status':browser_head['status'],'eligible_headers':eligible,
                'length':browser_head['headers'].get('content-length'),'mime':browser_head['headers'].get('content-type')}
            if not eligible:
                report['checks']['direct-sse-public-source']='not-eligible-browser-headers'
                report['limits'].append('Official SSE direct fixture is not eligible in the actual browser; no positive native capture asserted.')
                return
        except (URLError,HTTPError,TimeoutError,OSError,ValueError,PlaywrightError) as err:
            report['limits'].append('Official SSE public reference or same-origin page unavailable: '+str(err))
            report['checks']['direct-sse-public-source']='unverified-source-unavailable'
            return
        # Reaching an eligible genuine document establishes the source. A
        # missing extension controller from this point is an integration
        # failure, not another excuse to mark the server unavailable.
        page.locator(f'[{ATTR}-controller="on"]').wait_for(state='attached',timeout=8000)
        # Preserve a suitable real official anchor if it already exists.
        # Otherwise add a test-only explicit download anchor to the genuine
        # same-origin document; no network interception or native bridge calls.
        fixture_record['anchor_kind']=page.evaluate('''u=>{let a=[...document.querySelectorAll('a[download][href]')].find(x=>x.href===u&&x.offsetWidth&&x.offsetHeight&&!x.onclick&&!x.hasAttribute('onclick')&&!x.hasAttribute('target'));if(a){a.id='ywd-sse-public-fixture';return 'official-explicit-anchor'}a=document.createElement('a');a.id='ywd-sse-public-fixture';a.download='1k.bin';a.href=u;a.textContent='Download exact official SSE 1 KB fixture';Object.assign(a.style,{display:'block',fontSize:'24px',position:'fixed',top:'20px',left:'20px',background:'white',color:'black',padding:'12px',zIndex:'9999'});document.body.appendChild(a);return 'test-only-explicit-anchor-on-official-document'}''',SSE_FILE)
        page.bring_to_front();page.locator('#ywd-sse-public-fixture').click()
        public=modal();pick(public,'1k.bin',('CheckBox','Text','DataItem'),True,10)
        assert len(modal_now())==1 and len(observed)==start_browser_events and history(db)==start_history, 'Eligible click did not create exactly one review without transfers'
        capture_window(public,'direct-sse-official-source-native-import')
        action=wait(lambda:next((c for c in public.descendants(control_type='Button') if c.is_visible() and c.is_enabled() and c.window_text() in ('Start download','Start 1 download','Start selected now')),None),'Explicit native confirmation action missing',12)
        action.click_input()
        target=profile/'Downloads'/'1k.bin'
        wait(lambda:target.is_file() and target.read_bytes()==expected,'Exact authorized SSE desktop file did not complete',40)
        def completed():
            rows=json.loads(db.read_text('utf-8'))['items']
            new=[j for j in rows if j['id'] not in start_history]
            return len(new)==1 and new[0].get('status')=='completed' and new[0].get('downloaded')==SSE_BYTES and Path(new[0]['target']).resolve()==target.resolve()
        wait(completed,'Expected exactly one completed native SSE download entry',12)
        wait(lambda:not modal_now(),'Native SSE review remained open after acceptance',10)
        assert len(observed)==start_browser_events and len(history(db)-start_history)==1,'Browser or duplicate desktop completion occurred'
        fixture_record['native_file_sha256']=sha256(target.read_bytes()).hexdigest()
        fixture_record['native_completed_history_entries']=1
        fixture_record['browser_download_events']=len(observed)-start_browser_events
        report['checks']['direct-sse-public-source']='pass-one-native-completion-no-browser-copy'
    sse_positive()
    # Raw GitHub remains the independent fallback test, even when SSE passed.
    before=history(db)
    # Real external positive fixture from this repository's exact public source.
    # Never substitute local route, resolver rules, certificate override, or test bridge.
    origin='https://raw.githubusercontent.com/kavianpcx/You-Want-Download/'+commit
    fixture=origin+'/tests/fixtures/browser-capture-fixture.zip'
    try:
        response=page.goto(origin+'/README.md',wait_until='domcontentloaded',timeout=20000)
        assert response and response.ok and page.url.startswith(origin),f'Raw document unavailable: {response.status if response else None}'
        policy=response.headers.get('content-security-policy','')
        sandbox_directives=[x.strip().lower().split() for x in policy.split(';') if x.strip().lower().split()[0:1]==['sandbox']]
        sandbox_download_restricted=any('allow-downloads' not in x for x in sandbox_directives)
        page.locator(f'[{ATTR}-controller="on"]').wait_for(state='attached',timeout=8000)
        # Test-only DOM anchor, same document and real public URL; no network interception.
        page.evaluate('''u=>{const a=document.createElement('a');a.id='ywd-owned-public-fixture';a.download='browser-capture-fixture.zip';a.href=u;a.textContent='Download exact repository QA fixture';Object.assign(a.style,{display:'block',fontSize:'24px',position:'fixed',top:'20px',left:'20px',background:'white',padding:'12px',zIndex:'9999'});document.body.appendChild(a)}''',fixture)
        probe=page.request.head(fixture,max_redirects=0,timeout=15000)
        headers={k.lower():v for k,v in probe.headers.items()}
        # A known ZIP extension plus explicit download attribute and anonymous binary MIME is eligible only if all header guards pass.
        eligible=probe.status==200 and 'vary' not in headers and (headers.get('content-disposition','').strip().lower().startswith('attachment') or headers.get('content-type','').split(';')[0].lower() in ('application/zip','application/x-zip-compressed','application/octet-stream')) and headers.get('content-encoding','identity').lower()=='identity' and int(headers.get('content-length','0'))>0
        # APIRequestContext and the actual document can see different
        # representations or CORS-exposed response headers. Measure both.
        try:
            actual_head=page.evaluate('''async u=>{const c=new AbortController();const timer=setTimeout(()=>c.abort(),3500);try{const r=await fetch(u,{method:'HEAD',credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer',signal:c.signal});return {status:r.status,url:r.url,redirected:r.redirected,headers:Object.fromEntries(r.headers.entries())};}finally{clearTimeout(timer)}}''',fixture)
        except PlaywrightError as error:
            actual_head={'error':str(error)}
        bh=actual_head.get('headers',{})
        browser_eligible=actual_head.get('status')==200 and actual_head.get('url')==fixture and not actual_head.get('redirected') and not any(k in bh for k in ('vary','content-range','location')) and (bh.get('content-disposition','').strip().lower().startswith('attachment') or bh.get('content-type','').split(';')[0].lower() in ('application/zip','application/x-zip-compressed','application/octet-stream')) and bh.get('content-encoding','identity').lower()=='identity' and bh.get('content-length','').isdigit() and int(bh['content-length'])>0
        report['public_fixture']={'url':fixture,'status':probe.status,'mime':headers.get('content-type'),'vary':headers.get('vary'),'length':headers.get('content-length'),'expected_sha256':sha256((source/'tests'/'fixtures'/'browser-capture-fixture.zip').read_bytes()).hexdigest(),'eligible_headers':eligible,
            'document_sandbox_download_restricted':sandbox_download_restricted,'sandbox_directives':sandbox_directives,
            'actual_anonymous_browser_head':{'status':actual_head.get('status'),'mime':bh.get('content-type'),'vary':bh.get('vary'),'length':bh.get('content-length'),'eligible_headers':browser_eligible,'error':actual_head.get('error')}}
    except (TimeoutError,PlaywrightError,AssertionError) as err:
        report['limits'].append('Actual public repository source unavailable: '+str(err))
        report['checks']['direct-real-public-source']='unverified-source-unavailable'
        return
    expected=(source/'tests'/'fixtures'/'browser-capture-fixture.zip').read_bytes()
    if sandbox_download_restricted:
        # Raw content may impose a document sandbox without allow-downloads.
        # Do not bypass that policy or pretend a download click inside that
        # document can be used as evidence. Verify the same exact raw URL by
        # ordinary top-level browser navigation in a fresh tab instead. This
        # is browser-owned download evidence, not an extension handoff proof.
        page.screenshot(path=str(out/'raw-public-source-sandbox-document.png'))
        tab=context.new_page()
        try:
            with tab.expect_download(timeout=20000) as event:
                try:tab.goto(fixture,wait_until='commit',timeout=15000)
                except PlaywrightError as err:
                    if not any(x in str(err) for x in ('Download is starting','ERR_ABORTED')):raise
            dl=event.value;assert dl.url==fixture and dl.failure() is None
            assert Path(dl.path()).read_bytes()==expected;dl.delete()
        finally:tab.close()
        assert not modal_now() and history(db)==before
        report['limits'].append('Raw source document forbids sandboxed downloads. Exact ordinary top-level browser download verified; extension fallback inside the sandbox is not claimed.')
        report['checks']['direct-real-public-source']='document-sandbox-restricted-browser-owned-file-verified'
        return
    # For unsandboxed origin observe the real outcome, rather than assuming
    # a visible browser fallback solely from separate API-context HEAD.
    page.locator('#ywd-owned-public-fixture').click()
    def raw_outcome():
        if modal_now():return 'review'
        if page.locator(f'[{ATTR}="direct"]').is_visible():return 'fallback'
        if any(url==fixture for url in observed):return 'browser-owned'
    try:
        outcome=wait(raw_outcome,'Actual raw public capture outcome missing',15)
    except AssertionError:
        page.screenshot(path=str(out/'raw-public-source-outcome-missing.png'))
        raise
    report['public_fixture']['actual_click_outcome']=outcome
    if outcome=='fallback':
        try:explicit_fallback(page.locator('#ywd-owned-public-fixture'),expected,already_clicked=True)
        except AssertionError:
            page.screenshot(path=str(out/'raw-public-source-fallback-missing.png'))
            raise
        assert not modal_now() and history(db)==before
        assert not eligible or not browser_eligible,'Eligible source unexpectedly fell back to browser'
        report['checks']['direct-real-public-source']='not-eligible-public-headers-browser-fallback-passed'
        return
    assert outcome=='review','Unexplained browser ownership instead of Ask or explicit fallback'
    public=modal();pick(public,'browser-capture-fixture.zip',('CheckBox','Text','DataItem'),True,10)
    capture_window(public,'direct-real-public-source-native-import')
    assert not any(url==fixture for url in observed),'Browser started eligible source before confirmation'
    # Exact visible action label is linked to current native import; component
    # implementation may expose more specific wording, but never click an ambiguous control.
    action=wait(lambda:next((c for c in public.descendants(control_type='Button') if c.is_visible() and c.is_enabled() and c.window_text() in ('Start download','Start 1 download','Start selected now')),None),'Explicit native confirmation action missing',12)
    action.click_input()
    if not eligible or not browser_eligible:
        # The browser may not expose Vary to a document fetch, but an
        # independently restricted source must not become a desktop job.
        wait(lambda:next((c for c in public.descendants() if c.is_visible() and 'could not be independently verified' in c.window_text()),None),
            'Restricted native source did not surface independent admission rejection',15)
        capture_window(public,'direct-real-public-source-native-rejection')
        assert history(db)==before and not any(url==fixture for url in observed)
        public.close();wait(lambda:not modal_now(),'Rejected review stayed open',10)
        report['checks']['direct-real-public-source']='restricted-native-confirmation-rejected-no-transfer'
        return
    target=profile/'Downloads'/'browser-capture-fixture.zip'
    wait(lambda:target.is_file() and sha256(target.read_bytes()).hexdigest()==sha256((source/'tests'/'fixtures'/'browser-capture-fixture.zip').read_bytes()).hexdigest(),'Exact authorized public direct capture did not complete',40)
    wait(lambda:len(history(db)-before)==1,'Expected one native download entry',12)
    assert not any(url==fixture for url in observed),'Browser downloaded owned desktop capture too'
    report['checks']['direct-real-public-source']='pass-one-native-completion-no-browser-copy'
