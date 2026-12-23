"""Exact packaged native review: authorized public Commons page -> one audio or video-only processed output.

No seeded media jobs or input bytes, no synthetic UI, no protected sources or proxy bypass.
The caller pre-provisions trusted FFmpeg/ffprobe on the disposable hosted runner.
"""
import argparse,ctypes,json,os,subprocess,tempfile,time
from hashlib import sha256
from pathlib import Path
from pywinauto import Desktop,mouse
from pywinauto.keyboard import send_keys
import win32api
from windows_design_v2_qa import screen_mode,pick,wait
from windows_next_wikimedia_qa import (
    PAGE,SIZE,PUBLISHER_SHA1,ATTRIBUTION,preflight,seed,element_visible,native_control,focus_native,paste_media_link,
)
from windows_portable_capture import NativeManifest,require_expected_receipt,record_region,write_json
from windows_next_mediajobs_qa import read_shared_json,actual_tool,run_tool,digest
from native_uia_retry import read_uia


def run(exe,out):
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Hosted Windows package required')
    commit,sha=require_expected_receipt(exe,(None,None));out.mkdir(parents=True,exist_ok=True)
    report={'source_commit':commit,'portable_sha256':sha,'source_page':PAGE,'license':ATTRIBUTION,'preflight':preflight(),'cases':{}}
    write_json(out/'run-notes.json',report)
    if report['preflight']['status']!='eligible':print('UNVERIFIED:',report['preflight']);return
    ffmpeg,ffmpeg_info=actual_tool('ffmpeg');ffprobe,ffprobe_info=actual_tool('ffprobe')
    report['processing_tools']=[{k:v for k,v in x.items() if k!='path'} for x in (ffmpeg_info,ffprobe_info)]
    user32=ctypes.windll.user32;desk=Desktop(backend='uia');prior=screen_mode(prefer_large=True)
    taskbar=user32.FindWindowW('Shell_TrayWnd',None);hide=bool(taskbar and user32.IsWindowVisible(taskbar))
    if hide:user32.ShowWindow(taskbar,0)
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-followup-media-',ignore_cleanup_errors=True) as outer:
            for interface in ('original','v2'):
                for kind,mode,fmt in [('audio','Audio only','FLAC · Convert'),('video','Video only','MKV · Video stream')]:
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
                            if not element_visible(w,'Edit link',('Button',)):
                                label='Configure selected media' if element_visible(w,'Configure selected media',('Button',)) is not None else 'Continue';focus_native(w,label);send_keys('{ENTER}',pause=.12)
                            wait(lambda:element_visible(w,'Edit link',('Button',)),'Inline media review absent',30)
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
                            # Select the actual named representation using verified
                            # native keyboard focus. A partially clipped FLAC chip
                            # was exposed by UIA in P6 V2 whereas its pointer center
                            # was outside the visible scroll rail. If necessary use
                            # the real Next options button to reveal it and reacquire.
                            for scroll_attempt in range(4):
                                try:
                                    target=focus_native(w,fmt,radio,8)
                                    break
                                except AssertionError:
                                    if scroll_attempt==3:raise
                                    focus_native(w,'Next options');send_keys('{ENTER}',pause=.12)
                            case['format_focus']={'name':target.window_text(),'actual_keyboard_focus':True,'rail_scroll_attempts':scroll_attempt}
                            send_keys('{SPACE}',pause=.12)
                            # Generic Size unknown is not evidence that the requested
                            # format was selected. Require the exact final filename
                            # and the relevant conversion/copy explanation before
                            # pressing Download exactly once. Failure here cannot
                            # create an unintended output.
                            ext='.flac' if kind=='audio' else '.mkv'
                            expected_name='Big buck bunny ecu'+ext
                            expected_operation='Converts to FLAC' if kind=='audio' else 'Copies video stream'
                            def reviewed():
                                filename=element_visible(w,expected_name)
                                operation=element_visible(w,expected_operation,fragment=True)
                                if filename is not None and operation is not None:return {'filename':filename.window_text(),'operation':operation.window_text()}
                                return None
                            case['reviewed_output']=wait(reviewed,'Exact '+expected_name+' / '+expected_operation+' not selected; confirmation withheld',12)
                            assert read_shared_json(db)['items']==[] and not list(download.iterdir()),'Unconfirmed processor transfer'
                            if jobs.exists():assert read_shared_json(jobs)['jobs']==[],'Unconfirmed media job'
                            shot('03-reviewed-format-no-jobs')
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
