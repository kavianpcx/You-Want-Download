"""Exact packaged native review: authorized public Commons page -> one audio or video-only processed output.

No seeded media jobs or input bytes, no synthetic UI, no protected sources or proxy bypass.
The caller pre-provisions trusted FFmpeg/ffprobe on the disposable hosted runner.
"""
import argparse,ctypes,json,os,re,subprocess,tempfile,time
from hashlib import sha256
from pathlib import Path
from pywinauto import Desktop,mouse
from pywinauto.keyboard import send_keys
import win32api
from windows_design_v2_qa import screen_mode,pick,wait
from windows_next_wikimedia_qa import (
    PAGE,SIZE,PUBLISHER_SHA1,ATTRIBUTION,preflight,seed,element_visible,native_control,focus_native,paste_media_link,open_inline_media_review,
)
from windows_portable_capture import NativeManifest,require_expected_receipt,record_region,write_json
from windows_next_mediajobs_qa import read_shared_json,actual_tool,run_tool,digest
from native_uia_retry import read_uia
from p11_native_artwork import commons_poster,actual_visible_art_match
from urllib.error import URLError,HTTPError


def run(exe,out):
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Hosted Windows package required')
    commit,sha=require_expected_receipt(exe,(None,None));out.mkdir(parents=True,exist_ok=True)
    report={'source_commit':commit,'portable_sha256':sha,'source_page':PAGE,'license':ATTRIBUTION,'preflight':preflight(),'cases':{}}
    write_json(out/'run-notes.json',report)
    if report['preflight']['status']!='eligible':print('UNVERIFIED:',report['preflight']);return
    try:
        poster,poster_receipt=commons_poster()
        report['poster_preflight']={'status':'eligible',**poster_receipt}
    except (URLError,TimeoutError,OSError) as exc:
        # External thumbnail may be temporarily inaccessible despite a
        # permitted media payload; continue real output proof and mark poster
        # explicitly unverified rather than treating a placeholder as success.
        poster=None;report['poster_preflight']={'status':'externally-unavailable','type':type(exc).__name__}
    write_json(out/'run-notes.json',report)
    ffmpeg,ffmpeg_info=actual_tool('ffmpeg');ffprobe,ffprobe_info=actual_tool('ffprobe')
    report['processing_tools']=[{k:v for k,v in x.items() if k!='path'} for x in (ffmpeg_info,ffprobe_info)]
    user32=ctypes.windll.user32;desk=Desktop(backend='uia');prior=screen_mode(prefer_large=True)
    taskbar=user32.FindWindowW('Shell_TrayWnd',None);hide=bool(taskbar and user32.IsWindowVisible(taskbar))
    if hide:user32.ShowWindow(taskbar,0)
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-followup-media-',ignore_cleanup_errors=True) as outer:
            for interface in ('original','v2'):
                for kind,mode,fmt in [('audio','Audio only','FLAC'),('video','Video only','MKV')]:
                    key=interface+'-'+kind;case=report['cases'].setdefault(key,{'status':'started'})
                    evidence=out/key;evidence.mkdir();manifest=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact uninstrumented v0.6.2: real Commons source and FFmpeg output')
                    profile=Path(outer)/key;profile.mkdir();cfg,db,download=seed(profile,interface)
                    ledger=cfg/'media-jobs';ledger.mkdir();write_json(ledger/'tools.json',dict(version=1,ffmpeg=ffmpeg_info,ffprobe=ffprobe_info))
                    jobs=ledger/'jobs.json';env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
                    proc=None;w=None
                    try:
                        proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                        w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'Native app window absent',35)
                        pick(w,'All downloads',('Button',),True,25)
                        if user32.GetSystemMetrics(0)>=1440 and user32.GetSystemMetrics(1)>=900:assert user32.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,0x04)
                        def shot(name):
                            w.set_focus();r=w.rectangle();mouse.move(coords=(max(0,r.left-3),max(0,r.top-3)));time.sleep(.12)
                            p=evidence/(name+'.png');im=w.capture_as_image().convert('RGB');assert im.getbbox() and not all(a==b for a,b in im.getextrema()),'Blank capture';im.save(p);manifest.add_window(p,w,key+' '+name,'classic','en');manifest.flush()
                        focus_native(w,'Add URL');send_keys('{ENTER}',pause=.12);shot('01-add-links')
                        r=w.rectangle();movie=evidence/'02-real-input-to-output.mp4'
                        with record_region(movie,(r.left,r.top,r.width(),r.height())):
                            paste_media_link(w,db,download,case)
                            open_inline_media_review(w,db,download,case)
                            # One genuine independently decoded publisher
                            # poster per interface before selecting output mode.
                            if kind=='audio':
                                title=wait(lambda:element_visible(w,'Big buck bunny ecu',('Text','Heading','Group')),'Exact publisher title not visible',30)
                                if poster is not None:
                                    # Adapter thumbnail inspection is completed
                                    # before rendering. Give asynchronous bitmap
                                    # decode time, then compare actual pixels.
                                    time.sleep(.6)
                                    case['native_poster']=actual_visible_art_match(w,poster,title.rectangle(),'video')
                                    shot('02-real-publisher-poster')
                                    assert case['native_poster']['matched'],'Official poster available independently, but native pixels did not match'
                                else:
                                    case['native_poster']={'matched':False,'status':'externally-unavailable'}
                                    shot('02-poster-provider-unavailable')

                            radio=('RadioButton','Button','Text','Custom','ListItem')
                            try:choice=native_control(w,mode,radio,40)
                            except AssertionError:
                                if kind=='video':
                                    case.update(status='not-offered',reason='No compatible video-only mode for current authorized source/tools');shot('03-video-only-not-offered');continue
                                raise
                            # The real WebView radio may lie in a horizontal scrolling
                            # rail. UIA can expose its full name even when its visible
                            # rectangle is clipped. Never confirm from stale coordinates.
                            focus_native(w,mode,radio,12);send_keys('{SPACE}',pause=.12);time.sleep(.20)
                            candidates=read_uia(lambda:[c.window_text() for c in w.descendants() if c.is_visible() and c.element_info.control_type in radio]);case['available_control_names']=candidates[:100]
                            # Locate only full visible page choices. If the desired
                            # format is not on the current page, use the actual
                            # accessible Next options control rather than stale
                            # screen coordinates. Short container names carry the
                            # conversion/copy explanation once in the footer.
                            def static_format():
                                scope=element_visible(w,'Media configuration',('Group',))
                                if scope is None:return None
                                nodes=[c for c in scope.descendants() if c.is_visible() and c.window_text()]
                                save_idx=next((i for i,c in enumerate(nodes) if c.window_text()=='Save to' and c.element_info.control_type in ('Text','Edit')),len(nodes))
                                exact=[c for c in nodes[:save_idx] if c.element_info.control_type=='Text' and c.window_text()==fmt]
                                format_groups=[c for c in nodes if c.element_info.control_type=='Group' and c.window_text()=='Format' and any(x.is_visible() and x.element_info.control_type=='RadioButton' for x in c.descendants())]
                                return exact[0] if len(exact)==1 and not format_groups else None
                            def choose_format():
                                if static_format() is not None:return {'name':fmt,'static_single_choice':True,'rectangle':str(static_format().rectangle())}
                                for scroll_attempt in range(5):
                                    try:
                                        target=focus_native(w,fmt,radio,3)
                                        selected_name=target.window_text()
                                        assert selected_name==fmt
                                        send_keys('{SPACE}',pause=.12)
                                        return {'name':selected_name,'actual_keyboard_focus':True,'rail_page_attempts':scroll_attempt}
                                    except AssertionError:
                                        if scroll_attempt==4:raise
                                        focus_native(w,'Next options');send_keys('{ENTER}',pause=.12)
                            case['format_focus']=choose_format()
                            # Generic Size unknown is not evidence that the requested
                            # format was selected. Require the exact final filename
                            # and the relevant conversion/copy explanation before
                            # pressing Download exactly once. Failure here cannot
                            # create an unintended output.
                            ext='.flac' if kind=='audio' else '.mkv'
                            expected_name='Big buck bunny ecu'+ext
                            expected_operation='Converts to FLAC' if kind=='audio' else 'Copies video stream'
                            def reviewed():
                                def collect():
                                    scope=element_visible(w,'Media configuration',('Group',))
                                    if scope is None:return None
                                    nodes=[c for c in scope.descendants() if c.is_visible() and c.window_text()]
                                    exact=lambda kind,name:[c for c in nodes if c.element_info.control_type==kind and c.window_text()==name]
                                    names=exact('Text',expected_name);formats=exact('RadioButton',fmt);modes=exact('RadioButton',mode)
                                    if len(names)!=1 or len(modes)!=1 or (len(formats)!=1 and static_format() is None):return None
                                    def selected(c):
                                        try:return bool(c.iface_selection_item.CurrentIsSelected)
                                        except Exception:return c.iface_toggle.CurrentToggleState==1
                                    if not selected(modes[0]) or (len(formats)==1 and not selected(formats[0])):return None
                                    cancels=[i for i,c in enumerate(nodes) if c.element_info.control_type=='Button' and c.window_text()=='Cancel']
                                    actions=[i for i,c in enumerate(nodes) if c.element_info.control_type=='Button' and c.window_text()=='Download now']
                                    if len(cancels)!=1 or len(actions)!=1 or actions[0]<=cancels[0] or not nodes[actions[0]].is_enabled():return None
                                    ci=cancels[0];ai=actions[0];footer=[]
                                    j=ci-1
                                    while j>=0 and nodes[j].element_info.control_type=='Text' and len(footer)<8:
                                        footer.insert(0,nodes[j]);j-=1
                                    metric=r'(?:Size unknown|(?:Estimated size: )?[0-9]+(?:[.,][0-9]+)? (?:B|KB|MB|GB|TB))'
                                    ar=nodes[ai].rectangle();cr=nodes[ci].rectangle();wr=w.rectangle()
                                    for i in range(len(footer)):
                                        parts=footer[i:];label=''.join(c.window_text() for c in parts)
                                        if not re.fullmatch(metric+r' · '+re.escape(expected_operation),label):continue
                                        rectangles=[c.rectangle() for c in parts]
                                        if not all(r.width()>0 and r.height()>0 and wr.left<=r.left<r.right<=wr.right and wr.top<=r.top<r.bottom<=wr.bottom and min(ar.top,cr.top)-80<=r.top and r.bottom<=max(ar.bottom,cr.bottom)+16 for r in rectangles):continue
                                        return {'filename':names[0].window_text(),'operation':expected_operation,'footer_combined':label,'footer_text_nodes':[c.window_text() for c in parts],'footer_rectangles':[str(r) for r in rectangles],'confirmation_rectangle':str(ar),'selected_format':fmt,'selected_mode':mode,'static_single_choice':not formats}
                                    return None
                                return read_uia(collect)
                            case['reviewed_output']=wait(reviewed,'Exact '+expected_name+' / '+expected_operation+' not selected; confirmation withheld',12)
                            assert read_shared_json(db)['items']==[] and not list(download.iterdir()),'Unconfirmed processor transfer'
                            if jobs.exists():assert read_shared_json(jobs)['jobs']==[],'Unconfirmed media job'
                            shot('03-reviewed-format-no-jobs')
                            # First/middle/last are actual focused representations,
                            # not a list returned by the resolver. Every keyboard
                            # move must refresh the matching output filename and
                            # must leave the ledger empty.
                            def browse_choices(tag):
                                if static_format() is not None:return {'not_applicable':'Only one compatible format; no rail exposed','format':fmt,'verified_output':wait(reviewed,'Static format output changed',12)}
                                focus_native(w,fmt,radio,5)
                                keyboard_trace=[]
                                def selected_output():
                                    matches=read_uia(lambda:[c for c in w.descendants() if c.is_visible() and c.element_info.control_type in radio and c.element_info.element.CurrentHasKeyboardFocus])
                                    for c in matches:
                                        name=c.window_text();ext=name.split(' · ')[0].lower()
                                        if ext in ('mp3','m4a','aac','opus','flac','wav','ogg','ogv','mp4','mkv','webm'):
                                            filename=element_visible(w,'Big buck bunny ecu.'+ext)
                                            if filename is not None:return {'focused_format':name,'filename':filename.window_text(),'rectangle':str(c.rectangle())}
                                    return None
                                for key in ('HOME','END','LEFT'):
                                    send_keys('{'+key+'}',pause=.12)
                                    selected_state=wait(selected_output,'Focused rail choice did not update its actual output filename',12)
                                    keyboard_trace.append({'key':key,**selected_state})
                                    assert not read_shared_json(db)['items'] and not list(download.iterdir()),'Unconfirmed keyboard navigation admitted a file'
                                    if jobs.exists():assert read_shared_json(jobs)['jobs']==[],'Unconfirmed keyboard navigation admitted a media job'
                                    if kind=='audio' and tag=='800x560':
                                        shot('03-rail-'+key.lower()+'-'+tag);focus_native(w,selected_state['focused_format'],radio,5)
                                assert keyboard_trace[0]['focused_format']!=keyboard_trace[1]['focused_format'],'Home/End reached the same format despite available alternatives'
                                send_keys('{HOME}',pause=.12)
                                wait(selected_output,'Home did not restore a coherent first format',12)
                                choose_format()
                                wait(reviewed,'Requested output not restored after rail browsing',12)
                                return keyboard_trace
                            case['rail_keyboard']={'1440x900':browse_choices('1440x900')}
                            # Real native resize: observe the chosen container and
                            # final filename/operation plus the primary action at
                            # each requested viewport before the single admission.
                            # Record actual dimensions (OS min size or scale may
                            # restrict a requested size); never claim higher DPI.
                            case['resizes']=[]
                            original_rect=w.rectangle()
                            for width,height in ((1010,660),(800,560)):
                                assert user32.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,width,height,0x04)
                                wait(lambda:abs(w.rectangle().width()-width)<=2 and abs(w.rectangle().height()-height)<=2,'Native window did not reach requested size',5)
                                expect_state=wait(reviewed,'Output choice changed or disappeared during native resize',12)
                                chosen=static_format() or focus_native(w,fmt,radio,5)
                                assert chosen.window_text()==fmt
                                action=native_control(w,'Download now',('Button',),8)
                                assert action.is_enabled(),'Confirmation inaccessible after resize'
                                rect=w.rectangle()
                                def within(ctrl):
                                    child=ctrl.rectangle()
                                    return child.width()>0 and child.height()>0 and child.left>=rect.left and child.right<=rect.right and child.top>=rect.top and child.bottom<=rect.bottom
                                assert within(chosen) and within(action),'Native format / action rectangle clipped outside its window'
                                case['resizes'].append({'requested':[width,height],'actual':[rect.width(),rect.height()],'selected_format':fmt,'output':expect_state,'format_rectangle':str(chosen.rectangle()),'confirmation_rectangle':str(action.rectangle())})
                                case['rail_keyboard'][f'{width}x{height}']=browse_choices(f'{width}x{height}')
                                shot(f'03-compact-{width}x{height}')
                            assert user32.SetWindowPos(ctypes.c_void_p(w.handle),0,original_rect.left,original_rect.top,original_rect.width(),original_rect.height(),0x04)
                            case['reviewed_after_resize']=wait(reviewed,'Output selection changed after restoring viewport',12)
                            assert read_shared_json(db)['items']==[] and not list(download.iterdir()),'Resize created unconfirmed work'
                            action=focus_native(w,'Download now');case['confirmation_focus']=action.window_text();send_keys('{ENTER}',pause=.12)
                            trace=[]
                            def completed():
                                if not jobs.exists():return None
                                rows=read_shared_json(jobs)['jobs'];assert len(rows)<=1,'Multiple logical output jobs admitted'
                                if not rows:return None
                                j=rows[0];sample={k:j.get(k) for k in ('id','state','mode','outputFormat','error','progress')}
                                if not trace or trace[-1]!=sample:trace.append(sample)
                                if j['state']=='failed':raise RuntimeError(str(j.get('error')))
                                return j if j['state']=='completed' else None
                            j=wait(completed,'Actual processed media failed to complete',100);case['trace']=trace
                            file=Path(j['destination']);assert file.parent.resolve()==download.resolve() and file.suffix.lower()==ext and file.is_file(),f'Unexpected actual destination/container: {file.name}, expected {ext}'
                            intended=[p for p in download.iterdir() if p.is_file()];assert intended==[file],f'Duplicate or missing final output: {intended}'
                            probe=json.loads(run_tool(ffprobe,'-v','error','-protocol_whitelist','file','-show_entries','stream=codec_name,codec_type,width,height:format=duration,format_name','-of','json','-i',str(file)))
                            streams=[x for x in probe['streams'] if x['codec_type'] in ('audio','video')];assert len(streams)==1 and streams[0]['codec_type']==kind and float(probe['format']['duration'])>0,probe
                            assert ('flac' if kind=='audio' else 'matroska') in probe['format']['format_name'].split(','),probe
                            if kind=='audio':assert streams[0]['codec_name']=='flac'
                            actual=digest(file);receipt=j.get('receipt') or {};assert receipt.get('sha256')==actual and receipt.get('sizeBytes')==file.stat().st_size
                            # Source children are internal data, not separate selectable history rows.
                            wait(lambda:element_visible(w,'Select '+file.name,('CheckBox',)) or element_visible(w,file.name,('Text','DataItem','ListItem','Group'),True),'Processed output absent from library',20)
                            assert len(read_shared_json(jobs)['jobs'])==1
                            case.update(status='pass',mode=kind,chosen_format=fmt,actual_bytes=file.stat().st_size,sha256=actual,probe=probe,logical_outputs=1,source_children=len(j.get('children',[])),explicit_confirmation=True,recording=movie.name)
                            shot('04-completed-one-output')
                        assert movie.exists() and movie.stat().st_size>=4096
                    except Exception as exc:
                        case.update(status='failed',error=str(exc));
                        if w is not None:
                            try:shot('failure-visible-state');case['uia']=[(c.element_info.control_type,c.window_text()) for c in w.descendants() if c.is_visible() and c.window_text()][:180]
                            except Exception:pass
                        raise
                    finally:
                        if proc is not None and proc.poll() is None:proc.terminate();proc.wait(timeout=10)
                        manifest.flush();write_json(out/'run-notes.json',report)
    finally:
        if hide:user32.ShowWindow(taskbar,5)
        if prior:win32api.ChangeDisplaySettings(prior,0)
        write_json(out/'run-notes.json',report)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('exe',type=Path);parser.add_argument('--out',required=True,type=Path);args=parser.parse_args();run(args.exe.resolve(strict=True),args.out.resolve())
