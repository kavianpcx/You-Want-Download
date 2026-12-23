"""Run the exact packaged Windows application against real local HTTP fixtures for 7200 seconds."""
import argparse
from collections import Counter, defaultdict
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
from threading import Event, Lock, Thread
import time

import psutil
from pywinauto import Desktop
import win32gui

from windows_design_v2_qa import click, pick, wait
from windows_portable_capture import require_expected_receipt

SIZE=10*1024*1024
WIDE_SIZE=256*1024*1024
BLOCK=bytes((n*17+n//13)&255 for n in range(4096))*256
DIGESTS={total:sha256() for total in (SIZE,WIDE_SIZE)}
for total,digest in DIGESTS.items():
    for _ in range(total//len(BLOCK)):digest.update(BLOCK)
DIGESTS={total:digest.hexdigest() for total,digest in DIGESTS.items()}

def size_for(path):
    return WIDE_SIZE if path.endswith('-wide.bin') else SIZE


class Workload(ThreadingHTTPServer):
    daemon_threads = True
    # Default HTTPServer listen backlog is 5. This loopback fixture isn't
    # intended to throttle the app's legitimate 64-connection bursts at
    # TCP accept (server bandwidth/concurrency profiles have separate tests).
    request_queue_size = 128

    def handle_error(self, request, client_address):
        # Pausing and intentionally dropping an active Range may close the
        # connection while HTTPServer is waiting for the next keep-alive request.
        import sys
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        return super().handle_error(request, client_address)

    def __init__(self):
        super().__init__(('127.0.0.1', 0), Fixture)
        self.lock = Lock()
        self.counters = Counter()
        self.paths = Counter()
        self.spans = defaultdict(list)
        self.first_payload = Counter()
        self.requests_by_path = defaultdict(Counter)
        self.pause_gates = {}
        self.allow_retry = set()
        self.dropped = set()
        self.active = 0


class Fixture(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *_):
        pass

    def do_HEAD(self):
        self.serve(head=True)

    def do_GET(self):
        self.serve(head=False)

    def serve(self, head):
        path = self.path
        if not re.fullmatch(r'/c[0-9]{4,}-[A-Za-z0-9.]+', path):
            self.send_error(404)
            return
        rng = self.headers.get('Range')
        total=size_for(path)
        start, end = 0, total - 1
        if rng:
            match = re.fullmatch(r'bytes=(\d+)-(\d+)', rng)
            if match:
                start, end = map(int, match.groups())
            if not match or not 0 <= start <= end < total:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{total}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
        normal = not head and start != end
        with self.server.lock:
            self.server.counters['requests'] += 1
            self.server.requests_by_path[path]['head' if head else 'body' if normal else 'probe'] += 1
            reject=normal and path=='/c0001-interrupt.bin' and path in self.server.dropped and path not in self.server.allow_retry
            if reject:
                self.server.counters['503']+=1
        if reject:
            self.send_response(503)
            self.send_header('Content-Length','0')
            self.end_headers()
            return
        with self.server.lock:
            if normal:
                self.server.active += 1
                self.server.spans[path].append((start,end))
                self.server.counters['peak_active_requests'] = max(self.server.counters['peak_active_requests'], self.server.active)
            drop = normal and 'interrupt' in path and path not in self.server.dropped and end-start >= 131072
            if drop:
                self.server.dropped.add(path)
                self.server.counters['interrupted'] += 1
        sent = 0
        try:
            self.send_response(206 if rng else 200)
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('ETag', '"nova-two-hour-v1"')
            self.send_header('Content-Length', str(end-start+1))
            self.send_header('Content-Type', 'application/octet-stream')
            if rng:
                self.send_header('Content-Range', f'bytes {start}-{end}/{total}')
            self.end_headers()
            if head:
                return
            for offset in range(start, end+1, 65536):
                begin=offset%len(BLOCK)
                count=min(65536,end-offset+1)
                chunk=(BLOCK[begin:begin+count] if begin+count<=len(BLOCK) else
                       BLOCK[begin:]+BLOCK[:begin+count-len(BLOCK)])
                self.wfile.write(chunk)
                sent += len(chunk)
                if normal and sent==len(chunk):
                    with self.server.lock:
                        self.server.first_payload[path]+=len(chunk)
                        pause_gate=self.server.pause_gates.get(path)
                    if pause_gate is not None:
                        # Keep a real response in progress until the native
                        # Pause action completes; not vulnerable to UIA startup
                        # or runner timing after the first bytes are flushed.
                        pause_gate.wait(20)
                    elif 'slow' in path:
                        time.sleep(5)
                if drop:
                    self.close_connection = True
                    return
                if normal:
                    time.sleep(.025 if 'wide' in path else .006)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        finally:
            with self.server.lock:
                self.server.counters['server_payload_written'] += sent
                self.server.paths[path] += sent
                if normal:
                    self.server.active -= 1


def main(exe, out, native_helper):
    if os.name != 'nt' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        raise RuntimeError('Disposable hosted Windows runner required')
    commit, exact = require_expected_receipt(exe, ('',''))
    out.mkdir(parents=True, exist_ok=False)
    report = dict(commit=commit, portable_sha256=exact, durationSeconds=0, verifiedFiles=0,
        native_helper_sha256=file_digest(native_helper), cycles=[], observations=[],
        started=datetime.now(timezone.utc).isoformat(),
        limitations=[
            'Actual packaged Windows app and native helper; UI Automation, Win32 window sizes, saved history and file hashes. No desktop debugger or fixture app build.',
            'The harness supplies native messaging frames in place of the browser. The browser extension itself is covered in its separate browser lane.',
            'IPv4 loopback fixtures, not the owner CDN. Server payload written includes range probes and may not equal bytes consumed by the client.',
            'SHA-256 is independently verified by the harness. Browser import has no expected-hash input, so it does not mark a trusted in-app checksum.',
            'Temporary bytes are sampled logical bytes on the destination, not a physical disk high-water mark.',
            'Live application HTTP byte and socket diagnostics are not persisted; server body/request counters represent this stress run.'
        ])
    destination = out/'two-hour.json'
    def persist():
        tmp=destination.with_suffix('.tmp')
        tmp.write_text(json.dumps(report,indent=2),encoding='utf-8')
        tmp.replace(destination)

    started = None
    with tempfile.TemporaryDirectory(prefix='nova-2h-',ignore_cleanup_errors=True) as name, Workload() as source:
        thread=Thread(target=source.serve_forever,daemon=True)
        thread.start()
        tmp=Path(name); saved=tmp/'roaming'/'YouWantDownload'; saved.mkdir(parents=True)
        dst=tmp/'downloads';dst.mkdir()
        (saved/'interface-design').write_text('v2\n')
        (saved/'startup-choice-v1').write_text('dismissed\n')
        queue=dict(id='nova-stress-queue',name='Nova stress queue',concurrency=2)
        seed=dict(items=[],queues=[queue],settings=dict(concurrency=3,segments=64,segmentsAuto=False,
            downloadDirectory=str(dst),autoPaste=False,retries=1,autoExtract=False))
        history=saved/'downloads.json'
        history.write_text(json.dumps(seed),encoding='utf-8')
        base=f'http://127.0.0.1:{source.server_port}'
        env=dict(os.environ,APPDATA=str(saved.parent),LOCALAPPDATA=str(tmp/'local'),USERPROFILE=str(tmp),
            WEBVIEW2_USER_DATA_FOLDER=str(tmp/'webview'))
        for key in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):
            env.pop(key,None)
        proc=subprocess.Popen([str(exe)],cwd=tmp,env=env)
        monitor=psutil.Process(proc.pid)
        desk=Desktop(backend='uia')
        def window(title,pid):
            return next((w for w in desk.windows(title=title) if w.is_visible()
                         and w.element_info.process_id==pid),None)
        def review():
            for child in monitor.children():
                found=window('You Want Download - Review browser downloads', child.pid)
                if found is not None and Path(child.exe()).resolve() == exe:
                    return found
            return None
        def state():
            try:
                return json.loads(history.read_text(encoding='utf-8-sig'))
            except (OSError,ValueError):
                return {}
        def rows(names):
            current={j['fileName']:j for j in state().get('items',[]) if j['fileName'] in names}
            return current if all(n in current for n in names) else None
        def persisted_status(name, expected):
            return (rows([name]) or {}).get(name,{}).get('status')==expected
        def owned_partial_bytes(download_id):
            assert re.fullmatch(r'[0-9a-f]{32}', download_id), 'Invalid controlled fixture job ID'
            folder=dst/'.ywd-cache'/download_id
            total=0
            for part in folder.glob(f'.ywd-{download_id}-*.part'):
                if not re.fullmatch(rf'\.ywd-{download_id}-(?:single-)?[0-9]+\.part',part.name):
                    continue
                try:
                    total+=part.stat().st_size
                except FileNotFoundError:
                    pass
            return total
        def observe(mark):
            processes=[monitor]+monitor.children(recursive=True)
            def metric(fn):
                total=0
                for process in processes:
                    try: total+=fn(process)
                    except (psutil.NoSuchProcess,psutil.AccessDenied): pass
                return total
            report['observations'].append(dict(elapsedSeconds=round(time.monotonic()-started,3),
                phase=mark, treeRSS=metric(lambda p:p.memory_info().rss),
                treeHandles=metric(lambda p:p.num_handles()),
                treeTCP=metric(lambda p:len(p.net_connections(kind='tcp'))),
                treeCPUSeconds=metric(lambda p:p.cpu_times().user+p.cpu_times().system),
                volumeUsedBytes=shutil.disk_usage(dst).used))
        def tmp_bytes():
            total=0
            for path in dst.rglob('*'):
                try:
                    if path.is_file() and (path.name.startswith('.ywd-') or '.ywd-cache' in path.parts):
                        total+=path.stat().st_size
                except FileNotFoundError: pass
            return total
        def button(parent,name,seconds=12):
            def find():
                return next((c for c in parent.descendants()
                    if c.element_info.control_type=='Button' and c.window_text()==name
                    and c.is_visible() and c.is_enabled()),None)
            return wait(find,'Enabled UIA button did not appear: '+name,seconds)
        def press(parent,name,seconds=12):
            button(parent,name,seconds).click_input()
        try:
            w=wait(lambda:window('You Want Download', proc.pid),'Exact Nova window did not appear',35)
            pick(w,'Search or paste a link',('Button',),True,25)
            work=wintypes.RECT()
            if not ctypes.windll.user32.SystemParametersInfoW(0x0030,0,ctypes.byref(work),0):
                raise ctypes.WinError()
            width,height=min(1280,work.right-work.left-10),min(800,work.bottom-work.top-10)
            assert width>=800 and height>=560,(width,height)
            work_origin=(work.left+4,work.top+4)
            resize=lambda x,y:win32gui.SetWindowPos(w.handle,0,*work_origin,x,y,0x14)
            resize(width,height)
            def mode(auto):
                # Apply the real user preference; wait for its ordinary saved state.
                if bool(state().get('settings',{}).get('segmentsAuto')) != auto:
                    press(w,'Settings')
                    click(w,'Network',('TabItem','Button'))
                    control=pick(w,'Adaptive connections',('CheckBox','Button'))
                    # V2 intentionally hides the shared submit control and
                    # saves ordinary checkbox changes on a real change event.
                    control.click_input()
                    wait(lambda:bool(state().get('settings',{}).get('segmentsAuto'))==auto,
                         'Adaptive Connections preference did not persist',12)
                    press(w,'All downloads')
                actual=state().get('settings',{})
                assert actual.get('segments')==64,actual
            def import_batch(names, queued):
                origin='chrome-extension://bbgoclldighafaailfbnaobahnoagabm/'
                packet=json.dumps({'links':[f'{base}/{n}' for n in names]}).encode('utf-8')
                response=subprocess.run([str(native_helper),origin],cwd=tmp,env=env,check=True,
                    input=struct.pack('<I',len(packet))+packet,capture_output=True,timeout=12).stdout
                assert len(response)>=4 and struct.unpack('<I',response[:4])[0]==len(response)-4,response
                assert json.loads(response[4:])=={'ok':True},response
                modal=wait(review,'The exact executable did not open its separate native import window',25)
                modal.set_focus()
                pick(modal,f'{len(names)} links visible',('Text','DataItem'),True,15)
                click(modal,'Select all visible',('CheckBox','Button'))
                if queued:
                    click(modal,'Add to queue',('CheckBox','Button'))
                press(modal,('Add download to queue' if len(names)==1 else f'Add {len(names)} downloads to queue') if queued else ('Start download' if len(names)==1 else f'Start {len(names)} downloads'),20)
                wait(lambda: not win32gui.IsWindow(modal.handle),'Native review stayed open after accepting the batch',25)
                return wait(lambda: rows(names),'Batch rows did not persist',25)
            started=time.monotonic(); deadline=started+7200
            observe('start')
            cycle=0
            while time.monotonic()<deadline:
                cycle+=1
                auto=cycle%2==0
                queued=cycle%8==4
                # High-concurrency-size files exercise the real 64-worker ceiling
                # in both modes while small files keep varied pressure on the queue.
                wide=cycle%8 in (1,2)
                names=[f'c{cycle:04d}-interrupt.bin',f'c{cycle:04d}-slow.bin',
                       f'c{cycle:04d}-mixed.part01.rar',f'c{cycle:04d}-mixed.part02.rar']
                if wide:names.append(f'c{cycle:04d}-wide.bin')
                mode(auto)
                report['inFlight']={'cycle':cycle,'phase':'import','auto':auto,'files':names}
                persist()
                slow=names[1]
                pause_gate=Event()
                if not queued:
                    with source.lock:
                        source.pause_gates['/'+slow]=pause_gate
                sample=import_batch(names,queued)
                w.set_focus()
                if queued:
                    assert all(j.get('queueHeld') and j.get('queueId')==queue['id'] for j in sample.values()),sample
                    press(w,'Queues')
                    press(w,'Open queue: '+queue['name'])
                    press(w,'Start queue')
                    wait(lambda:(x:=rows(names)) and all(not j.get('queueHeld') for j in x.values()),'Queue release never persisted',16)
                    press(w,'All downloads')
                report['inFlight']['phase']='transfer'
                persist()
                if not queued:
                    try:
                        wait(lambda:source.first_payload.get('/'+slow,0)>0,
                             'No slow response body started',45)
                        # A server write only proves bytes entered its socket.
                        # Wait for this job's own nonempty part on disk before
                        # asking the real desktop to preserve that prefix.
                        job_id=sample[slow]['id']
                        committed_before_pause=wait(lambda:owned_partial_bytes(job_id),
                                                    'No slow bytes committed before Pause',12)
                        assert 0<committed_before_pause<SIZE,committed_before_pause
                        report['inFlight']['committedBeforePause']=committed_before_pause
                        press(w,f'Pause {slow}',12)
                        wait(lambda:persisted_status(slow,'paused'),
                             'Pause did not persist for the actual active download',15)
                        def retained_pause():
                            job=(rows([slow]) or {}).get(slow,{})
                            retained=job.get('downloaded',0)
                            actual=owned_partial_bytes(job_id)
                            return retained if job.get('status')=='paused' and SIZE>retained>=committed_before_pause and retained==actual else None
                        pause_data=wait(retained_pause,'Pause did not preserve the committed prefix in history and on disk',12)
                    finally:
                        pause_gate.set()
                        with source.lock:
                            source.pause_gates.pop('/'+slow,None)
                    press(w,f'Resume {slow}')
                else:
                    pause_data=0
                retried=set(); resized=0; selected=0; peak=0; first_complete=0
                finish_limit=time.monotonic()+120
                names_set=set(names)
                while time.monotonic()<finish_limit:
                    if not monitor.is_running():raise RuntimeError('The desktop process unexpectedly stopped')
                    peak=max(peak,tmp_bytes())
                    current=rows(names)
                    if current:
                        for n,j in current.items():
                            if j['status']=='error':
                                if n in retried:raise RuntimeError(f'Retry failed for {n}: {j.get("error","")}')
                                retried.add(n)
                                source.allow_retry.add('/'+n)
                                press(w,'Failed')
                                # The inspector can also expose Retry. Bind to the
                                # exact failed download row, not any visible Retry.
                                def file_retry():
                                    for row in w.descendants(control_type='DataItem'):
                                        if not row.is_visible():
                                            continue
                                        if not any(c.window_text()==f'Select {n}' for c in row.descendants(control_type='CheckBox')):
                                            continue
                                        return next((c for c in row.descendants(control_type='Button')
                                                     if c.window_text()=='Retry' and c.is_visible() and c.is_enabled()),None)
                                    return None
                                wait(file_retry, f'No row Retry button for {n}',12).click_input()
                                wait(lambda: not persisted_status(n,'error'), f'Retry did not change {n} status',15)
                                press(w,'All downloads')
                        if all(j['status']=='completed' and not j.get('cleanupPending') for j in current.values()):
                            first_complete=time.monotonic()
                            break
                    if resized<12:
                        fraction=[0,.18,.36,.56,.78,1,.86,.72,.56,.38,.2,0][resized]
                        resize(round(width+(800-width)*fraction),round(height+(560-height)*fraction))
                        resized+=1
                    if not selected and resized==8:
                        c=pick(w,f'Select {slow}',('CheckBox',),False,8)
                        try:c.iface_toggle.Toggle()
                        except Exception:c.click_input()
                        selected+=1
                    time.sleep(.17)
                resize(width,height)
                if not first_complete or not current:
                    raise RuntimeError(f'Cycle did not complete and clean up: {current}')
                verified=0
                for n,item in current.items():
                    expected_size=size_for('/'+n)
                    path=Path(item['target'])
                    if path.resolve().parent!=dst.resolve() or path.name!=n:
                        raise RuntimeError(f'Unexpected path in isolated transfer: {path}')
                    if path.stat().st_size!=expected_size or item['downloaded']!=expected_size or file_digest(path)!=DIGESTS[expected_size]:
                        raise RuntimeError(f'Final exact size/SHA-256 mismatch: {n}')
                    verified+=1
                    path.unlink()
                left=wait(lambda:(tmp_bytes(),) if tmp_bytes()==0 else None,'Temporary bytes did not settle to zero',15)[0]
                observe('completed-cycle')
                with source.lock:
                    payload={n:source.paths['/'+n] for n in names_set}
                    spans={n:list(source.spans['/'+n]) for n in names_set}
                    report['server']=dict(source.counters)
                report['verifiedFiles']+=verified
                report['cycles'].append(dict(cycle=cycle,auto=auto,cap=64,queued=queued,
                    queued_entries_released=len(names) if queued else 0,
                    paused_bytes=pause_data,manual_retries=len(retried),resize_steps=resized,
                    active_selection_actions=selected,verified_files=verified,
                    sampled_peak_logical_temp_bytes=peak,remaining_temp_bytes=left,
                    server_payload_bytes=payload,server_requested_body_ranges=spans))
                report['durationSeconds']=round(time.monotonic()-started,3)
                report.pop('inFlight',None)
                persist()
            assert report['durationSeconds']>=7200 and report['verifiedFiles']>=8
            assert {c['auto'] for c in report['cycles']}=={False,True}
            for field in ('paused_bytes','queued_entries_released','manual_retries','active_selection_actions'):
                assert any(c[field]>0 for c in report['cycles']), f'No real {field} observed'
            assert any(c['resize_steps']>=6 for c in report['cycles']),'No continuous resizing observed'
            assert report['server']['interrupted']>0 and report['server']['peak_active_requests']>1
            report['result']='pass'
        except BaseException as exc:
            report['result']='failed';report['error']=str(exc)
            # A timeout alone cannot distinguish a held/scheduled job from
            # transport backpressure or a browser import with stale settings.
            # Persist the actual failure-time state, not just the previous cycle.
            with source.lock:
                report['server']=dict(source.counters)
                flight=report.get('inFlight')
                if flight:
                    report['failureFixture']={n:dict(requests=dict(source.requests_by_path['/'+n]),
                        body_ranges=list(source.spans['/'+n]),
                        first_body_bytes=source.first_payload['/'+n], written_bytes=source.paths['/'+n])
                        for n in flight['files']}
                    for gate in source.pause_gates.values():
                        gate.set()
            snapshot=state()
            if flight:
                report['failureJobs']={j['fileName']: {k:j.get(k) for k in (
                        'status','downloaded','error','queueHeld','queueId','queueRetryAt','scheduledAt')}
                    for j in snapshot.get('items',[]) if j['fileName'] in flight['files']}
                # Distinguish stale disk state from genuinely stalled transfer or finalization.
                report['failurePublishedFiles'] = {
                    n:{'exists': (dst/n).is_file(),
                       'bytes': (dst/n).stat().st_size if (dst/n).is_file() else None}
                    for n in flight['files']
                }
                report['failureSettings']={k:snapshot.get('settings',{}).get(k) for k in (
                    'segments','segmentsAuto','concurrency','retries')}
                report['failureQueues']=[{k:q.get(k) for k in ('id','stopped','concurrency','stopAt')}
                    for q in snapshot.get('queues',[])]
                try:w.capture_as_image().save(out/'failure-window.png')
                except Exception:pass
            raise
        finally:
            if started is not None: report['durationSeconds']=round(time.monotonic()-started,3)
            persist()
            try:
                for child in monitor.children(recursive=True): child.terminate()
            except psutil.NoSuchProcess: pass
            if proc.poll() is None: proc.terminate();proc.wait(timeout=12)
            source.shutdown()
            thread.join(timeout=8)


def file_digest(path):
    digest=sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda:handle.read(1024*1024),b''):
            digest.update(chunk)
    return digest.hexdigest()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    parser.add_argument('--native-helper',required=True,type=lambda x:Path(x).resolve(strict=True))
    parser.add_argument('--out',required=True,type=lambda x:Path(x).resolve())
    args=parser.parse_args()
    main(args.exe,args.out,args.native_helper)
