"""Exact installed/portable Windows mixed Add URL QA, no mocked resolver.

Uses one licensed Commons video plus generated loopback ZIP/audio entities. No
payload GET is allowed before explicit confirmation; independent digest receipts
check the real final output. Further source/playlist/browser coverage is separate.
"""
import argparse
from contextlib import contextmanager
from collections import Counter
from PIL import Image
import ctypes
from hashlib import sha256, sha1
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from threading import Lock, Thread
import time
import wave
import zipfile
import win32api
import win32clipboard
import win32con
import win32gui
from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import clipboard, pick, screen_mode, wait
from windows_next_wikimedia_qa import PAGE, SOURCE, SIZE, PUBLISHER_SHA1, ATTRIBUTION, preflight, seed, element_visible, focus_native, native_control
from windows_next_mediajobs_qa import read_shared_json,actual_tool,run_tool
from windows_portable_capture import NativeManifest, require_expected_receipt, record_region, write_json
from windows_mixed_disclosure import reveal_disclosure
from native_uia_retry import read_uia


def make_zip(content):
    out=BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as z:
        entry=zipfile.ZipInfo('payload.txt',date_time=(2020,1,1,0,0,0))
        z.writestr(entry,content)
    return out.getvalue()


def make_audio():
    out=BytesIO()
    with wave.open(out,'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000)
        w.writeframes(bytes(range(256))*64)
    return out.getvalue()


UNAVAILABLE='https://commons.wikimedia.org/wiki/File:YWD-independent-QA-nonexistent-20261223.ogv'
PAYLOADS={'/archive.zip':make_zip(b'YWD controlled archive fixture\n'*128),
          '/tone.wav':make_audio(),
          '/signed.zip?token=qa-fixture-a':make_zip(b'first independently signed fixture variant\n'),
          '/signed.zip?token=qa-fixture-b':make_zip(b'second independently signed fixture variant\n')}

class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*_): pass
    def do_HEAD(self): self.respond(False)
    def do_GET(self): self.respond(True)
    def respond(self,body):
        if self.path not in PAYLOADS:
            self.send_error(404);return
        data=PAYLOADS[self.path];lo,hi=0,len(data)-1
        m=re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
        if m:
            lo=int(m[1]);hi=min(hi,int(m[2])) if m[2] else hi
            if lo>hi:self.send_error(416);return
        self.send_response(206 if m else 200)
        self.send_header('Content-Type','audio/wav' if self.path.endswith('.wav') else 'application/zip')
        self.send_header('Content-Length',str(hi-lo+1));self.send_header('Accept-Ranges','bytes')
        self.send_header('ETag','"'+sha256(data).hexdigest()+'"')
        if m:self.send_header('Content-Range',f'bytes {lo}-{hi}/{len(data)}')
        self.end_headers()
        with self.server.state_lock:self.server.events.append(dict(method=self.command,path=self.path,first=lo,last=hi,bytes=hi-lo+1 if body else 0))
        if body:
            try:self.wfile.write(data[lo:hi+1])
            except OSError:pass


@contextmanager
def running_fixture():
    with ThreadingHTTPServer(('127.0.0.1',0),Fixture) as server:
        server.state_lock=Lock();server.events=[]
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:yield server
        finally:
            # Stop the serve_forever select loop before context-manager close
            # releases the listener (Windows otherwise reports WinError 10038).
            server.shutdown();thread.join(timeout=5)


def assert_no_admission(db,download,server):
    assert read_shared_json(db)['items']==[],'Review or cancellation created an unconfirmed download record'
    assert not list(download.iterdir()),'Review or cancellation created an unconfirmed file or folder'
    with server.state_lock:
        # HEAD and one-byte range probes are classification only; no complete
        # body or substantial direct payload may be requested during review.
        assert not server.events,'Ordinary direct entries were contacted before explicit confirmation'


def verify_outputs(rows,origin,destination):
    # Match each URL's exact response bytes, including independent query tokens.
    # A same-name distinct signed URL must not overwrite the other result.
    seen=set();receipt=[]
    for row in rows:
        u=row['url'];p=Path(row['target'])
        assert p.is_file() and p.parent.resolve()==destination.resolve(),str(p)
        assert str(p.resolve()).casefold() not in seen,'Two history jobs share the same final output path';seen.add(str(p.resolve()).casefold())
        data=p.read_bytes();digest=sha256(data).hexdigest()
        if u==SOURCE:
            assert len(data)==SIZE and sha1(data).hexdigest()==PUBLISHER_SHA1 and digest=='b7194bf98076fef55f1a6e570a1eb9c338e482efdd096677d29480fbcfbd536a','Licensed video publisher bytes mismatch'
            ffprobe,_=actual_tool('ffprobe');probe=json.loads(run_tool(ffprobe,'-v','error','-protocol_whitelist','file','-show_entries','stream=codec_name,codec_type','-of','json','-i',str(p)))
            assert [(st['codec_type'],st['codec_name']) for st in probe['streams'] if st['codec_type'] in ('video','audio')]==[('video','theora'),('audio','vorbis')]
            assert row.get('publicMedia'),'Resolved media must retain public-only route'
        else:
            assert u.startswith(origin) and u[len(origin):] in PAYLOADS,'Unexpected direct URL: '+u
            assert data==PAYLOADS[u[len(origin):]],'Direct bytes mismatch'
            assert not row.get('publicMedia'),'Ordinary loopback file incorrectly admitted as public-only media'
        receipt.append({'identity':'licensed-video' if u==SOURCE else u[len(origin):], 'filename':p.name,'bytes':len(data),'sha256':digest})
    assert {q['identity'] for q in receipt}==set(PAYLOADS)|{'licensed-video'},receipt
    return receipt


def native_checkbox_pixels(image_path,frame,rect,state):
    """Analyze the actual window PNG inside its UIA checkbox rectangle.
    Full PNG stays unmodified; no synthetic marker or post-render touch-up.
    Require interior marks with distinct check/dash geometry, excluding
    antialiased rounded edges; retain measured bounding box as evidence."""
    im=Image.open(image_path).convert('RGB')
    sx=im.width/frame.width();sy=im.height/frame.height()
    coords=(round((rect.left-frame.left)*sx),round((rect.top-frame.top)*sy),
            round((rect.right-frame.left)*sx),round((rect.bottom-frame.top)*sy))
    assert 0<=coords[0]<coords[2]<=im.width and 0<=coords[1]<coords[3]<=im.height
    crop=im.crop(coords);cw,ch=crop.size
    assert 12<=cw<=40 and 12<=ch<=40,(cw,ch,coords)
    mx=max(2,round(cw*3/16));my=max(2,round(ch*3/16))
    samples=[(x,y,crop.getpixel((x,y))) for y in range(my,ch-my) for x in range(mx,cw-mx)]
    fill=Counter(p for _,_,p in samples).most_common(1)[0][0]
    def brightness(c):
        return sum(k*v for k,v in zip((.2126,.7152,.0722),[(x/255/12.92 if x/255<=.04045 else ((x/255+.055)/1.055)**2.4) for x in c]))
    def contrast(a,b):
        x,y=sorted((brightness(a),brightness(b)));return (y+.05)/(x+.05)
    # Distinguish deliberately dark Original / light V2 marks from fill.
    ink=[(x,y,p) for x,y,p in samples if contrast(fill,p)>=2.0 and sum((a-b)**2 for a,b in zip(fill,p))>=35**2]
    box=[min(x for x,y,p in ink),min(y for x,y,p in ink),
         max(x for x,y,p in ink),max(y for x,y,p in ink)] if ink else None
    if state==0:
        assert not box,('Unchecked master has visible interior mark',coords,box,fill)
    else:
        assert box,('Selected master missing visible mark',state,coords,fill)
        bw=box[2]-box[0]+1;bh=box[3]-box[1]+1
        assert bw>=round(cw*4/16) and bh>=max(1,round(ch*1/16)),('Mark clipped/narrow',state,box)
        assert abs((box[0]+box[2])/2-(cw-1)/2)<=cw*.19 and abs((box[1]+box[3])/2-(ch-1)/2)<=ch*.19,('Mark off center',state,box)
        if state==2:assert bw>=2*bh,('Mixed mark must be horizontal dash',box)
        else:assert bh>=max(3,round(ch*3/16)) and bw<3*bh,('Checked mark must not be a dash',box)
    return {'native_window_png':image_path.name,'uia_rect_in_png':coords,'control_pixels':[cw,ch],
            'dominant_fill':fill,'interior_mark_bbox':box,'interior_mark_pixels':len(ink),
            'peak_mark_fill_contrast':max((contrast(fill,p) for _,_,p in ink),default=None)}

def run(exe,out):
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Exact-package UIA QA requires disposable hosted Windows')
    commit,sha=require_expected_receipt(exe,(None,None));out.mkdir(parents=True,exist_ok=True)
    report={'source_commit':commit,'portable_sha256':sha,'preflight':preflight(),'license':ATTRIBUTION,'cases':{}}
    write_json(out/'run-notes.json',report)
    if report['preflight']['status']!='eligible':
        raise RuntimeError('Licensed external fixture unavailable; mixed actual media confirmation not verified: '+str(report['preflight']))
    desk=Desktop(backend='uia');user32=ctypes.windll.user32;prior=screen_mode(prefer_large=True)
    taskbar=user32.FindWindowW('Shell_TrayWnd',None);hide=bool(taskbar and user32.IsWindowVisible(taskbar))
    if hide:user32.ShowWindow(taskbar,0)
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-v061-mixed-',ignore_cleanup_errors=True) as outer, running_fixture() as server:
            origin=f'http://127.0.0.1:{server.server_port}'
            entries=[origin+'/archive.zip',PAGE,origin+'/tone.wav',UNAVAILABLE,'ftp://invalid.example/not-a-download','https://',origin+'/archive.zip',origin+'/signed.zip?token=qa-fixture-a',origin+'/signed.zip?token=qa-fixture-b']
            for interface in ('original','v2'):
                with server.state_lock:server.events.clear()
                evidence=out/interface;evidence.mkdir(exist_ok=True);profile=Path(outer)/interface;profile.mkdir()
                manifest=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact uninstrumented v0.6.1 Windows portable; mixed authorized media/direct review')
                cfg,db,download=seed(profile,interface)
                other=profile/'Explicit destination';other.mkdir()
                env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
                proc=None;case=report['cases'].setdefault(interface,{'status':'started'})
                try:
                    proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                    w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'Native app window absent',35)
                    pick(w,'All downloads',('Button',),True,25)
                    if user32.GetSystemMetrics(0)>=1440 and user32.GetSystemMetrics(1)>=900:assert user32.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,0x04)
                    def shot(name):
                        r=w.rectangle();mouse.move(coords=(max(0,r.left-3),max(0,r.top-3)));time.sleep(.12)
                        p=evidence/(name+'.png');im=w.capture_as_image().convert('RGB');assert not all(a==b for a,b in im.getextrema()),'Blank capture';im.save(p)
                        manifest.add_window(p,w,interface+' '+name,'classic','en');manifest.flush()
                    def paste_draft():
                        focus_native(w,'Add URL');send_keys('{ENTER}',pause=.12)
                        # In exact P7 the V2 failure capture showed a completely empty
                        # Edit after the paste (Original's same test passed all five
                        # outputs). Verify clipboard and focused native Edit rather
                        # than retrying a classification that never received input.
                        expected='\n'.join(entries)
                        copied='\r\n'.join(entries)
                        receipts=case.setdefault('paste_attempts',[])
                        def readback():
                            edit=element_visible(w,'Links',('Edit',))
                            if edit is None:return None
                            return edit.iface_value.CurrentValue.replace('\r\n','\n').replace('\r','\n')
                        for attempt in range(2):
                            assert_no_admission(db,download,server)
                            assert readback()=='','Refusing to paste into a nonempty or unknown draft'
                            clipboard(w,copied)
                            def clipboard_exact():
                                win32clipboard.OpenClipboard(w.handle)
                                try:return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)==copied
                                finally:win32clipboard.CloseClipboard()
                            assert wait(clipboard_exact,'Clipboard did not retain exact mixed input',5)
                            field=focus_native(w,'Links',('Edit',))
                            assert field.iface_value.CurrentValue=='','Draft no longer empty at paste'
                            send_keys('^v',pause=.12)
                            deadline=time.monotonic()+4
                            value=readback()
                            while value!=expected and time.monotonic()<deadline:
                                time.sleep(.2);value=readback()
                            receipts.append({'attempt':attempt+1,'clipboard_exact':True,'actual_keyboard_focus':True,'readback_exact':value==expected,'empty':value==''})
                            assert_no_admission(db,download,server)
                            if value==expected:return
                            assert value=='','Native Edit paste did not reproduce exact draft; refusing any ambiguous repeat: '+repr(value)
                        raise AssertionError('Mixed input remained empty after two verified focused paste attempts')
                    def activate(label):
                        focus_native(w,label);send_keys('{ENTER}',pause=.12)
                    def enter_mixed_review():
                        # Final exact P14 failure screenshot retained the same
                        # eligible nine-line draft and enabled footer after the
                        # verified native Enter; no network/data admission.
                        # Retry only once by actual pointer, after EVERY
                        # observed state proves the same unconfirmed draft.
                        name='Review files and media'
                        expected='\n'.join(entries)
                        def state():
                            assert_no_admission(db,download,server)
                            if element_visible(w,'Review 6 items',('Text','Heading','Group')) is not None:return 'review'
                            field=element_visible(w,'Links',('Edit',))
                            action=element_visible(w,name,('Button',))
                            summary=element_visible(w,'6 ready to review',('Text','Group'),True)
                            if field is None or action is None or summary is None:return 'unknown'
                            try:
                                val=field.iface_value.CurrentValue.replace('\r\n','\n').replace('\r','\n')
                                if val!=expected or not action.is_enabled():return 'unknown'
                                return 'draft'
                            except Exception:return 'unknown'
                        action=focus_native(w,name)
                        recovery_eligible=state()=='draft'
                        assert action.element_info.element.CurrentHasKeyboardFocus and user32.GetForegroundWindow()==w.handle
                        receipts=case.setdefault('review_activation',[])
                        receipt={'activation':'keyboard Enter','name':action.window_text(),'actual_keyboard_focus':True,'readbacks':[]}
                        receipts.append(receipt)
                        send_keys('{ENTER}',pause=.12)
                        until=time.monotonic()+7
                        while time.monotonic()<until:
                            observed=state();receipt['readbacks'].append(observed)
                            if observed=='review':return
                            time.sleep(.25)
                        if not recovery_eligible or not receipt['readbacks'] or any(s!='draft' for s in receipt['readbacks']):
                            wait(lambda:element_visible(w,'Review 6 items',('Text','Heading','Group')),'Unified mixed review missing; ambiguous state, no retry',30)
                            assert_no_admission(db,download,server);return
                        # Actual native target identity, not estimated visual
                        # coordinates or a second injected Enter. Abort on any
                        # uncertainty; the generic wait helper catches asserts.
                        point=None;target=None;hit_info=None
                        deadline=time.monotonic()+10
                        while time.monotonic()<deadline:
                            w.set_focus();assert user32.GetForegroundWindow()==w.handle
                            assert state()=='draft','Review transition or ambiguity prohibits repeat'
                            target=element_visible(w,name,('Button',))
                            if target is None or not target.is_enabled():
                                time.sleep(.25);continue
                            rect=target.rectangle();frame=w.rectangle()
                            if not (frame.left<=rect.left<rect.right<=frame.right and frame.top<=rect.top<rect.bottom<=frame.bottom):
                                time.sleep(.25);continue
                            center=((rect.left+rect.right)//2,(rect.top+rect.bottom)//2)
                            if win32gui.GetAncestor(win32gui.WindowFromPoint(center),2)!=w.handle:
                                time.sleep(.25);continue
                            try:
                                identity=tuple(target.element_info.element.GetRuntimeId())
                                hit=desk.from_point(*center)
                                hit_info={'name':hit.window_text(),'type':hit.element_info.control_type}
                                for _ in range(8):
                                    if not hit:break
                                    if tuple(hit.element_info.element.GetRuntimeId())==identity:
                                        point=center;break
                                    hit=hit.parent()
                            except Exception:pass
                            if point is not None:break
                            time.sleep(.25)
                        assert point is not None,'Exact native mixed review pointer hit-test failed'
                        assert state()=='draft' and user32.GetForegroundWindow()==w.handle
                        assert win32gui.GetAncestor(win32gui.WindowFromPoint(point),2)==w.handle
                        receipt['recovery']={'activation':'one verified physical click after continuously unchanged draft','point':list(point),'uia_hit':hit_info}
                        mouse.click(coords=point)
                        wait(lambda:element_visible(w,'Review 6 items',('Text','Heading','Group')),'Unified mixed review missing after one exact pointer recovery',30)
                        assert_no_admission(db,download,server)
                    def review():
                        paste_draft()
                        wait(lambda:element_visible(w,'1 duplicate',('Text','Group'),True) or element_visible(w,'Duplicate',('Text','Group'),True),'Initial review did not identify duplicate link',12)
                        wait(lambda:element_visible(w,'1 unsupported',('Text','Group'),True) or element_visible(w,'Unsupported link',('Text','Group'),True),'FTP link was not identified as unsupported',12)
                        wait(lambda:element_visible(w,'1 invalid',('Text','Group'),True) or element_visible(w,'Invalid link',('Text','Group'),True),'Malformed HTTP(S) link was not separately identified',12)
                        shot('00-parse-duplicate-invalid-unsupported')
                        enter_mixed_review()
                        wait(lambda:element_visible(w,'Review 6 items',('Text','Heading','Group')),'Unified mixed review missing',30)
                        # Wait for the licensed item and available direct entries before
                        # evaluating the complete reviewed set. No payload admissions.
                        wait(lambda:any(c.is_visible() and c.is_enabled() and 'big buck bunny' in c.window_text().lower() for c in w.descendants(control_type='CheckBox')),'Resolved licensed video is not selectable',55)
                        wait(lambda:element_visible(w,'1 unavailable',('Text','Group','StatusBar'),True),'Unavailable resolver result was not counted separately',25)
                        # P7 warning identified only a count, while the actual blocker
                        # is the second selected signed.zip colliding with its sibling.
                        # Confirm the disabled unchecked discovery is not blamed.
                        counts=wait(lambda:element_visible(w,'4 ready · 1 needs a decision · 1 unavailable',('Text','Group','StatusBar'),True),'Separate collision/availability counts missing',30)
                        # P11 corrected the issue into a named, actionable button
                        # with separately isolated filename and translated reason.
                        # Require both exact parts from that SAME issue control
                        # and the associated adjacent Resolve/Exclude actions; a
                        # generic matching filename elsewhere is not evidence.
                        def collision_scope():
                            def scan():
                                normalize=lambda label:' '.join(str(label or '').split())
                                expected='6. signed.zip — Filename conflict'
                                controls=[c for c in w.descendants() if c.is_visible()]
                                labels=[]
                                for c in controls:
                                    if c.element_info.control_type!='Button':continue
                                    name=normalize(c.window_text())
                                    children=[normalize(x.window_text()) for x in c.descendants() if x.is_visible() and x.element_info.control_type in ('Text','DataItem')]
                                    parts=[x for x in children if x]
                                    if name==expected or ('6. signed.zip' in parts and 'Filename conflict' in parts):
                                        labels.append((c,name,parts))
                                if len(labels)!=1:return None
                                control,name,parts=labels[0];r=control.rectangle()
                                def same_row(label):
                                    matches=[x for x in controls if x.element_info.control_type=='Button' and normalize(x.window_text())==label and x.is_enabled()]
                                    # Generic DIV can disappear from the Windows
                                    # AX hierarchy. Require actual overlap in
                                    # the same issue row rather than accept an
                                    # unrelated inspector or row-menu action.
                                    matches=[x for x in matches if min(x.rectangle().bottom,r.bottom)>max(x.rectangle().top,r.top) and r.right<=x.rectangle().left+3]
                                    return matches[0] if len(matches)==1 else None
                                resolve=same_row('Resolve conflict');exclude=same_row('Exclude this item')
                                if resolve is None or exclude is None:return None
                                # Both siblings with identical filenames must
                                # still be explicitly checked; ordinal six is
                                # identified above, not inferred from list focus.
                                signed=[x for x in controls if x.element_info.control_type=='CheckBox' and normalize(x.window_text())=='Select signed.zip']
                                if len(signed)!=2 or not all(x.is_enabled() and x.get_toggle_state()==1 for x in signed):return None
                                rect=lambda x:[x.rectangle().left,x.rectangle().top,x.rectangle().right,x.rectangle().bottom]
                                return {'blocker':expected,'button_name':name,'children':parts,'issue_bounds':rect(control),'resolve_bounds':rect(resolve),'exclude_bounds':rect(exclude),'checked_signed_boxes':2}
                            return read_uia(scan)
                        problem=wait(collision_scope,'Actual selected filename collision not identified in one issue action row',15)
                        failed=next(c for c in w.descendants(control_type='CheckBox') if 'nonexistent' in c.window_text().lower())
                        assert not failed.is_enabled() and failed.get_toggle_state()==0
                        button=native_control(w,'Download 5 now',('Button',));assert not button.is_enabled()
                        case.setdefault('decision_receipts',[]).append({'header':counts.window_text(),**problem,'unchecked_unavailable':failed.window_text(),'confirmation_disabled':True})
                    def destination_value():
                        edit=element_visible(w,'Save to',('Edit',))
                        return edit.iface_value.CurrentValue if edit is not None else None
                    def assert_destination():
                        value=destination_value()
                        assert value is not None and Path(value).resolve()==other.resolve(),'Explicit destination not reflected by native Edit: '+repr(value)
                    def choose_destination():
                        # P7 recheck showed default path BEFORE admission. The
                        # old routine changed clipboard AFTER focus and didn't
                        # verify text. Reacquire actual focus after setting
                        # clipboard, then verify the exact edit before blurring.
                        expected=str(other)
                        initial=destination_value()
                        assert initial is not None,'Cannot read current destination'
                        receipts=case.setdefault('destination_receipts',[])
                        def clipboard_exact():
                            win32clipboard.OpenClipboard(w.handle)
                            try:return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)==expected
                            finally:win32clipboard.CloseClipboard()
                        for attempt in range(2):
                            assert_no_admission(db,download,server)
                            assert destination_value()==initial,'Refusing to overwrite an unexpected edited destination'
                            clipboard(w,expected)
                            assert wait(clipboard_exact,'Clipboard did not retain explicit destination',5)
                            field=focus_native(w,'Save to',('Edit',))
                            assert field.iface_value.CurrentValue==initial
                            send_keys('^a^v',pause=.12)
                            deadline=time.monotonic()+4
                            value=destination_value()
                            while value!=expected and time.monotonic()<deadline:
                                time.sleep(.2);value=destination_value()
                            receipt={'attempt':attempt+1,'clipboard_exact':True,'actual_keyboard_focus':True,'exact_input':value==expected,'unchanged':value==initial}
                            receipts.append(receipt)
                            if value==expected:
                                send_keys('{TAB}',pause=.12)
                                assert_destination()
                                receipt.update({'exact_after_blur':True,'path':expected})
                                assert_no_admission(db,download,server)
                                return
                            assert value==initial,'Destination edit changed unexpectedly; refusing repeated input: '+repr(value)
                        raise AssertionError('Explicit destination remained unchanged after two verified focused paste attempts')
                    def open_disclosure(label, child):
                        # A fresh review reuses the panel and may preserve its
                        # disclosure state. P3 Original verified all outputs;
                        # V2 retry focused an already-open summary, then closed
                        # it because Existing files was outside the viewport.
                        # Probe real scrollable child focus, not is_visible().
                        receipts=case.setdefault('disclosure_receipts',[])
                        def record(action,state=None):
                            receipts.append({'label':label,'child':child,'action':action,'uia_expand_collapse':state})
                        def focus_child(timeout):
                            try:
                                return focus_native(w,child,('ComboBox','Button'),timeout)
                            except AssertionError as exc:
                                if str(exc)!='Native accessible control not exposed: '+child:
                                    raise
                                return None
                        summary_kinds=('Button','Group','Text','Custom','TreeItem')
                        def focus_summary():
                            summary=focus_native(w,label,summary_kinds)
                            try:
                                state=int(summary.iface_expand_collapse.CurrentExpandCollapseState)
                                return state if state in (0,1) else None
                            except Exception:
                                return None
                        def activate_summary():
                            focus_native(w,label,summary_kinds)
                            send_keys('{ENTER}',pause=.12)
                        return reveal_disclosure(focus_child,focus_summary,activate_summary,record)
                    def choose_keep_names():
                        activate('Resolve conflict')
                        wait(lambda:element_visible(w,'Keep both filenames',('Button',)),'Selected collision inspector did not expose keep-both action',12)
                        activate('Keep both filenames')
                        counts=wait(lambda:element_visible(w,'5 selected · 1 unavailable',('Text','Group','StatusBar'),True),'Unrelated unavailable item blocked valid selections',15)
                        decision_text=counts.window_text();case.setdefault('decision_resolved',[]).append(decision_text)
                        focus_native(w,'Download 5 now',timeout=25)
                        assert_no_admission(db,download,server)
                    def inspect_video():
                        # Click the visible row body, not the independent checkbox.
                        box=next(c for c in w.descendants(control_type='CheckBox') if 'big buck bunny' in c.window_text().lower() and c.is_visible())
                        assert box.get_toggle_state()==1
                        r=box.rectangle()
                        mouse.click(coords=(r.right+84,(r.top+r.bottom)//2))
                        wait(lambda:element_visible(w,'Edit output',('Text','Group')),'Focused video output inspector missing',8)
                        assert next(c for c in w.descendants(control_type='CheckBox') if 'big buck bunny' in c.window_text().lower() and c.is_visible()).get_toggle_state()==1
                    r=w.rectangle();movie=evidence/'mixed-review-cancel-confirm.mp4'
                    with record_region(movie,(r.left,r.top,r.width(),r.height())):
                        review();assert_no_admission(db,download,server);shot('01-reviewed-no-jobs')
                        # Retry unavailable discovery with no admission. The known
                        # missing Commons item must stay unselected and distinct
                        # from the two selected filename-conflict identities.
                        activate('Retry unavailable items')
                        def retry_settled():
                            action=element_visible(w,'Retry unavailable items',('Button',))
                            return element_visible(w,'4 ready · 1 needs a decision · 1 unavailable',('Text','Group','StatusBar'),True) if action is not None and action.is_enabled() else None
                        counts=wait(retry_settled,'Retry did not retain the five selected intentions and one failed discovery',65)
                        failed=next(c for c in w.descendants(control_type='CheckBox') if 'nonexistent' in c.window_text().lower())
                        assert not failed.is_enabled() and failed.get_toggle_state()==0
                        assert not native_control(w,'Download 5 now',('Button',)).is_enabled()
                        assert_no_admission(db,download,server);case['failed_discovery_retry']=counts.window_text();shot('01b-failed-discovery-retried')
                        choose_destination();assert not list(other.iterdir())
                        activate('Back to links');assert_no_admission(db,download,server);assert not list(other.iterdir())
                        send_keys('{ESC}',pause=.12)
                        wait(lambda:element_visible(w,'Add URL',('Button',)) and not element_visible(w,'Links',('Edit',)),'Cancel did not close Add URL',8)
                        assert_no_admission(db,download,server);case['cancellation']='pass'
                        case['original_review_attempts']=[]
                        planned=None
                        # The public publisher can temporarily withhold the
                        # bounded original-codec or representation probe. Retry
                        # only an explicitly unavailable original, from a fresh
                        # unconfirmed review, never a submitted transfer.
                        for attempt in range(1,4):
                            review();choose_destination();choose_keep_names();shot('01a-resolved-decision')
                            # P7 recheck showed the actual checked archive box in
                            # the visible first row, but UIA SetFocus left focus on
                            # the previously used native combo. This is a pointer
                            # selection test, not a keyboard-focus assertion. Use
                            # a freshly acquired exact visible checkbox and verify
                            # state, then click once and verify actual toggle
                            # (never repeat a toggle blindly).
                            def click_selection(label, before, after):
                                box=native_control(w,label,('CheckBox',))
                                assert box.is_enabled() and box.get_toggle_state()==before
                                box=element_visible(w,label,('CheckBox',))
                                assert box is not None and box.is_enabled() and box.get_toggle_state()==before
                                r=box.rectangle();frame=w.rectangle()
                                assert frame.left<=r.left<r.right<=frame.right and frame.top<=r.top<r.bottom<=frame.bottom
                                box.click_input()
                                def toggled():
                                    current=element_visible(w,label,('CheckBox',))
                                    return current is not None and current.get_toggle_state()==after
                                wait(toggled,'Exact checkbox did not toggle: '+label,8)
                            def capture_master(name,expected):
                                # Exact UIA state, geometry and pixels from the same
                                # normal packaged window before any admission.
                                master=native_control(w,'Select all available',('CheckBox',))
                                assert master.is_enabled() and master.get_toggle_state()==expected
                                rect=master.rectangle();frame=w.rectangle()
                                shot(name)
                                after=native_control(w,'Select all available',('CheckBox',))
                                assert after.get_toggle_state()==expected and after.rectangle()==rect
                                receipt=native_checkbox_pixels(evidence/(name+'.png'),frame,rect,expected)
                                receipt.update({'uia_toggle_state':expected,'semantic':['unchecked','checked','mixed'][expected],
                                                'window_dpi':user32.GetDpiForWindow(w.handle)})
                                case.setdefault('master_state_receipts',[]).append(receipt)
                                assert_no_admission(db,download,server);assert not list(other.iterdir())
                            # Reuse the initial five valid intentions; collect all
                            # three physical states on the first attempt only.
                            capture_states=not case.get('master_state_receipts')
                            if capture_states:capture_master('01c-master-checked',1)
                            click_selection('Select archive.zip',1,0)
                            master=native_control(w,'Select all available',('CheckBox',));assert master.get_toggle_state()==2
                            if capture_states:capture_master('01d-master-mixed',2)
                            click_selection('Select all available',2,1)
                            assert native_control(w,'Select archive.zip',('CheckBox',)).get_toggle_state()==1
                            assert native_control(w,'Select all available',('CheckBox',)).get_toggle_state()==1
                            if capture_states:
                                click_selection('Select all available',1,0)
                                assert native_control(w,'Select archive.zip',('CheckBox',)).get_toggle_state()==0
                                capture_master('01e-master-unchecked',0)
                                click_selection('Select all available',0,1)
                                assert native_control(w,'Select archive.zip',('CheckBox',)).get_toggle_state()==1
                                assert native_control(w,'Select all available',('CheckBox',)).get_toggle_state()==1
                            assert_no_admission(db,download,server)
                            # Native focus avoids clicking a clipped select
                            # through the V2 sticky footer.
                            inspect_video()
                            # Exact publisher original represented by actual OGV option.
                            # No shared media controls in a one-video/direct-file review.
                            if element_visible(w,'OGV 480p',('Button',)):
                                activate('OGV 480p')
                            else:
                                # The original-codec probe can legitimately be unavailable.
                                # Do not silently use a WEBM derivative; retry fresh review.
                                case['original_review_attempts'].append({'attempt':attempt,'status':'publisher original unavailable','detail':'No OGV 480p output choice'})
                                shot('02a-original-unavailable-attempt-'+str(attempt))
                                activate('Back to links');send_keys('{ESC}',pause=.12)
                                wait(lambda:element_visible(w,'Add URL',('Button',)) and not element_visible(w,'Links',('Edit',)),'Unavailable preview did not cancel cleanly',8)
                                assert_no_admission(db,download,server);assert not list(other.iterdir())
                                continue
                            assert not element_visible(w,'Preview selected formats',('Button',)), 'Manual preview must not be required'
                            assert_no_admission(db,download,server);assert not list(other.iterdir())
                            deadline=time.monotonic()+40;unavailable=None
                            while time.monotonic()<deadline:
                                planned=element_visible(w,'Big buck bunny ecu.ogv',('Text','DataItem','Group'),True)
                                if planned is not None:break
                                derivative=element_visible(w,'Big buck bunny ecu.webm',('Text','DataItem','Group'),True)
                                assert derivative is None,'Original preference silently planned a derivative; refusing admission'
                                unavailable=element_visible(w,'original representation is unavailable',('Text','DataItem','Group'),True)
                                if unavailable is not None:break
                                frame=w.rectangle();mouse.scroll(coords=(frame.left+frame.width()//2,frame.top+frame.height()*2//3),wheel_dist=-4);time.sleep(.25)
                            assert_no_admission(db,download,server);assert not list(other.iterdir())
                            if planned is not None:
                                case['original_review_attempts'].append({'attempt':attempt,'status':'exact publisher original planned','detail':planned.window_text()})
                                break
                            assert unavailable is not None,'Explicit Original selection not proven: no exact publisher plan or honest unavailable state; refusing admission'
                            case['original_review_attempts'].append({'attempt':attempt,'status':'publisher original unavailable','detail':unavailable.window_text()})
                            shot('02a-original-unavailable-attempt-'+str(attempt))
                            activate('Back to links');send_keys('{ESC}',pause=.12)
                            wait(lambda:element_visible(w,'Add URL',('Button',)) and not element_visible(w,'Links',('Edit',)),'Unavailable preview did not cancel cleanly',8)
                            assert_no_admission(db,download,server);assert not list(other.iterdir())
                        assert planned is not None,'External publisher original unavailable after three pre-admission reviews; mixed actual media confirmation not verified'
                        assert {r['uia_toggle_state'] for r in case.get('master_state_receipts',[])}=={0,1,2},'Missing real packaged master checkbox state evidence'
                        case['planned_media_output']=planned.window_text()
                        assert_destination()
                        shot('02a-original-output-preview')
                        native_control(w,'Download 5 now',('Button',),40)
                        assert_no_admission(db,download,server);assert not list(other.iterdir());shot('02-final-confirmation')
                        assert_destination()
                        # The prior exact binary's before/timeout screenshots both
                        # show the unchanged enabled confirmation with zero history
                        # after UIA SetFocus + injected Enter. Do not retry an
                        # ambiguous admission. In this focused native mouse test,
                        # reacquire the visible exact enabled button, verify its
                        # rectangle and foreground window, then click once.
                        button=native_control(w,'Download 5 now',('Button',),25)
                        rect=button.rectangle();frame=w.rectangle()
                        assert button.is_enabled() and button.is_visible()
                        assert frame.left<=rect.left<rect.right<=frame.right and frame.top<=rect.top<rect.bottom<=frame.bottom
                        center=((rect.left+rect.right)//2,(rect.top+rect.bottom)//2)
                        w.set_focus();assert user32.GetForegroundWindow()==w.handle
                        # UIA center hit check is recorded, not silently trusted
                        # as a click acknowledgement.
                        try:
                            over=desk.from_point(*center)
                            hit={'name':over.window_text(),'type':over.element_info.control_type}
                        except Exception as exc:hit={'uia_hit_unavailable':str(exc)}
                        case['confirmation_activation']={'method':'single native pointer click','label':button.window_text(),'point':center,'rect':[rect.left,rect.top,rect.right,rect.bottom],'uia_hit':hit}
                        assert_no_admission(db,download,server);assert not list(other.iterdir())
                        mouse.click(coords=center)
                        trace=[];case['transitions']=trace
                        def complete():
                            rows=read_shared_json(db)['items']
                            observed=[(row.get('id'),row.get('status'),row.get('downloaded')) for row in rows]
                            if not trace or trace[-1]!=observed:
                                trace.append(observed)
                                case['latest_rows']=[{'id':row.get('id'),'status':row.get('status'),'downloaded':row.get('downloaded'),'url':row.get('url'),'error':row.get('error')} for row in rows]
                            if len(rows)>5:raise AssertionError('Multiple jobs from one confirmation')
                            if len(rows)==5 and all(row['status']=='completed' for row in rows):return rows
                            return None
                        # First prove actual acceptance; if it is absent, capture current
                        # button/status/UI and DB state rather than a blind second click.
                        def acknowledged():
                            rows=read_shared_json(db)['items']
                            complete()
                            return len(rows)>0 or element_visible(w,'downloads accepted',('Text','Group','StatusBar'),True)
                        wait(acknowledged,'Single confirmation showed no UI or history acknowledgement',20)
                        shot('02b-confirmation-acknowledged')
                        rows=wait(complete,'Five independently selected jobs did not finish',100)
                        assert all(len(sample)<=5 for sample in trace),'Transient duplicate history rows'
                        case['transitions']=trace
                        case['observed_output_rows']=[{'url':row['url'],'filename':Path(row['target']).name,'status':row['status']} for row in rows]
                        case['actual_outputs']=verify_outputs(rows,origin,other)
                        assert not list(download.iterdir()),'Explicit destination overridden'
                        activate('Close review')
                        wait(lambda:element_visible(w,'Add URL',('Button',)) and not element_visible(w,'Links',('Edit',)),'Review did not close after completion',8)
                        shot('03-completed-history')
                    assert movie.exists() and movie.stat().st_size>4096
                    case.update(status='pass',history_rows=len(rows),before_confirmation='zero rows, no direct payload',recording=movie.name,server_events=list(server.events))
                    # Verify durable selected IDs/file identity after a real restart.
                    ids={row['id'] for row in rows}
                    proc.terminate();proc.wait(timeout=12)
                    proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                    w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'Restarted mixed app absent',35)
                    pick(w,'All downloads',('Button',),True,25)
                    restored=wait(lambda:read_shared_json(db)['items'] if len(read_shared_json(db)['items'])==5 else None,'Five durable records missing after restart',25)
                    assert {row['id'] for row in restored}==ids
                    assert sorted(verify_outputs(restored,origin,other),key=lambda x:x['identity'])==sorted(case['actual_outputs'],key=lambda x:x['identity'])
                    assert not list(download.iterdir())
                    case['restart_exact_ids_and_hashes']=True
                    shot('04-restart-completed-history')
                except Exception as exc:
                    case.update(status='failed',error=str(exc),server_events=list(server.events))
                    try:
                        case['failure_history']=read_shared_json(db).get('items',[])
                        case['failure_destination_files']=[p.name for p in other.iterdir()]
                    except Exception as diagnostic:case['failure_diagnostic_error']=str(diagnostic)
                    write_json(out/'run-notes.json',report)
                    if 'w' in locals():
                        try:shot('failure')
                        except Exception:pass
                    raise
                finally:
                    if proc is not None and proc.poll() is None:proc.terminate();proc.wait(timeout=10)
                write_json(out/'run-notes.json',report)
    finally:
        if hide:user32.ShowWindow(taskbar,5)
        if prior:
            try:win32api.ChangeDisplaySettings(prior,0)
            except Exception:pass

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('exe',type=Path);p.add_argument('--out',required=True,type=Path);args=p.parse_args();run(args.exe.resolve(),args.out.resolve())
