"""Actual Windows package: licensed Wikimedia File page -> Add URL -> inline media -> explicit download.

Uses no seeded download records, no browser automation, no helper install, no
injected renderer code, no protected media, and no proxy override. Public clip:
(c) copyright Blender Foundation | www.bigbuckbunny.org, CC BY 3.0.
"""
import argparse
import ctypes
from hashlib import sha1,sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pywinauto import Desktop,mouse
from pywinauto.keyboard import send_keys
import win32api
import win32clipboard
import win32con
import pywintypes
from windows_design_v2_qa import click,clipboard,pick,screen_mode,wait
from windows_portable_capture import NativeManifest,require_expected_receipt,record_region,write_json
from windows_next_mediajobs_qa import read_shared_json,actual_tool,run_tool
from native_uia_retry import read_uia

PAGE='https://commons.wikimedia.org/wiki/File:Big_buck_bunny_ecu.ogv'
SOURCE='https://upload.wikimedia.org/wikipedia/commons/c/c4/Big_buck_bunny_ecu.ogv'
SIZE=285750
PUBLISHER_SHA1='31d8175d99a5089cb4e42c26b216ea9888c30029'
ATTRIBUTION='(c) copyright Blender Foundation | www.bigbuckbunny.org; CC BY 3.0 https://creativecommons.org/licenses/by/3.0/'
CODEC_DETAIL='480p · OGV · theora · vorbis'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def preflight():
    # Keep configured network/security restrictions. The application rejects
    # environment proxies for guarded media; do not strip or bypass them.
    found=[k for k in ('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy') if os.environ.get(k)]
    if found: return {'status':'externally-restricted','reason':'Configured environment proxy; guarded public-media route intentionally unavailable','variables':found}
    opener=urllib.request.build_opener(NoRedirect())
    headers={'User-Agent':'YouWantDownload/0.6.0 (https://github.com/kavianpcx/You-Want-Download)','Accept-Encoding':'identity'}
    api='https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode({'action':'query','format':'json','formatversion':'2','prop':'imageinfo','iiprop':'url|size|sha1','iilimit':'1','titles':'File:Big buck bunny ecu.ogv'})
    try:
        # Metadata and HEAD only. Actual source bytes must be downloaded by
        # the exact packaged application after the visible confirmation.
        with opener.open(urllib.request.Request(api,headers=headers),timeout=15) as res:
            body=res.read((2<<20)+1)
            assert len(body)<=2<<20,'Oversized publisher metadata'
            page=json.loads(body)['query']['pages'][0]
            info=page['imageinfo'][0]
            assert page['pageid']==10095188 and page['title']=='File:Big buck bunny ecu.ogv'
            assert info['size']==SIZE and info['sha1']==PUBLISHER_SHA1,'Licensed source identity changed'
        with opener.open(urllib.request.Request(SOURCE,headers=headers,method='HEAD'),timeout=15) as res:
            assert res.status==200 and int(res.headers['Content-Length'])==SIZE,'Licensed source HEAD size changed'
    except (urllib.error.URLError,TimeoutError,OSError) as exc:
        # External unavailable is a limitation, not a successful live test.
        return {'status':'externally-unavailable','reason':str(exc)}
    return {'status':'eligible','publisher_size':SIZE,'publisher_sha1':PUBLISHER_SHA1}

def seed(profile,interface):
    downloads=profile/'Downloads';downloads.mkdir()
    cfg=profile/'Roaming'/'YouWantDownload';cfg.mkdir(parents=True)
    (cfg/'interface-design').write_text(interface+'\n',encoding='ascii')
    (cfg/'startup-choice-v1').write_text('dismissed\n',encoding='ascii')
    # The only state is an empty library plus the disposable destination.
    state={'items':[],'queues':[],'settings':{'concurrency':2,'segments':1,'downloadDirectory':str(downloads),'autoPaste':False,'networkMode':'system','proxyUrl':''}}
    db=cfg/'downloads.json';db.write_text(json.dumps(state),encoding='utf-8')
    return cfg,db,downloads

def element_visible(w,label,kinds=('Text','DataItem','Heading','Group'),fragment=False):
    def scan():
        for c in w.descendants():
            if c.element_info.control_type not in kinds or not c.is_visible(): continue
            name=c.window_text()
            if name==label or fragment and label in name: return c
        return None
    return read_uia(scan)

def native_control(w,label,kinds=('Button',),timeout=15):
    # WebView2 accessibility can exclude controls below the visible scroll
    # container. Scroll using UIA ScrollItem or bounded ordinary wheel input.
    def find():
        return read_uia(lambda:next((c for c in w.descendants() if c.element_info.control_type in kinds and c.window_text()==label),None))
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        c=find()
        if c is not None:
            try:c.iface_scroll_item.ScrollIntoView()
            except Exception:pass
            frame=w.rectangle();r=c.rectangle()
            if c.is_visible() and r.top>=frame.top and r.bottom<=frame.bottom:return c
            direction=3 if r.top<frame.top else -3
        else:direction=-3
        frame=w.rectangle()
        mouse.scroll(coords=(frame.left+frame.width()*3//4,frame.top+frame.height()*2//3),wheel_dist=direction)
        time.sleep(.25)
    raise AssertionError('Native accessible control not exposed: '+label)

def focus_native(w,label,kinds=('Button',),timeout=12):
    # A resize or ScrollIntoView can move the native coordinates between
    # discovery and click_input. Verify actual keyboard focus in the exact
    # native control and active HWND, not stale screen coordinates.
    w.set_focus()
    target=native_control(w,label,kinds,timeout)
    assert target.is_enabled(),'Native control disabled: '+label
    target.set_focus()
    def focused():
        c=element_visible(w,label,kinds)
        return c if c is not None and c.is_enabled() and c.element_info.element.CurrentHasKeyboardFocus and ctypes.windll.user32.GetForegroundWindow()==w.handle else None
    return wait(focused,'Exact native keyboard focus missing: '+label,8)

def paste_media_link(w,db,download,case):
    """Paste using the real focused Edit; one retry only for a proven empty field.

    UIA may replace the Edit immediately on classification. The actual
    transition is accepted as evidence too; never repaste once text is
    present, classification begins, admission occurs, or readback is unknown.
    """
    attempts=case.setdefault('paste_attempts',[])
    def inspect():
        transition=element_visible(w,'Edit link',('Button',))
        if transition is not None:
            return {'state':'inline-review'}
        edit=element_visible(w,'Links',('Edit',))
        if edit is None:
            return {'state':'edit-unavailable'}
        try:
            value=edit.iface_value.CurrentValue
            return {'state':'edit','value':value}
        except Exception as exc:
            return {'state':'readback-unavailable','error':str(exc)}
    def no_admission():
        assert read_shared_json(db)['items']==[] and not list(download.iterdir()),'Analysis created an unconfirmed download'
    for attempt in range(2):
        no_admission()
        if attempt:
            before=inspect()
            assert before=={'state':'edit','value':''},'Retry forbidden: input no longer proven empty'
        receipt={'attempt':attempt+1}
        attempts.append(receipt)
        # Reacquire actual focus after setting the clipboard; the native
        # clipboard owner must not be confused with the focused WebView Edit.
        clipboard(w,PAGE)
        def copied_value():
            win32clipboard.OpenClipboard(w.handle)
            try:return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)==PAGE
            finally:win32clipboard.CloseClipboard()
        assert wait(copied_value,'Clipboard did not retain the exact licensed page URL',5)
        receipt['clipboard_exact']=True
        field=focus_native(w,'Links',('Edit',))
        if attempt:
            assert field.iface_value.CurrentValue=='','Retry forbidden: focused input no longer empty'
        receipt['actual_keyboard_focus']=True
        send_keys('^v',pause=.12)
        deadline=time.monotonic()+4
        state=inspect()
        while state.get('state')!='inline-review' and state.get('value')!=PAGE and time.monotonic()<deadline:
            time.sleep(.20)
            state=inspect()
        receipt['readback']=state
        no_admission()
        if state.get('state')=='inline-review' or state.get('value')==PAGE:
            return
        assert state=={'state':'edit','value':''},'Pasted URL not verified; refusing repeat with nonempty or unknown input: '+repr(state)
    raise AssertionError('Native Paste links remained demonstrably empty after two focused clipboard attempts')

def open_inline_media_review(w,db,download,case):
    """Wait for asynchronous link classification, not a stale fallback label.

    The pasted Edit value can be available before the debounced classification
    exposes the selected-media action. Never guess a legacy Continue control
    or activate a download to compensate. One verified action only.
    """
    def classified():
        if element_visible(w,'Edit link',('Button',)) is not None:
            return 'inline'
        action=element_visible(w,'Configure selected media',('Button',))
        if action is not None and action.is_enabled():
            return 'configure'
        return None
    state=wait(classified,'Pasted link did not expose a classified media review action',30)
    assert read_shared_json(db)['items']==[] and not list(download.iterdir()),'Classification created an unconfirmed download'
    case['classification_state']=state
    if state=='configure':
        action=focus_native(w,'Configure selected media')
        case['classification_action']={'name':action.window_text(),'actual_keyboard_focus':True}
        send_keys('{ENTER}',pause=.12)
    wait(lambda:element_visible(w,'Edit link',('Button',)),
         'Pasted media link did not transition within the Add URL dialog',30)
    assert read_shared_json(db)['items']==[] and not list(download.iterdir()),'Media inspection created an unconfirmed download'

def select_original(w,case):
    # Select the actual publisher OGV representation, not a generic Original
    # preference alias. Its explicit label and codec detail are known from
    # the licensed source. The durable URL, size, hash and codec gates below
    # independently establish that this option was the publisher original.
    native_control(w,'Technical details',('Button','Group','Text','Custom','TreeItem'),15).click_input()
    native_control(w,'Choose exact stream',('Button',),15).click_input()
    combo=native_control(w,'Exact stream',('ComboBox','Button'),15)
    combo.click_input();time.sleep(.20)
    kinds=('ListItem','MenuItem','Text')
    visible=element_visible(w,'OGV 480p',kinds) or element_visible(w,'Recommended · OGV 480p',kinds)
    receipt=case.setdefault('original_format_selection',{})
    if visible is not None:
        receipt.update(method='explicit accessible OGV option',label=visible.window_text())
        visible.click_input()
    else:
        # Some native select popups expose no UIA ListItems. Traverse only
        # actual options with keyboard, never choose by ordinal alone.
        receipt['method']='native select keyboard traversal with exact representation detail'
        for i in range(4):
            if i:
                combo=native_control(w,'Exact stream',('ComboBox','Button'),5)
                combo.click_input()
            send_keys('{HOME}'+'{DOWN}'*i+'{ENTER}',pause=.12);time.sleep(.20)
            if element_visible(w,CODEC_DETAIL,fragment=True):
                receipt['keyboard_option_index']=i
                break
    def visible_codec():
        detail=element_visible(w,CODEC_DETAIL,fragment=True)
        if detail is not None:return detail
        r=w.rectangle();mouse.scroll(coords=(r.left+r.width()*3//4,r.top+r.height()*2//3),wheel_dist=-2)
        return None
    detail=wait(visible_codec,'Original OGV representation with exact Theora/Vorbis detail not selected',12)
    receipt['visible_representation_detail']=detail.window_text()
    return detail

def run(exe,out,held_mode=False):
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Exact-package UIA QA requires disposable hosted Windows')
    commit,sha=require_expected_receipt(exe,(None,None));out.mkdir(parents=True,exist_ok=True)
    report={'held_mode':held_mode,'source_commit':commit,'portable_sha256':sha,'method':'Actual packaged native UIA: paste licensed Commons File page into ordinary Add URL, verify inline media configuration; select original Theora/Vorbis; explicitly activate the focused Download now button by keyboard; independently verify one durable completed protected history row and actual output bytes. No seeded media jobs or alternate source.','source_page':PAGE,'source_file':SOURCE,'license':ATTRIBUTION,'preflight':preflight(),'cases':{}}
    write_json(out/'run-notes.json',report)
    if report['preflight']['status']!='eligible':
        print('UNVERIFIED:',report['preflight']);return
    ffprobe,_=actual_tool('ffprobe')
    user32=ctypes.windll.user32;desk=Desktop(backend='uia');prior=screen_mode(prefer_large=True)
    taskbar=user32.FindWindowW('Shell_TrayWnd',None);hide=bool(taskbar and user32.IsWindowVisible(taskbar))
    if hide:user32.ShowWindow(taskbar,0)
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-wiki-native-',ignore_cleanup_errors=True) as outer:
            for interface in ('original','v2'):
                evidence=out/interface;evidence.mkdir(exist_ok=True)
                manifest=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact uninstrumented v0.6.0 Windows portable; public licensed Wikimedia media page')
                profile=Path(outer)/interface;profile.mkdir()
                cfg,db,download=seed(profile,interface)
                env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
                proc=None;case=report['cases'].setdefault(interface,{'status':'started'})
                try:
                    proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                    w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'Native app window absent',35)
                    pick(w,'All downloads',('Button',),True,25)
                    if user32.GetSystemMetrics(0)>=1440 and user32.GetSystemMetrics(1)>=900:
                        assert user32.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,0x04)
                    # P9 V2 stayed on All downloads after the sidebar
                    # pointer click immediately following a window resize.
                    # Ordinary Add URL is the primary entry, not a detour via Media.
                    nav=focus_native(w,'Add URL')
                    case['add_url_focus']={'name':nav.window_text(),'rectangle':str(nav.rectangle()),'actual_keyboard_focus':True}
                    send_keys('{ENTER}',pause=.12)
                    field=focus_native(w,'Links',('Edit',))
                    case['media_navigation']='pass'
                    def shot(name):
                        w.set_focus();r=w.rectangle();mouse.move(coords=(max(0,r.left-3),max(0,r.top-3)));time.sleep(.15)
                        p=evidence/(name+'.png');im=w.capture_as_image().convert('RGB');assert im.getbbox() and not all(a==b for a,b in im.getextrema()),'Blank capture';im.save(p)
                        manifest.add_window(p,w,interface+' '+name,'classic','en');manifest.flush()
                    shot('01-ordinary-add-url')
                    assert read_shared_json(db)['items']==[]
                    r=w.rectangle();movie=evidence/'02-inspect-select-confirm.mp4'
                    with record_region(movie,(r.left,r.top,r.width(),r.height())):
                        paste_media_link(w,db,download,case)
                        open_inline_media_review(w,db,download,case)
                        case['inline_media_review']='pass'
                        # P13's visible explicit publisher file choice is not
                        # a recommendation alias, and must select before any
                        # advanced selector can change the representation.
                        original=wait(lambda:element_visible(w,'Keep original file',('RadioButton','Button'),True),'Actual publisher original choice not presented',25)
                        original_name=original.window_text()
                        assert 'OGV' in original_name and ('KB' in original_name or 'B' in original_name),original_name
                        original=focus_native(w,original_name,('RadioButton','Button'),12)
                        send_keys('{SPACE}',pause=.12)
                        output_name=wait(lambda:element_visible(w,'Big buck bunny ecu.ogv',('Text',)),'Publisher choice did not produce expected OGV filename',12)
                        case['actual_visible_original_choice']={'label':original_name,'filename':output_name.window_text(),'explicit_keyboard_selection':True}
                        assert read_shared_json(db)['items']==[] and not list(download.iterdir())
                        shot('02-keep-original-choice-no-jobs')
                        details=wait(lambda:element_visible(w,'More options',('Button','Group','Text','Custom','TreeItem')),'Actual source did not expose advanced stream disclosure',45)
                        details.click_input()
                        select_original(w,case)
                        persisted=read_shared_json(db)
                        assert persisted['items']==[] and not list(download.iterdir()),'Analysis/format selection created unconfirmed transfer'
                        # This disposable profile explicitly selects the
                        # supported System default direct route. Do not clear
                        # or override a real proxy/adapter policy to pass QA.
                        routing=persisted['settings']
                        case['preconfirmation_route']={'networkMode':routing.get('networkMode'),'proxyConfigured':bool(routing.get('proxyUrl')),'interfaces':routing.get('interfaces') or []}
                        assert routing.get('networkMode')=='system' and not routing.get('proxyUrl') and not routing.get('interfaces'),'Invalid fixture route before confirmation'
                        assert not any(os.environ.get(k) for k in ('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy')),'Environment route no longer matches eligible preflight'
                        shot('03-exact-original-review')
                        # In P7 the initial button was at y~860; ScrollIntoView
                        # moved it to y~466, but the mouse click still landed
                        # at the old coordinate. Use one actual keyboard
                        # activation of the verified focused UIA button, never
                        # a guessed coordinate or a duplicate click/retry.
                        w.set_focus()
                        if held_mode:
                            trigger=native_control(w,'Choose download timing',('Button','Group','Text','Custom','TreeItem'))
                            trigger.click_input()
                            focus_native(w,'Add to list');send_keys('{ENTER}',pause=.12)
                        label='Add to list' if held_mode else 'Download now'
                        action=focus_native(w,label)
                        case['confirmation_focus']={'name':action.window_text(),'rectangle':str(action.rectangle()),'actual_keyboard_focus':True}
                        assert read_shared_json(db)['items']==[] and not list(download.iterdir()),'Focus itself created an unconfirmed download'
                        send_keys('{ENTER}',pause=.12)
                        if held_mode:
                            held=wait(lambda:next((x for x in read_shared_json(db)['items'] if x.get('status')=='held' and x.get('deferredMedia')),None),'Durable deferred media plan absent',15)
                            assert len(read_shared_json(db)['items'])==1 and held.get('queueHeld') and held.get('downloaded',0)==0 and not list(download.iterdir()),'Held plan reserved or transferred data'
                            case['held_id']=held['id'];case['held_status']=held['status'];shot('05-held-before-restart')
                            proc.terminate();proc.wait(timeout=10)
                            proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                            w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'Native app window absent after held restart',35)
                            pick(w,'All downloads',('Button',),True,25)
                            time.sleep(2)
                            restored=read_shared_json(db)['items']
                            assert len(restored)==1 and restored[0]['id']==held['id'] and restored[0]['status']=='held' and restored[0].get('downloaded',0)==0 and not list(download.iterdir()),'Delayed media automatically started or changed identity'
                            case['held_restart_zero_output']=True;shot('06-held-after-restart')
                            focus_native(w,'Start '+held['fileName']);send_keys('{ENTER}',pause=.12)
                        # Wait for the durable application receipt, not a progress animation.
                        # Log the actual observed transitions without changing their meaning.
                        trace=case.setdefault('submission_trace',[])
                        def completed():
                            rows=read_shared_json(db)['items']
                            sample=[{key:r.get(key) for key in ('id','fileName','status','error','downloaded','total','expectedMediaBytes')} for r in rows]
                            if not trace or trace[-1]!=sample:trace.append(sample)
                            if len(rows)>1:raise AssertionError('Multiple download entries from one confirmation')
                            if not rows:return None
                            row=rows[0]
                            if held_mode:
                                assert row['id']==case['held_id'],'Delayed media produced another history record'
                                if row['status']=='held' and str(row.get('error','')).startswith('Needs review'):
                                    return row
                            if row['status']=='error':raise RuntimeError('Actual media transfer failed: '+str(row.get('error','unknown')))
                            return row if row['status']=='completed' else None
                        end=time.monotonic()+80;row=None
                        while time.monotonic()<end:
                            try:row=completed()
                            except (OSError,json.JSONDecodeError,pywintypes.error):row=None
                            if row is not None:break
                            time.sleep(.15)
                        assert row is not None,'Confirmed media transfer did not complete'
                        if held_mode and row['status']=='held':
                            assert str(row.get('error','')).startswith('Needs review') and not list(download.iterdir()) and row.get('downloaded',0)==0
                            case.update(status='verified-needs-review',history_rows=1,explicit_confirmation=True,reason=row['error'],recording=movie.name)
                            shot('07-explicit-needs-review')
                            continue
                        output=Path(row['target'])
                        assert output.parent.resolve()==download.resolve() and output.is_file()
                        assert row['expectedMediaBytes']==SIZE and row['publicMedia'] and row['mediaIdentity'] and row['url']==SOURCE
                        assert row['downloaded']==SIZE and row['total']==SIZE and output.stat().st_size==SIZE
                        data=output.read_bytes();assert sha1(data).hexdigest()==PUBLISHER_SHA1,'Publisher original checksum mismatch'
                        assert output.suffix.lower()=='.ogv','Wrong representation container selected'
                        probe=json.loads(run_tool(ffprobe,'-v','error','-protocol_whitelist','file','-show_entries','stream=codec_name,codec_type','-of','json','-i',str(output)))
                        assert [(s['codec_type'],s['codec_name']) for s in probe['streams'] if s['codec_type'] in ('video','audio')]==[('video','theora'),('audio','vorbis')]
                        wait(lambda:element_visible(w,'Select '+output.name,('CheckBox',)) or element_visible(w,output.name,('Text','DataItem','ListItem','Group'),True),'Exact completed file not visible in Downloads history',15)
                        shot('04-completed-history-one-row')
                    assert movie.exists() and movie.stat().st_size>=4096,'Actual screen recording unavailable'
                    assert len(read_shared_json(db)['items'])==1,'Duplicate history entries'
                    case.update(status='pass',history_rows=1,actual_bytes=len(data),publisher_sha1=sha1(data).hexdigest(),actual_sha256=sha256(data).hexdigest(),codec_streams=probe['streams'],explicit_confirmation=True,recording=movie.name)
                except Exception as exc:
                    case.update(status='failed',error=str(exc))
                    # Preserve the actual durable post-click state and the
                    # visible text before teardown. For a still-open Media
                    # view scroll up to the status region with ordinary wheel
                    # input, because an admission error is shown there.
                    try:
                        case['failure_durable_rows']=[{key:r.get(key) for key in ('id','fileName','status','error','downloaded','total','publicMedia','expectedMediaBytes')} for r in read_shared_json(db)['items']]
                        case['failure_destination_files']=[p.name for p in download.iterdir()]
                    except Exception as detail:
                        case['failure_durable_read_error']=str(detail)
                    try:
                        shot('failure-visible-state')
                        if element_visible(w,'Download now',('Button',)) is not None:
                            frame=w.rectangle()
                            for _ in range(3):mouse.scroll(coords=(frame.left+frame.width()*3//4,frame.top+frame.height()*2//3),wheel_dist=4);time.sleep(.20)
                            shot('failure-media-status')
                        case['failure_uia_visible_text']=[(c.element_info.control_type,c.window_text()) for c in w.descendants() if c.is_visible() and c.window_text()][:180]
                    except Exception as detail:
                        case['failure_ui_read_error']=str(detail)
                    raise
                finally:
                    if proc is not None and proc.poll() is None:proc.terminate();proc.wait(timeout=10)
                    manifest.flush();write_json(out/'run-notes.json',report)
    finally:
        if hide:user32.ShowWindow(taskbar,5)
        if prior:win32api.ChangeDisplaySettings(prior,0)
        write_json(out/'run-notes.json',report)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('exe',type=Path);parser.add_argument('--out',required=True,type=Path);parser.add_argument('--held',action='store_true');args=parser.parse_args()
    run(args.exe.resolve(strict=True),args.out.resolve(),args.held)
