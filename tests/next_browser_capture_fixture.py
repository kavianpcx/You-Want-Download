"""Hosted Chromium + packaged native app, direct-capture §66 evidence.
The local DNS mapping is Chromium-only and expires with its disposable process.
It is not a public-origin proof and must never be permitted by the native public URL guard.
"""
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread, Lock
from contextlib import contextmanager
import json, os, time
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import URLError, HTTPError

# Official public network test fixture, specifically offered for scripted curl
# transfer/integrity tests: https://sse-testcenter.org/download.html
SSE_PAGE='https://sse-testcenter.org/download.html'
SSE_FILE='https://sse-testcenter.org/download/1k.bin'
SSE_BYTES=1024
SSE_SHA256='c437c3246ed9644c1b3918b8923f7b22220d8e1ca6398dd0f2bba34e620a105c'
# Distinct official deterministic files avoid duplicate overrides or deleting
# previously completed QA files when exercising another interface/mode.
SSE_ORIGINAL_ASK=('https://sse-testcenter.org/download/100k.bin',102400,'a1527544f5919e9169e8ad4b759707a3b586750bb02270d0effb8d433489f671')
SSE_ORIGINAL_AUTO=('https://sse-testcenter.org/download/1m.bin',1048576,'bc429ebec07d28e0e3dc3de395f60122328e7803a0f90af372bb41e0e8989d0f')

class NoFixtureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def expected_sse_bytes(SSE_BYTES=SSE_BYTES,SSE_SHA256=SSE_SHA256):
    # Independently derive bytes from the publisher's documented algorithm,
    # not from an observed file: block i = SHA256(big-endian uint32 i).
    data=b''.join(sha256(i.to_bytes(4,'big')).digest() for i in range(SSE_BYTES//32))
    assert len(data)==SSE_BYTES and sha256(data).hexdigest()==SSE_SHA256
    return data

def sse_metadata(status,url,headers,SSE_FILE=SSE_FILE,SSE_BYTES=SSE_BYTES):
    h={k.lower():v for k,v in headers.items()}
    forbidden=('vary','set-cookie','www-authenticate','proxy-authenticate','content-range','location')
    cache=h.get('cache-control','').lower()
    return (status==200 and url==SSE_FILE and h.get('content-length')==str(SSE_BYTES)
            and h.get('content-type','').split(';',1)[0].strip().lower()=='application/octet-stream'
            and h.get('content-encoding','identity').lower()=='identity'
            and not any(k in h for k in forbidden) and 'private' not in cache and 'no-store' not in cache)

def public_sse_reference(SSE_FILE=SSE_FILE,SSE_BYTES=SSE_BYTES,SSE_SHA256=SSE_SHA256):
    expected=expected_sse_bytes(SSE_BYTES,SSE_SHA256)
    # Fresh standard HTTPS client, no CookieJar or authorization, no redirect
    # or certificate override; honors runner proxy environment if configured.
    client=build_opener(NoFixtureRedirect())
    metadata=[]
    for method in ('HEAD','GET'):
        req=Request(SSE_FILE,headers={'Accept-Encoding':'identity','User-Agent':'YouWantDownload/0.6 QA'},method=method)
        with client.open(req,timeout=12) as res:
            h=res.headers
            duplicate=any(len(h.get_all(k,[]))>1 for k in ('ETag','Content-Type','Content-Disposition','Content-Encoding','Content-Range'))
            eligible=sse_metadata(res.status,res.geturl(),h,SSE_FILE,SSE_BYTES) and not duplicate
            metadata.append({'method':method,'status':res.status,'mime':h.get('Content-Type'),
                             'length':h.get('Content-Length'),'vary_present':h.get('Vary') is not None,
                             'eligible_headers':eligible,'etag_present':h.get('ETag') is not None,
                             'etag_sha256':sha256(h.get('ETag','').encode()).hexdigest() if h.get('ETag') else None})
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


def exercise_capture(*,context,page,desktop,app,main,profile,config,source,commit,out,manifest,extension,server,report,wait,pick,mouse,COMError,psutil,extension_icon_point,restart_original):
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
    def capture_window(w,name,visible_filename=None):
        # P9 had a genuine completed receipt but a mislabeled screenshot: the
        # foreground Chromium page covered the desktop window. Never save a
        # desktop evidence image if actual top-level focus/visibility is absent.
        import ctypes
        from ctypes import wintypes
        user32=ctypes.windll.user32
        user32.GetForegroundWindow.restype=wintypes.HWND
        user32.GetAncestor.argtypes=[wintypes.HWND,wintypes.UINT]
        user32.GetAncestor.restype=wintypes.HWND
        root=user32.GetAncestor(w.handle,2)
        def foreground():
            if user32.IsIconic(w.handle):user32.ShowWindowAsync(w.handle,9)
            w.set_focus()
            return root and user32.GetAncestor(user32.GetForegroundWindow(),2)==root and w.is_visible()
        wait(foreground,'Actual evidence window did not regain foreground: '+name,12)
        if visible_filename:
            # Native row filename is exposed through its exact accessible selection label.
            pick(w,'Select '+visible_filename,('CheckBox',),False,15)
        wait(foreground,'Actual evidence window lost foreground: '+name,8)
        frame=w.capture_as_image()
        assert user32.GetAncestor(user32.GetForegroundWindow(),2)==root,'Evidence foreground changed during capture'
        image=out/(name+'.png');frame.save(image);manifest.add_window(image,w,name,'classic','en');manifest.flush()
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
    def sse_positive(SSE_FILE=SSE_FILE,SSE_BYTES=SSE_BYTES,SSE_SHA256=SSE_SHA256,*,
                     interface='v2',capture_mode='ask',report_key='direct-sse-public-source',record_key='sse_public_fixture',shot_stem='direct-sse'):
        filename=SSE_FILE.rsplit('/',1)[1]
        start_history=history(db)
        start_browser_events=len(observed)
        fixture_record={'url':SSE_FILE,'document':SSE_PAGE,'expected_bytes':SSE_BYTES,
                        'expected_sha256':SSE_SHA256,'publisher_algorithm_verified':True,'interface':interface,'capture_mode':capture_mode}
        report[record_key]=fixture_record
        # The disposable browser profile intentionally starts from legacy
        # settings lacking networkMode. Init must preserve its system default;
        # the new durable admission will prove the actual migrated route.
        # Never change an explicit user route or strip proxy variables.
        settings=json.loads(db.read_text('utf-8')).get('settings',{})
        configured_proxy_environment=[k for k in ('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy') if os.environ.get(k)]
        fixture_record['persisted_capture_route']={
            'network_mode':settings.get('networkMode'),'explicit_adapter_count':len(settings.get('interfaces') or []),
            'custom_proxy_configured':bool(settings.get('proxyUrl')),'configured_proxy_environment':configured_proxy_environment}
        assert settings.get('networkMode') in (None,'','system') and not settings.get('interfaces') and not settings.get('proxyUrl'),'Unexpected explicit incompatible route in isolated legacy fixture'
        if configured_proxy_environment:
            report['checks'][report_key]='unverified-route-restricted'
            report['limits'].append('Environment proxy is configured; guarded anonymous capture intentionally unavailable. No proxy bypass or native completion claimed.')
            return
        try:
            expected,headers=public_sse_reference(SSE_FILE,SSE_BYTES,SSE_SHA256)
            fixture_record['reference_checks']=headers
            fixture_record['independent_reference_bytes_verified']=True
            if not all(x['eligible_headers'] for x in headers):
                report['checks'][report_key]='not-eligible-public-headers'
                report['limits'].append('Official SSE direct fixture has restricted response headers; no positive native capture asserted.')
                return
            response=page.goto(SSE_PAGE,wait_until='domcontentloaded',timeout=20000)
            if not response or not response.ok or page.url!=SSE_PAGE:
                raise ValueError('Official same-origin test document unavailable or redirected')
            # Exact anonymous real browser HEAD in the actual official origin.
            browser_head=page.evaluate('''async u=>{const c=new AbortController();const timer=setTimeout(()=>c.abort(),3500);try{const r=await fetch(u,{method:'HEAD',credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer',signal:c.signal});return {status:r.status,url:r.url,redirected:r.redirected,headers:Object.fromEntries(r.headers.entries())};}finally{clearTimeout(timer)}}''',SSE_FILE)
            eligible=not browser_head['redirected'] and sse_metadata(browser_head['status'],browser_head['url'],browser_head['headers'],SSE_FILE,SSE_BYTES)
            fixture_record['anonymous_browser_head']={'status':browser_head['status'],'eligible_headers':eligible,
                'length':browser_head['headers'].get('content-length'),'mime':browser_head['headers'].get('content-type'),
                'etag_sha256':sha256(browser_head['headers'].get('etag','').encode()).hexdigest() if browser_head['headers'].get('etag') else None}
            if not eligible:
                report['checks'][report_key]='not-eligible-browser-headers'
                report['limits'].append('Official SSE direct fixture is not eligible in the actual browser; no positive native capture asserted.')
                return
        except (URLError,HTTPError,TimeoutError,OSError,ValueError,PlaywrightError) as err:
            report['limits'].append('Official SSE public reference or same-origin page unavailable: '+str(err))
            report['checks'][report_key]='unverified-source-unavailable'
            return
        # Reaching an eligible genuine document establishes the source. A
        # missing extension controller from this point is an integration
        # failure, not another excuse to mark the server unavailable.
        page.locator(f'[{ATTR}-controller="on"]').wait_for(state='attached',timeout=8000)
        # Preserve a suitable real official anchor if it already exists.
        # Otherwise add a test-only explicit download anchor to the genuine
        # same-origin document; no network interception or native bridge calls.
        fixture_record['anchor_kind']=page.evaluate('''u=>{let a=[...document.querySelectorAll('a[download][href]')].find(x=>x.href===u&&x.offsetWidth&&x.offsetHeight&&!x.onclick&&!x.hasAttribute('onclick')&&!x.hasAttribute('target'));if(a){a.id='ywd-sse-public-fixture';return 'official-explicit-anchor'}a=document.createElement('a');a.id='ywd-sse-public-fixture';a.download=u.split('/').pop();a.href=u;a.textContent='Download exact official SSE '+a.download+' fixture';Object.assign(a.style,{display:'block',fontSize:'24px',position:'fixed',top:'20px',left:'20px',background:'white',color:'black',padding:'12px',zIndex:'9999'});document.body.appendChild(a);return 'test-only-explicit-anchor-on-official-document'}''',SSE_FILE)
        page.bring_to_front();page.locator('#ywd-sse-public-fixture').click()
        public=None
        if capture_mode=='ask':
            public=modal();pick(public,filename,('CheckBox','Text','DataItem'),True,10)
            assert len(modal_now())==1 and len(observed)==start_browser_events and history(db)==start_history, 'Eligible click did not create exactly one review without transfers'
            capture_window(public,shot_stem+'-official-source-native-import')
            action=wait(lambda:next((c for c in public.descendants(control_type='Button') if c.is_visible() and c.is_enabled() and c.window_text() in ('Start download','Start 1 download','Start selected now')),None),'Explicit native confirmation action missing',12)
        else:
            assert capture_mode=='automatic' and not modal_now() and len(observed)==start_browser_events,'Automatic capture must not create a review or browser transfer'
        # Record the actual durable native capture identity before confirming.
        # The profile is disposable and this is the one exact public fixture;
        # never export other records or arbitrary URLs.
        from windows_next_mediajobs_qa import read_shared_json
        import pywintypes
        captures=config/'browser-inbox'/'captures'
        def find_capture():
            if capture_mode=='automatic':assert not modal_now() and len(observed)==start_browser_events,'Automatic capture opened a review or browser transfer'
            for path in captures.glob('*.json'):
                try:item=read_shared_json(path)
                except (OSError,ValueError,pywintypes.error):continue
                if item.get('url')==SSE_FILE:return path,item
        capture_path,capture_record=wait(find_capture,'Eligible capture has no matching durable identity',12)
        assert capture_record.get('mode')==capture_mode,'Actual capture mode differs from the selected browser mode'
        fixture_record['native_capture_before_confirm' if capture_mode=='ask' else 'native_automatic_capture_identity']={
            'id':capture_record.get('id'),'mode':capture_record.get('mode'),
            'length':capture_record.get('length'),'mime':capture_record.get('mime'),'attachment':capture_record.get('attachment'),
            'etag_sha256':sha256(capture_record['etag'].encode()).hexdigest() if capture_record.get('etag') else None,
            'matches_browser_etag':capture_record.get('etag')==browser_head['headers'].get('etag')
        }
        def capture_decision():
            fields={}
            for suffix in ('.decision','.final'):
                path=Path(str(capture_path)+suffix)
                if path.is_file():
                    try:item=read_shared_json(path)
                    except (OSError,ValueError,pywintypes.error):continue
                    fields[suffix[1:]]={k:item.get(k) for k in ('state','jobId')}
            return fields
        def snapshot():
            state=read_shared_json(db);rows=[j for j in state['items'] if j['id'] not in start_history]
            receipts=[{k:r.get(k) for k in ('id','jobId','digest','at')} for r in state.get('browserCaptureAdmissions',[]) if r.get('id')==capture_record['id']]
            result=[]
            for row in rows:
                path=Path(row.get('target',''))
                # Paths in evidence are relativized to the isolated profile.
                try:display=str(path.resolve().relative_to(profile.resolve()))
                except (OSError,ValueError):display='<outside isolated profile>/' + path.name
                item={k:row.get(k) for k in ('id','status','fileName','downloaded','total','error','queueHeld','queueId','priority')}
                item.update(target=display,destination_matches=path.parent.resolve()==(profile/'Downloads').resolve(),
                    source_matches=row.get('url')==SSE_FILE,has_capture_pin=bool(row.get('browserCapture')),
                    file_exists=path.is_file(),actual_bytes=path.stat().st_size if path.is_file() else None)
                result.append(item)
            route=state.get('settings',{})
            return rows,{'rows':result,'decisions':capture_decision(),'receipts':receipts,'browser_events':len(observed)-start_browser_events,
                'persisted_route':{'network_mode':route.get('networkMode'),'explicit_adapter_count':len(route.get('interfaces') or []),'custom_proxy_configured':bool(route.get('proxyUrl'))}}
        fixture_record['native_confirmation_trace']=[]
        end=time.monotonic()+40;row=None;last=None
        try:
            # Use the actual accessible confirmation control, not a direct
            # application bridge call. A coordinate click can be delivered to
            # the background Chromium window if the native child has not yet
            # acquired foreground focus. Prove the real Win32 foreground and
            # browser-rendered button focus before issuing a keyboard action.
            # If this UIA provider cannot expose keyboard focus, Invoke is the
            # standard visible-button accessibility action. Exactly one
            # confirmation is sent; no second click or hidden backend retry.
            if capture_mode=='ask':
                import ctypes
                from ctypes import wintypes
                from pywinauto.keyboard import send_keys
                user32=ctypes.windll.user32
                user32.GetForegroundWindow.restype=wintypes.HWND
                user32.GetAncestor.argtypes=[wintypes.HWND,wintypes.UINT]
                user32.GetAncestor.restype=wintypes.HWND
                expected_root=user32.GetAncestor(public.handle,2)
                for _ in range(3):
                    public.set_focus();time.sleep(.12)
                    if user32.GetAncestor(user32.GetForegroundWindow(),2)==expected_root:break
                assert expected_root and user32.GetAncestor(user32.GetForegroundWindow(),2)==expected_root,'Native Import did not acquire real foreground focus'
                action=wait(lambda:next((c for c in public.descendants(control_type='Button') if c.is_visible() and c.is_enabled() and c.window_text() in ('Start download','Start 1 download','Start selected now')),None),'Visible native confirmation no longer available',5)
                focused=False
                try:
                    action.set_focus()
                    def focused_now():
                        return bool(action.element_info.element.CurrentHasKeyboardFocus)
                    deadline=time.monotonic()+2
                    while time.monotonic()<deadline:
                        if focused_now():focused=True;break
                        time.sleep(.10)
                except Exception:
                    # Some WebView2 UIA versions lack this element property.
                    focused=False
                label=action.window_text()
                fixture_record['native_confirmation_action']={
                    'button':label,'foreground_confirmed':user32.GetAncestor(user32.GetForegroundWindow(),2)==expected_root,
                    'keyboard_focus_confirmed':focused,'method':'focused Space key' if focused else 'visible UIA Invoke'
                }
                assert fixture_record['native_confirmation_action']['foreground_confirmed'],'Native Import lost foreground before confirmation'
                capture_window(public,shot_stem+'-confirmation-focused')
                # Capture can focus the parent; re-establish and verify button
                # focus before the final keyboard action.
                if focused:
                    action.set_focus()
                    assert bool(action.element_info.element.CurrentHasKeyboardFocus),'Native confirmation button lost keyboard focus'
                    assert user32.GetAncestor(user32.GetForegroundWindow(),2)==expected_root,'Native Import lost foreground'
                    send_keys('{SPACE}',pause=.08)
                else:
                    action.iface_invoke.Invoke()
            else:
                fixture_record['native_confirmation_action']={'method':'one real browser link click in explicit Automatic mode','native_review_expected':False}
            # The transfer stopwatch starts after a single real confirmation
            # action; acquiring focus is not download time.
            end=time.monotonic()+40
            while time.monotonic()<end:
                try:rows,sample=snapshot()
                except (OSError,ValueError,pywintypes.error):time.sleep(.12);continue
                if sample!=last:
                    fixture_record['native_confirmation_trace'].append(sample);last=sample
                assert len(rows)<=1,'One native capture created multiple desktop jobs'
                assert sample['browser_events']==0,'Browser download also started after desktop acceptance'
                if capture_mode=='automatic':assert not modal_now(),'Eligible Automatic unexpectedly opened native review'
                if rows and rows[0].get('status')=='error':
                    raise AssertionError('Actual guarded SSE job failed: '+str(rows[0].get('error')))
                if rows and rows[0].get('status')=='completed':
                    row=rows[0];break
                time.sleep(.20)
            assert row is not None,'Exact authorized SSE desktop row did not complete (see native_confirmation_trace)'
            target=Path(row['target'])
            assert target.parent.resolve()==(profile/'Downloads').resolve(),'Actual target was not in the intended Downloads folder'
            assert target.name==row['fileName'] and Path(row['fileName']).name==row['fileName'] and row['fileName'] not in ('','.','..'),'Actual destination filename invalid'
            assert row.get('browserCapture',{}).get('id')==capture_record['id'] and row.get('url')==SSE_FILE
            assert row.get('downloaded')==SSE_BYTES and row.get('total')==SSE_BYTES and target.is_file() and target.stat().st_size==SSE_BYTES
            assert target.read_bytes()==expected,'Actual authorized SSE desktop bytes differ from independent expected bytes'
            wait(lambda:not modal_now(),'Native SSE review remained open after acceptance',10)
            rows,final_snapshot=snapshot();fixture_record['native_confirmation_trace'].append(final_snapshot)
            assert len(observed)==start_browser_events and len(rows)==1 and len(history(db)-start_history)==1,'Browser or duplicate desktop completion occurred'
            assert final_snapshot['persisted_route']=={'network_mode':'system','explicit_adapter_count':0,'custom_proxy_configured':False},'Actual accepted job did not persist the migrated safe legacy network route'
            assert len(final_snapshot['receipts'])==1 and final_snapshot['receipts'][0]['jobId']==row['id'],'Durable admission receipt missing or wrong job'
            assert final_snapshot['decisions'].get('final',{}).get('state')=='desktop' and final_snapshot['decisions']['final'].get('jobId')==row['id'],'Capture did not finish in one durable desktop decision'
            fixture_record['native_file_sha256']=sha256(target.read_bytes()).hexdigest()
            fixture_record['native_actual_file_name']=row['fileName']
            fixture_record['native_completed_history_entries']=1
            fixture_record['browser_download_events']=len(observed)-start_browser_events
            capture_window(main,shot_stem+'-official-source-completed',visible_filename=row['fileName'])
        except Exception:
            # Preserve the actual failing state immediately, not a pre-confirm
            # screenshot presented as completed. Do not retry or waive ownership.
            try:
                _,sample=snapshot();fixture_record['native_confirmation_trace'].append(sample)
            except Exception:pass
            try:
                active=modal_now()
                fixture_record['post_confirm_modal_count']=len(active)
                if active:
                    fixture_record['post_confirm_modal_text']=[c.window_text() for c in active[0].descendants() if c.is_visible() and c.element_info.control_type in ('Text','Button','Heading') and c.window_text()][:100]
                    capture_window(active[0],shot_stem+'-post-confirm-error-diagnostic')
                else:capture_window(main,shot_stem+'-post-confirm-main-diagnostic')
            except Exception as diagnostic_error:
                fixture_record['post_confirm_ui_diagnostic_error']=str(diagnostic_error)
            raise
        report['checks'][report_key]='pass-one-native-completion-no-browser-copy' if capture_mode=='ask' else 'pass-one-automatic-native-completion-no-review-no-browser-copy'
    sse_positive()
    # Restart the exact packaged app (while retaining the same browser and
    # isolated download history) in Original using its normal persisted
    # interface preference. This is profile-seeded interface coverage, not
    # proof of the separate in-app appearance-switch workflow.
    retained=history(db)
    app,main=restart_original()
    assert history(db)==retained and (config/'interface-design').read_text('utf-8').strip()=='original'
    report['checks']['direct-original-profile-restart-preserves-history']='pass'
    sse_positive(*SSE_ORIGINAL_ASK,interface='original',capture_mode='ask',
        report_key='direct-sse-original-ask',record_key='sse_original_ask_fixture',shot_stem='direct-sse-original-ask')
    mode('Download automatically')
    sse_positive(*SSE_ORIGINAL_AUTO,interface='original',capture_mode='automatic',
        report_key='direct-sse-original-automatic',record_key='sse_original_automatic_fixture',shot_stem='direct-sse-original-automatic')
    mode('Ask before downloading')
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
