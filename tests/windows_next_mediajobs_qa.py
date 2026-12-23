"""Exact packaged Windows media-parent lifecycle with preseeded owned sources.

This intentionally seeds completed guarded child records with REAL locally generated
media (no remote transfer/extraction is claimed), then clicks the actual application's
Retry action on each paused parent. Actual FFmpeg processing, durable state history,
ffprobe verification, SHA-256, source retention and restart are independently checked.
"""
import argparse
import ctypes
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from contextlib import nullcontext
from pywinauto import Desktop, mouse
import win32api
import win32con
import win32file
from windows_design_v2_qa import click, pick, screen_mode, wait
from windows_portable_capture import NativeManifest, require_expected_receipt, record_region, write_json
from windows_premium_compact_queue import install_fixture


def digest(path):
    with path.open('rb') as f:
        h = sha256()
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def run_tool(path, *args, timeout=120):
    p = subprocess.run([str(path), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, encoding='utf-8', errors='replace', timeout=timeout,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    if p.returncode:
        raise AssertionError(f'Controlled {path.name} fixture failed: {p.stderr[-1500:]}')
    return p.stdout


def actual_tool(kind):
    # Prefer actual package binaries to a Chocolatey forwarding shim. The app
    # pins exactly these selected files; this is test-runner provisioning only.
    candidates = []
    choco = os.environ.get('ChocolateyInstall')
    if choco:
        tools = Path(choco) / 'lib' / 'ffmpeg' / 'tools'
        if tools.is_dir():
            candidates.extend(tools.rglob(kind + '.exe'))
    found = shutil.which(kind)
    if found:
        candidates.append(Path(found))
    candidates = [p.resolve(strict=True) for p in candidates if p.is_file()]
    if not candidates:
        raise RuntimeError(f'{kind} is unavailable; native processing evidence cannot be claimed')
    path = max(candidates, key=lambda p: p.stat().st_size)
    version = run_tool(path, '-version').splitlines()[0].split()
    assert version[:2] == [kind, 'version'] and len(version) >= 3, version
    info = dict(kind=kind, path=str(path), sha256=digest(path), version=version[2])
    if kind == 'ffmpeg':
        encoders, muxers = set(), set()
        for line in run_tool(path, '-hide_banner', '-encoders').splitlines():
            fields = line.split()
            if len(fields) > 1 and len(fields[0]) == 6 and fields[0].startswith('A'):
                encoders.add(fields[1])
        for line in run_tool(path, '-hide_banner', '-muxers').splitlines():
            fields = line.split()
            if len(fields) > 1 and fields[0] in ('E', 'DE'):
                muxers.update(fields[1].split(','))
        info.update(encoders=sorted(encoders), muxers=sorted(muxers))
        assert 'flac' in encoders and {'flac', 'mp4'} <= muxers, 'QA FFmpeg lacks required output capability'
    return path, info


def make_inputs(ffmpeg, generated):
    generated.mkdir()
    combined = generated / 'combined.mp4'
    video = generated / 'video.mp4'
    audio = generated / 'audio.m4a'
    base = ['-nostdin', '-hide_banner', '-loglevel', 'error', '-threads', '2']
    # A real, moderately long generated audio/video fixture makes it possible
    # to observe genuine processing without timers/delays in the app pipeline.
    run_tool(ffmpeg, *base, '-f', 'lavfi', '-i', 'color=c=navy:s=160x96:r=10:d=120',
             '-f', 'lavfi', '-i', 'anoisesrc=color=pink:duration=120:sample_rate=48000:amplitude=0.1:seed=21',
             '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '128k',
             '-shortest', str(combined))
    run_tool(ffmpeg, *base, '-f', 'lavfi', '-i', 'testsrc2=size=480x270:rate=20:duration=45',
             '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-an', str(video))
    run_tool(ffmpeg, *base, '-f', 'lavfi', '-i', 'sine=frequency=440:duration=45:sample_rate=48000',
             '-c:a', 'aac', '-b:a', '128k', str(audio))
    return combined, video, audio


def read_shared_json(path):
    # Do not block Go's atomic MoveFileEx by holding a non-delete-sharing Python
    # file handle while sampling durable transitions.
    h = win32file.CreateFile(str(path), win32con.GENERIC_READ,
        win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE | win32con.FILE_SHARE_DELETE,
        None, win32con.OPEN_EXISTING, win32con.FILE_ATTRIBUTE_NORMAL, None)
    try:
        size = win32file.GetFileSize(h)
        assert size < 4 << 20, 'Unexpected fixture state size'
        _, data = win32file.ReadFile(h, size)
        return json.loads(data)
    finally:
        h.Close()


def seed(profile, interface, generated, ffmpeg_info, ffprobe_info):
    cfg, _ = install_fixture(profile)
    cfg = cfg.resolve()
    (cfg / 'interface-design').write_text(interface + '\n', encoding='ascii')
    media_root = cfg / 'media-jobs'
    media_root.mkdir()
    now = datetime.now(timezone.utc).isoformat()
    engine_children, parent_jobs, records = [], [], {}
    fixtures = [('Authorized audio conversion fixture', 'audio-only', 'flac', [('source', generated[0])]),
                ('Authorized dual stream merge fixture', 'merge', 'mp4', [('video', generated[1]), ('audio', generated[2])])]
    for title, mode, container, source_files in fixtures:
        parent_id = secrets.token_hex(16)
        source_dir = media_root / 'work' / parent_id
        source_dir.mkdir(parents=True)
        output = profile / 'Downloads' / (parent_id + '.' + container)
        children, originals = [], []
        for i, (role, source) in enumerate(source_files):
            name = role + source.suffix.lower()
            target = source_dir / name
            shutil.copyfile(source, target)
            nbytes = target.stat().st_size
            child_id = secrets.token_hex(16)
            identity = sha256((parent_id + ':' + role).encode()).hexdigest()
            children.append(dict(id=child_id, identity=identity, formatId=f'fixture-{i}', name=name,
                role=role, expectedBytes=nbytes))
            originals.append(dict(path=target, sha256=digest(target), size=nbytes, child_id=child_id))
            # Never started or fetched: validated preseeded completed source
            # data, with a reserved public HTTPS placeholder URL, no real token.
            engine_children.append(dict(id=child_id, mediaIdentity=identity, publicMedia=True,
                expectedMediaBytes=nbytes, url=f'https://media.example/generated-fixture-{child_id}',
                directory=str(source_dir), fileName=name, target=str(target), status='completed',
                createdAt=now, completedAt=now, total=nbytes, downloaded=nbytes, speed=0))
        parent = dict(id=parent_id, identity=sha256((parent_id + ':parent').encode()).hexdigest(),
            title=title, source='authorized-generated-fixture', mediaId=parent_id,
            mode=mode, outputFormat=container, destination=str(output), sourceDirectory=str(source_dir),
            state='paused', createdAt=now, updatedAt=now, children=children,
            ffmpeg=ffmpeg_info, ffprobe=ffprobe_info, metadata=dict(title=title))
        parent_jobs.append(parent)
        records[parent_id] = dict(title=title,mode=mode,container=container,output=output,originals=originals)
    write_json(cfg / 'downloads.json', dict(items=engine_children, settings=dict(concurrency=2,segments=1,
        downloadDirectory=str(profile / 'Downloads'),networkMode='system',proxyURL='',autoPaste=False),queues=[]))
    write_json(media_root / 'jobs.json', dict(version=1,jobs=parent_jobs))
    write_json(media_root / 'tools.json', dict(version=1,ffmpeg=ffmpeg_info,ffprobe=ffprobe_info))
    return cfg, records, media_root / 'jobs.json'


def locate_card_action(w,title,label):
    # UIA accessibility controls only. Repeated cards are scoped to their
    # title, never a generic Retry button that could target another source.
    def locate():
        headings = [c for c in w.descendants() if c.window_text() == title]
        for heading in headings:
            card = heading.parent()
            for _ in range(5):
                matches = [c for c in card.descendants(control_type='Button') if c.window_text() == label]
                if len(matches) == 1:
                    target = matches[0]
                    try:
                        target.iface_scroll_item.ScrollIntoView()
                    except Exception:
                        pass
                    if target.is_visible():
                        bounds = w.rectangle(); r = target.rectangle()
                        if r.width() > 0 and r.height() > 0 and r.top >= bounds.top and r.bottom <= bounds.bottom - 20:
                            return target
                card = card.parent()
        r = w.rectangle()
        mouse.scroll(coords=(r.right-180, r.bottom-130), wheel_dist=-2)
        return None
    return wait(locate, f'Native scoped media action missing: {title} / {label}', 20)


def locate_readonly_source(w, filename):
    # Disclosure is a read-only technical list in the logical output dialog.
    # Require the visible source name and no destructive selection control.
    assert not any(c.window_text()=='Select '+filename for c in w.descendants(control_type='CheckBox'))
    attempts=0
    def locate():
        nonlocal attempts
        attempts+=1
        bounds=w.rectangle()
        for control in w.descendants():
            if control.element_info.control_type not in ('Text','ListItem') or not control.window_text().startswith(filename+' · '):
                continue
            try:
                control.iface_scroll_item.ScrollIntoView()
            except Exception:
                pass
            rect=control.rectangle()
            if control.is_visible() and rect.width()>0 and rect.height()>0 and bounds.top<=rect.top<rect.bottom<=bounds.bottom-22:
                return control
        # Wheel inside the actual output dialog below its disclosure summary,
        # never over the independent ordinary download table. Native UIA gives
        # the HTML summary a stable name in both collapsed and expanded states.
        disclosures=[c for c in w.descendants(control_type='Button') if c.window_text()=='Source transfers' and c.is_visible()]
        if disclosures:
            r=disclosures[0].rectangle()
            mouse.scroll(coords=((r.left+r.right)//2,min(bounds.bottom-40,r.bottom+30)),wheel_dist=-2 if attempts%6>=3 else 2)
        return None
    return wait(locate,f'Native disclosed read-only source missing: {filename}',15)


def watch_state(path, job_id, done, trace, output):
    last = None
    origin = time.monotonic()
    while not done.is_set():
        try:
            rows = read_shared_json(path)['jobs']
            j = next(x for x in rows if x['id'] == job_id)
            state = j['state']
            if state != last:
                trace.append(dict(state=state, elapsed_seconds=round(time.monotonic()-origin,4),
                                  output_present=output.exists(), receipt_present=bool(j.get('receipt')),error=j.get('error','')))
                last = state
            if state in ('completed','failed','cancelled'):
                return
        except Exception:
            # Atomic replacement can transiently race opening the old path.
            # The next sample retries; final verification fails if unavailable.
            pass
        time.sleep(.015)


def run(exe,out):
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Exact-package UIA QA requires disposable hosted Windows')
    commit,sha=require_expected_receipt(exe,(None,None));out.mkdir(parents=True,exist_ok=True)
    ffmpeg,ffmpeg_info=actual_tool('ffmpeg');ffprobe,ffprobe_info=actual_tool('ffprobe')
    report=dict(source_commit=commit,portable_sha256=sha,method='Actual packaged application + UIA Retry on preseeded completed protected source records; actual local FFmpeg/ffprobe output and checksum; no live service extraction/transfer claimed.',
                tools=[{k:v for k,v in x.items() if k not in ('path','encoders','muxers')} for x in (ffmpeg_info,ffprobe_info)],cases={})
    user32=ctypes.windll.user32;desk=Desktop(backend='uia');prior=screen_mode(prefer_large=True)
    taskbar=user32.FindWindowW('Shell_TrayWnd',None);hide=bool(taskbar and user32.IsWindowVisible(taskbar))
    if hide:user32.ShowWindow(taskbar,0)
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-native-media-',ignore_cleanup_errors=True) as outer:
            outer=Path(outer).resolve();generated=make_inputs(ffmpeg,outer/'generated')
            report['generated_inputs']=[dict(name=p.name,size=p.stat().st_size,sha256=digest(p)) for p in generated]
            for interface in ('original','v2'):
                evidence=out/interface;evidence.mkdir(exist_ok=True)
                manifest=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact uninstrumented v0.6.0 Windows portable; owned preseeded completed protected sources')
                profile=outer/interface;profile.mkdir()
                cfg,records,state_path=seed(profile,interface,generated,ffmpeg_info,ffprobe_info)
                env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
                proc=None
                def launch():
                    nonlocal proc
                    proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                    return wait(lambda:next((candidate for candidate in desk.windows(title='You Want Download') if candidate.is_visible() and candidate.element_info.process_id==proc.pid),None),'Native app window absent',35)
                def stop():
                    nonlocal proc
                    if proc is not None and proc.poll() is None:
                        proc.terminate();proc.wait(timeout=10)
                def shot(w,name):
                    w.set_focus();r=w.rectangle();mouse.move(coords=(max(0,r.left-3),max(0,r.top-3)));time.sleep(.12)
                    path=evidence/(name+'.png');im=w.capture_as_image().convert('RGB')
                    assert im.getbbox() and not all(a==b for a,b in im.getextrema()),'Blank capture'
                    im.save(path);manifest.add_window(path,w,interface+' '+name,'classic','en')
                def nav(w):
                    pick(w,'All downloads',('Button',),True,25);click(w,'All downloads',('Button',),True,10)
                try:
                    w=launch();nav(w)
                    if user32.GetSystemMetrics(0)>=1440 and user32.GetSystemMetrics(1)>=900:
                        assert user32.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,1440,900,0x04)
                    case=report['cases'].setdefault(interface,[])
                    for job_id,record in records.items():
                        output=record['output'];assert not output.exists(),'fixture prematurely contained output'
                        retry=pick(w,'Continue processing '+record['output'].name,('Button',),False,20);shot(w,record['mode']+'-ready')
                        trace=[];done=threading.Event()
                        pending=dict(mode=record['mode'],trace=trace,status='started');case.append(pending)
                        watcher=threading.Thread(target=watch_state,args=(state_path,job_id,done,trace,output),daemon=True);watcher.start()
                        # Record the genuine native interaction for the longer audio
                        # fixture; never delay or instrument the application itself.
                        r=w.rectangle();movie=evidence/'actual-media-processing.mp4'
                        try:
                            with (record_region(movie,(r.left,r.top,r.width(),r.height())) if record['mode']=='audio-only' else nullcontext()):
                                retry.click_input()
                                # Wait independently from UI; parent completion must be
                                # based on the durable verified commit, not child status.
                                deadline=time.monotonic()+120;result=None
                                while time.monotonic()<deadline:
                                    try: row=next(x for x in read_shared_json(state_path)['jobs'] if x['id']==job_id)
                                    except Exception: time.sleep(.04);continue
                                    if row['state'] in ('failed','cancelled','interrupted'):
                                        raise AssertionError('Native media lifecycle failed: '+row.get('error',row['state']))
                                    if row['state']=='completed':result=row;break
                                    time.sleep(.05)
                                assert result is not None,'Actual packaged media parent did not complete'
                                receipt=result.get('receipt');assert receipt and receipt['state']=='completed'
                                assert output.is_file() and output.stat().st_size==receipt['sizeBytes'] and digest(output)==receipt['sha256']
                                pick(w,'Open output '+record['output'].name,('Button',),False,20);shot(w,record['mode']+'-completed')
                        except Exception as exc:
                            pending['status']='failed';pending['error']=str(exc)
                            # The durable journal can remain in its previous
                            # safe state if a transition failed to persist.
                            # Record both that snapshot and the UI's exact
                            # error, rather than a timeout with no explanation.
                            try:
                                row=next(x for x in read_shared_json(state_path)['jobs'] if x['id']==job_id)
                                pending['failure_durable_state']={k:row.get(k) for k in ('id','state','error','updatedAt','receipt')}
                                pending['failure_output_present']=output.exists()
                            except Exception as detail:
                                pending['failure_durable_read_error']=str(detail)
                            try:
                                shot(w,record['mode']+'-failure')
                                pending['failure_uia_visible_text']=[(c.element_info.control_type,c.window_text()) for c in w.descendants() if c.is_visible() and c.window_text()][:180]
                            except Exception as detail:
                                pending['failure_ui_read_error']=str(detail)
                            raise
                        finally:
                            done.set();watcher.join(timeout=3)
                        if not trace or trace[-1]['state']!='completed':trace.append(dict(state='completed',output_present=output.exists(),receipt_present=True))
                        assert any(x['state']=='processing' and not x['output_present'] and not x['receipt_present'] for x in trace),('No real processing state sampled before final output',trace)
                        probe=json.loads(run_tool(ffprobe,'-v','error','-show_entries','stream=codec_name,codec_type:format=duration','-of','json',str(output)))
                        codecs=[(s['codec_type'],s['codec_name']) for s in probe['streams']]
                        assert codecs==([('audio','flac')] if record['mode']=='audio-only' else [('video','h264'),('audio','aac')]),codecs
                        duration=float(probe['format']['duration']);expected=120 if record['mode']=='audio-only' else 45
                        assert abs(duration-expected)<1.0,(duration,expected)
                        state=read_shared_json(cfg/'downloads.json');by_id={x['id']:x for x in state['items']}
                        for source in record['originals']:
                            assert source['path'].is_file() and digest(source['path'])==source['sha256'] and source['path'].stat().st_size==source['size']
                            child=by_id[source['child_id']];assert child['status']=='completed' and child['publicMedia'] and child['expectedMediaBytes']==source['size']
                        pending.update(status='pass',output_bytes=output.stat().st_size,output_sha256=digest(output),codecs=codecs,duration_seconds=duration,
                                       source_retained=True,source_hashes=[s['sha256'] for s in record['originals']],recording=movie.name if record['mode']=='audio-only' and movie.is_file() else None)
                    # Native restart: actual journal and both media job cards persist.
                    stop();w=launch();nav(w)
                    for job_id,record in records.items():
                        row=next(x for x in read_shared_json(state_path)['jobs'] if x['id']==job_id)
                        assert row['state']=='completed' and digest(record['output'])==row['receipt']['sha256']
                        pick(w,'Open output '+record['output'].name,('Button',),False,20)
                    shot(w,'restart-completed-media');report['cases'][interface].append(dict(restart='pass'))
                    # Main-history parents are now visible with independently
                    # verified source ownership. Exercise the actual disclosure.
                    click(w,'All downloads',('Button',),True,10)
                    for record in records.values():pick(w,'Open output '+record['output'].name,('Button',),False,15)
                    shot(w,'main-history-processed-outputs')
                    for record in records.values():
                        click(w,'More actions for '+record['output'].name,('Button',),False,15)
                        click(w,'Source transfers',('Button',),False,10)
                        try:
                            for source in record['originals']:
                                locate_readonly_source(w,source['path'].name)
                            shot(w,'main-history-source-transfers-'+record['mode'])
                        except Exception as exc:
                            report['cases'][interface].append(dict(disclosure='fail',mode=record['mode'],error=str(exc),uia_visible_text=[(c.element_info.control_type,c.window_text()) for c in w.descendants() if c.is_visible() and c.window_text()][:180]))
                            shot(w,'main-history-source-transfers-failure-'+record['mode'])
                            raise
                        click(w,'Close',('Button',),False,10)
                    report['cases'][interface].append(dict(main_history_parent_and_disclosure='pass'))
                finally:
                    stop();manifest.flush();write_json(out/'run-notes.json',report)
    finally:
        if hide:user32.ShowWindow(taskbar,5)
        if prior:win32api.ChangeDisplaySettings(prior,0)
        write_json(out/'run-notes.json',report)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('exe',type=Path);parser.add_argument('--out',required=True,type=Path);args=parser.parse_args();run(args.exe.resolve(strict=True),args.out.resolve())
