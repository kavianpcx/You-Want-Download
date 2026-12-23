"""Exact production package: Spotify public oEmbed metadata ONLY.

No account, Spotify payload, embedded player playback, cookie, DRM, or
third-party track substitution. No provider fixture or alternate source.
Official documented API: https://developer.spotify.com/documentation/embeds/tutorials/using-the-oembed-api
"""
import argparse,ctypes,json,os,subprocess,tempfile,time
from pathlib import Path
from urllib.parse import urlencode
from urllib.error import URLError,HTTPError
from pywinauto import Desktop,mouse
from pywinauto.keyboard import send_keys
import win32api,win32clipboard,win32con,win32gui
from windows_design_v2_qa import screen_mode,pick,wait,clipboard
from windows_next_wikimedia_qa import seed,element_visible,focus_native,native_control
from windows_next_mediajobs_qa import read_shared_json
from windows_portable_capture import NativeManifest,require_expected_receipt,write_json
from native_uia_retry import read_uia
from p11_native_artwork import get_json,image_from_url,actual_visible_art_match

PUBLIC={
 'track':'https://open.spotify.com/track/7qiZfU4dY1lWllzX7mPBI3',
 'album':'https://open.spotify.com/album/3T4tUhGYeRNVUGevb0wThu',
 'playlist':'https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M',
 'missing-track':'https://open.spotify.com/track/0000000000000000000000',
}
def preflight(url):
    try:
        d=get_json('https://open.spotify.com/oembed?'+urlencode({'url':url}))
    except HTTPError as exc:
        return {'status':'provider-http','code':exc.code},None
    except (URLError,TimeoutError,OSError) as exc:
        return {'status':'externally-unavailable','type':type(exc).__name__},None
    if d.get('provider_name')!='Spotify' or not d.get('title'):
        return {'status':'provider-metadata-unavailable'},None
    receipt={'status':'eligible','title':d['title'],'provider':'Spotify',
             'artist_reported':False,'duration_reported':False,'collection_count_reported':False,
             'artwork':{'reported':bool(d.get('thumbnail_url'))}}
    if not d.get('thumbnail_url'):return receipt,None
    try:
        art,meta=image_from_url(d['thumbnail_url'],'spotify')
        receipt['artwork'].update(status='eligible',**meta)
        return receipt,art
    except (ValueError,URLError,TimeoutError,OSError) as exc:
        receipt['artwork'].update(status='unavailable-or-unsupported',reason=type(exc).__name__)
        return receipt,None

def open_spotify_review(w,url,db,destination,case):
    """Retry a missed native Enter only if unchanged input is continuously proven.

    The first exact P14 production run left the selected metadata-only link in
    Add links despite verified footer focus and Enter. Never repeat an action
    after a transition, admission, unknown edit value or missing control.
    """
    label='Configure selected media'
    def no_jobs():
        assert read_shared_json(db)['items']==[] and not list(destination.iterdir()),'Unconfirmed metadata inspection admitted a download'
    def state():
        no_jobs()
        if element_visible(w,'Edit link',('Button',)) is not None:return 'inline'
        field=element_visible(w,'Links',('Edit',))
        action=element_visible(w,label,('Button',))
        row=element_visible(w,'Configure media',('Button',))
        if field is None or action is None or row is None:return 'unknown'
        try:
            if field.iface_value.CurrentValue!=url:return 'unknown'
            return 'configure' if action.is_enabled() and row.is_enabled() else 'unknown'
        except Exception:return 'unknown'
    def classified_now():
        if element_visible(w,'Edit link',('Button',)) is not None:return 'inline'
        action=element_visible(w,label,('Button',))
        return 'configure' if action is not None and action.is_enabled() else None
    classified=wait(classified_now,'Pasted link did not expose a classified media review action',30)
    case['classification_state']=classified
    no_jobs()
    if classified=='inline':return
    action=focus_native(w,label)
    # Retain the established initial activation contract. The stricter
    # row+URL proof is a prerequisite for recovery only.
    recovery_eligible=state()=='configure'
    assert action.element_info.element.CurrentHasKeyboardFocus and ctypes.windll.user32.GetForegroundWindow()==w.handle
    receipt=case['classification_action']={'name':action.window_text(),'actual_keyboard_focus':True,'activation':'keyboard Enter','readbacks':[]}
    send_keys('{ENTER}',pause=.12)
    until=time.monotonic()+7
    while time.monotonic()<until:
        observed=state();receipt['readbacks'].append(observed)
        if observed=='inline':return
        time.sleep(.25)
    # If UIA missed even one intermediate read or anything changed, do
    # not retry. The ordinary transition may still be in flight.
    if not recovery_eligible or not receipt['readbacks'] or any(s!='configure' for s in receipt['readbacks']):
        wait(lambda:element_visible(w,'Edit link',('Button',)),'Pasted media link did not transition; ambiguous state, no retry',30)
        no_jobs();return
    # Exact same public URL, both enabled configure actions, zero download
    # history/files at every read. One pointer action permitted after center
    # hit test against the actual native button's runtime identity and HWND.
    def pointer():
        w.set_focus()
        assert ctypes.windll.user32.GetForegroundWindow()==w.handle
        assert state()=='configure','Review transition or ambiguity prohibits repeat'
        target=element_visible(w,label,('Button',))
        if target is None or not target.is_enabled():return None
        rect=target.rectangle();frame=w.rectangle()
        if not (frame.left<=rect.left<rect.right<=frame.right and frame.top<=rect.top<rect.bottom<=frame.bottom):return None
        point=((rect.left+rect.right)//2,(rect.top+rect.bottom)//2)
        if win32gui.GetAncestor(win32gui.WindowFromPoint(point),2)!=w.handle:return None
        target_id=tuple(target.element_info.element.GetRuntimeId())
        try:
            hit=Desktop(backend='uia').from_point(*point)
            first={'name':hit.window_text(),'type':hit.element_info.control_type}
            for _ in range(8):
                if not hit:return None
                if tuple(hit.element_info.element.GetRuntimeId())==target_id:
                    return point,first
                hit=hit.parent()
        except Exception:return None
        return None
    deadline=time.monotonic()+10
    target=None
    while time.monotonic()<deadline:
        # Deliberately do not use wait(), which catches assertions. An
        # ambiguous or transitioned state must abort the recovery permanently.
        target=pointer()
        if target is not None:break
        time.sleep(.25)
    assert target is not None,'Exact native Configure selected media pointer hit-test failed'
    point,hit=target
    assert state()=='configure' and ctypes.windll.user32.GetForegroundWindow()==w.handle
    assert win32gui.GetAncestor(win32gui.WindowFromPoint(point),2)==w.handle
    receipt['recovery']={'activation':'one verified physical click after continuously unchanged state','point':list(point),'uia_hit':hit}
    mouse.click(coords=point)
    wait(lambda:element_visible(w,'Edit link',('Button',)),'Pasted media link did not transition after one exact pointer recovery',30)
    no_jobs()

def enter_review(w,url,db,destination,case):
    focus_native(w,'Add URL');send_keys('{ENTER}',pause=.12)
    def no_jobs():
        assert read_shared_json(db)['items']==[] and not list(destination.iterdir()),'Unconfirmed metadata inspection admitted a download'
    def inspect():
        if element_visible(w,'Edit link',('Button',)) is not None:return ('inline-review',None)
        field=element_visible(w,'Links',('Edit',))
        if field is None:return ('unavailable',None)
        try:return ('edit',field.iface_value.CurrentValue)
        except Exception:return ('unavailable',None)
    def exact_clip():
        win32clipboard.OpenClipboard(w.handle)
        try:return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)==url
        finally:win32clipboard.CloseClipboard()
    field=focus_native(w,'Links',('Edit',));assert field.iface_value.CurrentValue==''
    attempts=case.setdefault('paste_attempts',[])
    for i in range(2):
        no_jobs();assert inspect()==('edit',''),'Input no longer proven empty; refusing repeat'
        clipboard(w,url);assert wait(exact_clip,'Public URL clipboard readback missing',5)
        field=focus_native(w,'Links',('Edit',));assert field.iface_value.CurrentValue==''
        assert field.element_info.element.CurrentHasKeyboardFocus and ctypes.windll.user32.GetForegroundWindow()==w.handle
        assert exact_clip();receipt={'attempt':i+1,'clipboard_exact':True,'actual_keyboard_focus':True};attempts.append(receipt)
        send_keys('^v',pause=.12)
        deadline=time.monotonic()+5;observed=[];success=False
        while time.monotonic()<deadline:
            state=inspect();observed.append(state)
            if state in (('inline-review',None),('edit',url)):
                success=True;break
            assert state[0]!='edit' or state[1]=='',('Nonempty mismatch; refusing repeat',state)
            time.sleep(.20)
        receipt['readbacks']=observed;no_jobs()
        if success:break
        assert observed and all(s==('edit','') for s in observed) and inspect()==('edit',''),'Readback not continuously proven empty; refusing retry'
    else:raise AssertionError('Public Spotify URL remained demonstrably blank after two verified focused paste attempts')
    open_spotify_review(w,url,db,destination,case)
    return wait(lambda:element_visible(w,'Open in Spotify',('Button',)),'Open in Spotify fallback missing',40)

def run(exe,out,shells=('original','v2'),kinds=tuple(PUBLIC)):
    selected={k:PUBLIC[k] for k in kinds}
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Disposable hosted Windows required')
    commit,sha=require_expected_receipt(exe,(None,None));out.mkdir(parents=True,exist_ok=True)
    configured_proxy=any(os.environ.get(k) for k in ('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy'))
    report={'source_commit':commit,'portable_sha256':sha,'provider':'Spotify possible public metadata only','payload_authorized':False,
            'method':'Actual native app UIA and independently retrieved official oEmbed title/cover; no account or payload.',
            'limitations':['Official public oEmbed has no artist, duration or collection count fields; never fabricate.', 'Artist/account-specific metadata and unavailable items need separately authorized API access.', 'No YouTube live transfer or protected content was attempted.'], 'cases':{},'requested_shells':list(shells),'requested_kinds':list(kinds)}
    expected={}
    if configured_proxy:
        report['preflight']={'status':'externally-restricted','reason':'Configured proxy; media safety policy remains in effect'}
    else:
        for kind,url in selected.items():expected[kind]=preflight(url)
        report['preflight']={k:r[0] for k,r in expected.items()}
    write_json(out/'run-notes.json',report)
    prior=screen_mode(prefer_large=True);u=ctypes.windll.user32;desk=Desktop(backend='uia')
    try:
        with tempfile.TemporaryDirectory(prefix='p11-spotify-native-',ignore_cleanup_errors=True) as outer:
            for interface in shells:
                profile=Path(outer)/interface;profile.mkdir();cfg,db,destination=seed(profile,interface)
                evidence=out/interface;evidence.mkdir();manifest=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact uninstrumented P11 production package; public Spotify metadata only')
                env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
                proc=None;w=None
                try:
                    proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                    w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'Native app window absent',35)
                    pick(w,'All downloads',('Button',),True,25)
                    assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,0x04)
                    for kind,url in selected.items():
                        key=interface+'-'+kind;case=report['cases'][key]={'status':'started'}
                        action=enter_review(w,url,db,destination,case)
                        assert action.is_enabled(),'Open in Spotify control not enabled'
                        native_labels=read_uia(lambda:[c.window_text() for c in w.descendants() if c.is_visible() and c.element_info.control_type in ('Button','RadioButton','Text','Heading','Group') and c.window_text()])
                        assert not any(name in ('Download now','Audio only','MP3','M4A','FLAC','Choose download timing') for name in native_labels),'Provider metadata presented an output or transfer action'
                        assert read_shared_json(db)['items']==[] and not list(destination.iterdir()),'Metadata-only inspection admitted a download'
                        info,art=expected.get(kind,({'status':'externally-restricted'},None));case['expected_provider']=info
                        if info['status']=='eligible':
                            title=wait(lambda:element_visible(w,info['title'],('Text','Heading','Group')),'Exact public oEmbed title not exposed',12)
                            case['title']=title.window_text();case['status']='metadata-title-pass'
                            if art is not None:
                                time.sleep(.6)
                                case['actual_native_cover']=actual_visible_art_match(w,art,title.rectangle(),'video')
                                assert case['actual_native_cover']['matched'],'Real oEmbed cover available but desktop pixels did not match'
                            else:case['actual_native_cover']={'status':'externally-unavailable-or-not-offered','matched':False}
                        else:
                            # Missing source should stay metadata-only with a
                            # meaningful fall back; don't count a fake title.
                            case['status']='honest-fallback-no-live-metadata-claim'
                        case.update(no_jobs=True,open_in_spotify_enabled=True, artist='not offered by public oEmbed',collection_count='not offered by public oEmbed',payload='not attempted')
                        p=evidence/(kind+'.png');w.capture_as_image().convert('RGB').save(p);manifest.add_window(p,w,key+' Spotify public metadata','classic','en')
                        send_keys('{ESC}',pause=.12)
                        wait(lambda:element_visible(w,'Open in Spotify',('Button',)) is None,'Spotify metadata dialog did not dismiss',10)
                        write_json(out/'run-notes.json',report)
                except Exception as exc:
                    case=report['cases'].setdefault(interface+'-failure',{})
                    case.update(status='failed',reason=str(exc))
                    if w is not None:
                        p=evidence/'failure-visible-state.png';w.capture_as_image().convert('RGB').save(p);manifest.add_window(p,w,interface+' failure','classic','en')
                    raise
                finally:
                    if proc is not None and proc.poll() is None:proc.terminate();proc.wait(timeout=12)
                    manifest.flush();write_json(out/'run-notes.json',report)
    finally:
        if prior:win32api.ChangeDisplaySettings(prior,0)
        write_json(out/'run-notes.json',report)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('exe',type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--shell',choices=('original','v2'));p.add_argument('--kinds',default=','.join(PUBLIC));a=p.parse_args();kinds=tuple(a.kinds.split(','));assert all(k in PUBLIC for k in kinds) and len(kinds)==len(set(kinds));run(a.exe.resolve(strict=True),a.out.resolve(),(a.shell,) if a.shell else ('original','v2'),kinds)
