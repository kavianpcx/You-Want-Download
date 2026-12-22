"""Verify the exact packaged V2 progress rails with native UIA and every recorded video frame."""
import argparse
import ctypes
from contextlib import contextmanager
from ctypes import wintypes
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Event, Lock, Thread
import time

from pywinauto import Desktop, mouse
import win32api
from windows_design_v2_qa import click, pick, screen_mode, wait
from windows_portable_capture import NativeManifest, require_expected_receipt, write_json

LIVE='nova-actual-active'
NAMES={LIVE:'Nova 02 real transfer.bin', 'nova-paused':'Nova 03 paused partial.bin',
       'nova-complete':'Nova 04 completed.bin','nova-queued':'Nova 05 not started.bin','nova-paused-empty':'Nova 06 paused empty.bin'}
SIZE=8 * 1024 * 1024
AT_STALL=2 * 1024 * 1024
CHUNK=bytes(range(256))*256
DIGEST=sha256(CHUNK*(SIZE//len(CHUNK))).hexdigest()


class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*_): pass
    def do_HEAD(self): self.respond(False)
    def do_GET(self): self.respond(True)
    def respond(self,write):
        if self.path!='/active.bin':
            self.send_error(404); return
        start, end = 0, SIZE-1
        segment = re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
        if segment:
            start=int(segment[1]); end=min(end,int(segment[2])) if segment[2] else end
            if start>end:
                self.send_error(416);return
        self.send_response(206 if segment else 200)
        self.send_header('Content-Length',str(end-start+1))
        self.send_header('Accept-Ranges','bytes')
        self.send_header('ETag','"nova-qa-stall-20261218"')
        if segment:self.send_header('Content-Range',f'bytes {start}-{end}/{SIZE}')
        self.end_headers()
        if write:
            with self.server.state_lock:
                self.server.request_spans.append([start,end])
            try:
                for offset in range(start,end+1,len(CHUNK)):
                    if offset>=AT_STALL and not self.server.release_body.is_set():
                        self.server.stalled.set()
                        if not self.server.release_body.wait(23):
                            raise TimeoutError('QA did not release stalled response in time')
                    data=CHUNK[:min(len(CHUNK),end-offset+1)]
                    self.wfile.write(data); self.wfile.flush()
                    with self.server.state_lock:
                        self.server.sent += len(data)
                        if (start,end)==(0,0):
                            self.server.probe_bytes += len(data)
                    if end>start:time.sleep(.054)
            except OSError:
                pass


# Next-generation Classic uses --v2-accent #528bff, --v2-hover #202a38,
# and a 45% active/55% secondary mix for the retained paused rail. These
# exact source colors were confirmed on the native uncompressed P4 capture.
# Retaining the old track RGB made a stable 0%-fill rail falsely disappear
# on frames 36–47 after video chroma conversion; the continuity, minimum-run,
# geometry and color-tolerance assertions below are deliberately unchanged.
COLOR_ACTIVE=(82,139,255)
COLOR_MUTED=(118,152,216)
COLOR_TRACK=(32,42,56)


def rc(w):
    r=w.rectangle()
    return (r.left,r.top,r.right,r.bottom)


def current_rows(grid):
    found={}
    for check in grid.descendants(control_type='CheckBox'):
        label=check.window_text()
        name=next((n for n in NAMES.values() if label=='Select '+n),None)
        if not name or not check.is_visible():
            continue
        # Both WebView gridcells and rows may be reported as UIA DataItem.
        # The file cell exposes the checkbox but no sibling status or rail.
        # Identify the smallest ancestor containing this row's action and
        # exactly its own checkbox; never classify the whole grid as one row.
        ancestor=check.parent()
        for _ in range(6):
            if ancestor is None or ancestor==grid:
                break
            actions=ancestor.descendants(control_type='Button')
            action=next((button for button in actions if button.is_visible() and
                         button.window_text()=='More actions for '+name),None)
            if action is not None:
                own_checks=[c.window_text() for c in ancestor.descendants(control_type='CheckBox')
                            if c.window_text().startswith('Select ')]
                if own_checks==[label]:
                    found[name]=dict(row=ancestor,check=check,action=action)
                break
            ancestor=ancestor.parent()
    if len(found)==len(NAMES):
        return [found[name] for name in NAMES.values()]
    return None


def rail(row_control):
    return next((e for e in row_control.descendants(control_type='ProgressBar') if
                 e.is_visible() and e.rectangle().height()>0 and e.rectangle().width()>0),None)


def positions(rows):
    # The right-hand button occupies the same centered track in both idle
    # and transferring cards, unlike any content-bounded gridcell's UIA box.
    return [rc(row['action']) for row in rows]


def snapshot(grid):
    rows=current_rows(grid)
    assert rows,'A mixed-state row vanished from the native accessibility tree'
    items=[]
    for entry in rows:
        element,check=entry['row'],entry['check']
        track=rail(element)
        children=[(control.element_info.control_type,control.window_text()) for control in element.descendants()
                  if control.is_visible() and control.window_text()]
        labels=[name for _,name in children]
        items.append(dict(row=rc(entry['action']), structural_row=rc(element),
            rail=rc(track) if track else None,
            track_id=list(track.element_info.element.GetRuntimeId()) if track else None,
            checked=check.get_toggle_state(), labels=labels, native_controls=children))
    return items


def longest(pixels,color,tolerance):
    # A same-color contiguous run, not a few pixels from text or an icon.
    run=peak=0
    for px in pixels:
        if max(abs(a-b) for a,b in zip(px,color))<=tolerance:
            run+=1
            peak=max(peak,run)
        else:
            run=0
    return peak


@contextmanager
def record_with_preroll(path,region):
    """Wait for real FFmpeg output frames, not a fixed process-start delay."""
    x,y,width,height=region
    ffmpeg=shutil.which('ffmpeg')
    assert ffmpeg,'FFmpeg is required for native progress evidence'
    captured=Event()
    with path.with_suffix('.log').open('wb') as log:
        proc=subprocess.Popen(
            [ffmpeg,'-y','-loglevel','error','-progress','pipe:1','-stats_period','0.1',
             '-f','gdigrab','-framerate','30','-draw_mouse','1','-offset_x',str(x),
             '-offset_y',str(y),'-video_size',f'{width}x{height}','-i','desktop',
             '-vf','scale=trunc(iw/2)*2:trunc(ih/2)*2',
             '-c:v','libx264','-preset','ultrafast','-crf','25','-pix_fmt','yuv420p',str(path)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log)
        def drain_progress():
            for line in proc.stdout:
                key,sep,value=line.strip().partition(b'=')
                if sep and key==b'frame' and value.strip().isdigit() and int(value)>=15:
                    captured.set()
        reader=Thread(target=drain_progress,daemon=True)
        reader.start()
        try:
            assert captured.wait(12) and proc.poll() is None, 'No native paused pre-roll frames encoded before Resume'
            yield
        finally:
            if proc.poll() is None:
                try:
                    proc.stdin.write(b'q\n')
                    proc.stdin.flush()
                    proc.wait(6)
                except (BrokenPipeError,subprocess.TimeoutExpired):
                    proc.kill()
                    proc.wait(3)
            reader.join(3)
            proc.stdout.close()
            proc.stdin.close()
            if proc.returncode:
                path.unlink(missing_ok=True)


def analyse_video(path,rect,rows,track,stall_seconds):
    """Observe every frame of the real desktop capture, never a fixture hero frame."""
    from PIL import Image
    x,top,right,bottom=rect
    # Chromium UIA bounds on a DataItem enclose accessible objects, not
    # the CSS row box. A hidden ETA/progress control can move those bounds
    # without moving the card. Measure the physical pitch from unchanged
    # neighboring native rows and center the bands on the real paused rail.
    pitch=rows[3][1]-rows[2][1]
    assert 52<=pitch<=128 and abs((rows[4][1]-rows[3][1])-pitch)<=1,rows
    row_ys=[(track[1]+track[3])//2 +(i-1)*pitch-top for i in range(len(rows))]
    bx=track[0]-x+4
    bw=track[2]-track[0]-8
    by=row_ys[0]-2
    bh=row_ys[-1]-by+3
    assert bx>=0 and bw>=150 and by>=0 and row_ys[-1]+2<bottom-top
    # yuv420 crop input requires even origins; round origins down and adjust
    # relative positions. Request RGB before cropping to preserve chroma.
    f=subprocess.Popen([shutil.which('ffmpeg'),'-hide_banner','-loglevel','error','-i',str(path),
                         '-vf',f'format=rgb24,crop={bw}:{bh}:{bx}:{by}:exact=1',
                         '-f','rawvideo','-pix_fmt','rgb24','-'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    counters=[]
    try:
        index=0
        while raw:=f.stdout.read(bw*bh*3):
            assert len(raw)==bw*bh*3,'Incomplete decoded native frame'
            frame=Image.frombytes('RGB',(bw,bh),raw)
            pixels=frame.load()
            def band(y,color,tol):
                # Pixel band is mapped from the real paused UIA rail, and
                # repeated to the same relative height in each measured row.
                runs=[longest((pixels[ix,iy] for ix in range(bw)),color,tol)
                      for iy in range(y-by-1,y-by+2)]
                return sorted(runs)[1]  # at least two adjacent physical rows
            active=band(row_ys[0],COLOR_ACTIVE,28)
            neutral=band(row_ys[0],COLOR_TRACK,8)
            paused=band(row_ys[1],COLOR_MUTED,28)
            unwanted=[max(band(y,COLOR_ACTIVE,28),band(y,COLOR_MUTED,28),
                          band(y,COLOR_TRACK,8)) for y in row_ys[2:]]
            counters.append([index,active,neutral,paused,*unwanted])
            index+=1
        assert f.wait(timeout=15)==0, f.stderr.read().decode(errors='replace')
    finally:
        if f.poll() is None:
            f.kill()
            f.wait(timeout=5)
        f.stdout.close()
        f.stderr.close()
    # Determinate filling plus neutral remainder exposes zero-fill active
    # rails too. Before Resume and after completion neither should exist.
    present=lambda s:s[1]>=7 or s[2]>=20
    active_indexes=[i for i,s in enumerate(counters) if present(s)]
    assert active_indexes,'No real active progress rail visible in video'
    first,last=active_indexes[0],active_indexes[-1]
    assert first>=1 and last+8<len(counters), (first,last,len(counters))
    assert active_indexes==list(range(first,last+1)), 'Active progress rail flickered out of the video'
    assert last-first>=int(stall_seconds*26), (first,last,stall_seconds)
    filling=[s[1] for s in counters[first:last+1]]
    assert max(filling)-min(filling)>20, 'Visible active rail did not advance'
    widest=0
    for width in filling:
        # Accept a subpixel/chroma edge fluctuation, not a visual reset.
        assert width+4>=widest, 'Visible useful progress moved backward'
        widest=max(widest,width)
    paused=[s[3] for s in counters[first:last+1]]
    assert min(paused)>=12 and max(paused)-min(paused)<=5, 'Paused partial rail absent or moving'
    assert all(max(s[4:])<18 for s in counters[first:last+1]), 'An inactive row rendered an unnecessary rail'
    return dict(frames=len(counters),first_active_frame=first,last_active_frame=last,
                active_min_pixels=min(filling),active_max_pixels=max(filling),
                paused_min_pixels=min(paused),paused_max_pixels=max(paused),flicker_frames=0)


def run(exe,out):
    if os.name!='nt' or os.getenv('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Disposable hosted Windows CI only')
    if not shutil.which('ffmpeg'):
        raise RuntimeError('FFmpeg is required for continuous native evidence.')
    commit,digest=require_expected_receipt(exe,(None,None))
    out.mkdir(parents=True,exist_ok=True)
    manifest=NativeManifest(out/'CAPTURE-MANIFEST.json',exe,'native Windows UI Automation and real desktop pixels (no DevTools)')
    orig=screen_mode()
    report={'commit':commit,'sha256':digest,'checks':{},'fixture_expected_sha256':DIGEST,
            'limit':'Hosted Windows native desktop. UI Automation identity is an accessibility-level proxy for remounting; video confirms visible continuity, not internal DOM identity. No inspection port, debug build, or app injection.'}
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-nova-progress-',ignore_cleanup_errors=True) as tmp, ThreadingHTTPServer(('127.0.0.1',0),Fixture) as server:
            server.release_body=Event();server.stalled=Event();server.state_lock=Lock()
            server.request_spans=[];server.sent=0;server.probe_bytes=0
            Thread(target=server.serve_forever,daemon=True).start()
            profile=Path(tmp);config=profile/'Roaming'/'YouWantDownload'
            config.mkdir(parents=True)
            dest=profile/'Downloads';dest.mkdir()
            (config/'interface-design').write_text('v2\n')
            (config/'startup-choice-v1').write_text('dismissed\n')
            url=f'http://127.0.0.1:{server.server_port}/active.bin'
            phase=['queued','paused','completed','queued','paused']
            seeded=[]
            for index,(key,name) in enumerate(NAMES.items()):
                downloaded=SIZE if index==2 else AT_STALL if index==1 else 0
                seeded.append(dict(id=key,fileName=name,url=url if index==0 else f'{url}?unused={index}',
                    directory=str(dest),target=str(dest/name),status=phase[index],total=SIZE,downloaded=downloaded,
                    queueHeld=index==3, createdAt=f'2026-12-01T10:00:{59-index:02d}Z',
                    parts=[dict(start=0,end=SIZE-1)] if index==1 else [],
                    sha256=DIGEST if index==0 else ''))
                if index==1:
                    (dest/f'.ywd-{key}-0.part').write_bytes(CHUNK*(AT_STALL//len(CHUNK)))
                if index==2:
                    (dest/name).write_bytes(CHUNK*(SIZE//len(CHUNK)))
            # Force the actual list to window its rows; keep the mixed-state
            # fixtures near the first visible boundary and interact at a
            # non-zero scroll position.
            for index in range(50):
                name=f'Nova {index:02d} earlier history.bin' if index<2 else f'Nova untouched history {index+1:02d}.bin'
                seeded.append(dict(id=f'nova-history-{index}',fileName=name,url=f'{url}?history={index}',
                    directory=str(dest),target=str(dest/name),status='paused',total=SIZE,downloaded=0,
                    createdAt=(f'2026-12-01T10:01:0{index}Z' if index<2 else '2026-12-01T09:00:00Z')))
            # The live row is paused until the real Play control is clicked;
            # begin both video and instrumentation before any payload arrives.
            seeded[0]['status']='paused'
            write_json(config/'downloads.json',dict(items=seeded,
                settings=dict(concurrency=1,segments=1,downloadDirectory=str(dest),autoPaste=False)))
            env=dict(os.environ,APPDATA=str(config.parent),LOCALAPPDATA=str(profile/'Local'),
                     USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
            for key in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):
                env.pop(key,None)
            with (out/'app.log').open('wb') as log:
                proc=subprocess.Popen([str(exe)],cwd=profile,env=env,stdout=log,stderr=subprocess.STDOUT)
            try:
                d=Desktop(backend='uia')
                wnd=wait(lambda:next((w for w in d.windows(title='You Want Download')
                   if w.is_visible() and w.element_info.process_id==proc.pid),None),'Native app window missing',35)
                work=wintypes.RECT();user32=ctypes.windll.user32
                if not user32.SystemParametersInfoW(0x0030,0,ctypes.byref(work),0):raise ctypes.WinError()
                width,height=min(1280,work.right-work.left-32),min(980,work.bottom-work.top-30)
                width,height=width//2*2,height//2*2
                assert width>=850 and height>=650,(width,height)
                assert user32.SetWindowPos(ctypes.c_void_p(wnd.handle),0,work.left+12,work.top+10,width,height,0x14)
                wnd.set_focus()
                pick(wnd,'Search or paste a link',('Button',),True,25)
                # Default history ordering is not a fixture contract. Set
                # an actual sort in the app, before
                # recording, so mixed rows are adjacent and don't reorder.
                click(wnd,'Filter and sort',('Button',),False,12)
                click(wnd,'Name',('Button',),False,12)
                click(wnd,'Filter and sort',('Button',),False,12)
                grid=pick(wnd,'Downloads',('DataGrid','Table'),False,15)
                initial=wait(lambda:current_rows(grid),'Actual mixed-state fixture rows are absent',20)
                original_positions=positions(initial)
                report['native_scroll']=dict(grid=rc(grid), before=original_positions, attempts=[])
                original_top=original_positions[0][1]
                gr=grid.rectangle()
                pitch=original_positions[3][1]-original_positions[2][1]
                tops=[r[1] for r in original_positions]
                # Actual observed accessible boxes have internal gaps (e.g.
                # 428..466, 489..527, 556..594), unlike their visual rows.
                assert 52<=pitch<=128 and all(abs((b-a)-pitch)<=8 for a,b in zip(tops,tops[1:])), original_positions
                report['native_scroll']['initial_native_pitch_px']=pitch
                assert original_top>gr.top+20, ('No native rows above the anchored fixture',original_positions,rc(grid))
                hover=((gr.left+gr.right)//2,gr.top+min(160,gr.height()//2))
                mouse.move(coords=hover)
                time.sleep(.15)
                target_top=gr.top+max(16,min(72,(gr.height()-(original_positions[-1][3]-original_top))//2))
                # Use genuine high-resolution Win32 wheel input, not a
                # programmatic DOM scroll. Full 120-unit notches can move
                # multiple rows and clip a participant on a compact desktop.
                # Wait after each delivery for WebView wheel composition.
                wheel=ctypes.windll.user32.mouse_event
                wheel.argtypes=[wintypes.DWORD,wintypes.DWORD,wintypes.DWORD,wintypes.DWORD,ctypes.c_size_t]
                top=original_top
                settled=None
                for attempt in range(12):
                    delta=(-1 if top>target_top else 1)*(120 if attempt==5 and top==original_top else 40)
                    wheel(0x0800,0,0,delta & 0xFFFFFFFF,0)
                    time.sleep(.40)
                    rows=current_rows(grid)
                    measured=positions(rows) if rows else None
                    report['native_scroll']['attempts'].append(dict(wheel_delta=delta, rows=measured))
                    if measured:
                        top=measured[0][1]
                        dy=original_top-top
                        if (dy>=10 and all(abs(b[1]-(a[1]-dy))<=1 and abs(b[3]-(a[3]-dy))<=1
                                          for a,b in zip(original_positions,measured))
                            and top>=gr.top+4 and measured[-1][3]<=gr.bottom-4):
                            settled=measured
                            break
                    else:
                        # Return by one incremental gesture if the prior
                        # gesture sent the anchor out of UIA view.
                        wheel(0x0800,0,0,(-delta) & 0xFFFFFFFF,0)
                        time.sleep(.40)
                if settled is None:
                    img=out/'native-scroll-diagnostic.png'
                    wnd.capture_as_image().save(img)
                    manifest.add_window(img,wnd,'Diagnostic: native scroll gate failed','classic','en')
                    raise AssertionError(f'Native grid did not settle with all mixed rows visibly scrolled: {report["native_scroll"]}')
                mouse.move(coords=(gr.left+14,gr.top-12)) # no hover veil on the pixels being inspected
                scroll_delta=original_top-settled[0][1]
                click(wnd,'Select '+NAMES['nova-paused'],('CheckBox',),False,12)
                mouse.move(coords=(gr.left+14,gr.top-12))
                baseline=out/'native-mixed-before-transfer.png'
                wnd.capture_as_image().save(baseline)
                manifest.add_window(baseline,wnd,'Mixed-state progress test before transfer','classic','en')
                pre=snapshot(grid)
                report['native_before']=pre
                assert pre[1]['checked']==1 and pre[1]['rail'] and pre[0]['rail'] is None,pre
                assert all(item['rail'] is None for item in pre[2:]),pre
                assert [item['row'] for item in pre]==settled, 'Selecting while scrolled moved the native list'
                expected_rows=[s['row'] for s in pre]
                def check_row_anchors(values):
                    assert [s['row'] for s in values]==expected_rows, 'Transfer update moved native row or scroll geometry'
                def inspect_active():
                    values=snapshot(grid)
                    check_row_anchors(values)
                    assert values[1]['checked']==1 and values[1]['rail']==pre[1]['rail']
                    assert all(s['rail'] is None for s in values[2:]), 'An inactive row has an accessible progress rail'
                    return values if values[0]['rail'] and 'Downloading' in values[0]['labels'] else None
                r=wnd.rectangle()
                region=(r.left,r.top,r.width(),r.height())
                video=out/'nova-native-progress.mp4'
                def screenshot(name):
                    img=out/(name+'.png');wnd.capture_as_image().save(img)
                    manifest.add_window(img,wnd,name,'classic','en')
                with record_with_preroll(video,region):
                    click(wnd,'Resume '+NAMES[LIVE],('Button',),False,12)
                    mouse.move(coords=(gr.left+14,gr.top-12))
                    first=wait(inspect_active,'Active progress never reached the native accessibility tree',8)
                    wait(server.stalled.is_set,'Server did not reach deliberate no-body window',10)
                    assert not server.release_body.is_set()
                    clock=time.monotonic();bytes_before=server.sent
                    def zero():
                        state=inspect_active()
                        if not state:
                            return None
                        report['last_stall_labels']=state[0]['labels']
                        # At compact widths the per-file speed is hidden. This fixture has
                        # exactly one transferring row, so its native total is also its speed.
                        totals=[c.window_text() for c in wnd.descendants(control_type='Text')
                                if c.is_visible() and c.window_text() in ('0 B/s','↓ 0 B/s')]
                        report['last_stall_zero_speed_readouts']=totals
                        return state if '0 B/s' in state[0]['labels'] or totals else None
                    stalled=wait(zero,'Actual transfer speed never reached 0 B/s during the held response',9)
                    screenshot('native-active-during-stall')
                    while time.monotonic()-clock<5:time.sleep(.12)
                    retry_until=time.monotonic()+1.5
                    while True:
                        try:
                            stalled_late=zero()
                            break
                        except KeyError as error:
                            # UIA may briefly retire a descendant during enumeration.
                            # Only retry this missing-control-type error, not a missing rail.
                            if error.args!=(None,) or time.monotonic()>=retry_until:
                                raise
                            time.sleep(.10)
                    assert stalled_late,'Active progress or the actual zero-rate state disappeared in the stall'
                    stall_seconds=time.monotonic()-clock
                    assert server.sent==bytes_before, ('Server wrote during deliberate stall', bytes_before, server.sent)
                    assert bytes_before-server.probe_bytes==AT_STALL, (bytes_before, server.probe_bytes,server.request_spans)
                    server.release_body.set()
                    wait(lambda:server.sent>bytes_before+len(CHUNK),'Response did not truly resume',6)
                    resumed=wait(inspect_active,'Active rail absent after network recovery',6)
                    screenshot('native-active-after-stall')
                    wait(lambda:(dest/NAMES[LIVE]).exists(),'Verified file missing after response resumed',17)
                    def completion():
                        values=snapshot(grid)
                        check_row_anchors(values)
                        return values if values[0]['rail'] is None and 'Completed' in values[0]['labels'] else None
                    completed=wait(completion,'Completed row did not settle with track hidden',9)
                    assert completed[1]['checked']==1 and completed[1]['rail']==pre[1]['rail']
                    assert all(s['rail'] is None for s in completed[2:]),completed
                    screenshot('native-completed-track-hidden')
                    time.sleep(.6) # clean post-roll for frame-by-frame absence assertions
                assert video.is_file() and video.stat().st_size>10000,'Native video missing or too small'
                assert sha256((dest/NAMES[LIVE]).read_bytes()).hexdigest()==DIGEST
                assert server.probe_bytes<=1 and server.sent==SIZE+server.probe_bytes, (
                    f'Unexpected HTTP payload: {server.sent} including {server.probe_bytes} probe bytes',server.request_spans)
                report['probe_bytes']=server.probe_bytes
                active_samples=[first[0],stalled[0],stalled_late[0],resumed[0]]
                assert len({tuple(s['track_id']) for s in active_samples})==1, 'Active track UIA identity changed'
                assert len({s['rail'] for s in active_samples})==1,'Active native rail changed bounds'
                pixel_proof=analyse_video(video,rc(wnd),expected_rows,pre[1]['rail'],stall_seconds)
                report.update(checks=dict(continuous_native_video=True,active_track_stable=True,no_extra_inactive_tracks=True,
                    muted_paused_partial=True,stable_layout_and_selection=True,stable_nonzero_scroll=True,
                    native_stall_zero_speed=True,verified_download=True), trace=dict(before=pre,
                    active=active_samples, completed=completed, observed_wheel_offset_px=scroll_delta,
                    video_frames=pixel_proof),active_samples=len(active_samples),stall_seconds=round(stall_seconds,3),
                    stall_bytes=bytes_before,body_bytes=server.sent,requests=server.request_spans,
                    video_sha256=sha256(video.read_bytes()).hexdigest())
            except Exception:
                try:
                    img=out/'native-failure-diagnostic.png'
                    wnd.capture_as_image().save(img)
                    manifest.add_window(img,wnd,'Diagnostic: native progress acceptance failed','classic','en')
                except Exception:
                    pass
                raise
            finally:
                server.release_body.set()
                if proc.poll() is None:subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
                server.shutdown()
    except Exception as e:
        report['error']=f'{type(e).__name__}: {e}'
        raise
    finally:
        write_json(out/'run-notes.json',report)
        if orig:win32api.ChangeDisplaySettings(orig,0)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    cli.add_argument('--out',required=True,type=lambda x:Path(x).resolve())
    args=cli.parse_args()
    run(args.exe,args.out)
