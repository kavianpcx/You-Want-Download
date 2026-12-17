"""Release gate: exact clean executable, native interactions, real loopback bytes only."""
from argparse import ArgumentParser
import ctypes
from datetime import datetime, timedelta, timezone
from hashlib import file_digest, sha256, shake_256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
import time

CHUNK = 64 * 1024
TITLE = 'You Want Download'
REVIEW = TITLE + ' - Review browser downloads'
PACKAGE = ['Fixture volumes.part01.rar', 'Fixture volumes.part02.rar', 'Fixture volumes.part03.rar']
RESUME = 'a-pause-resume.bin'
RECOVER = 'b-restart-recovery.bin'
RETRY = 'c-manual-retry.bin'
DUE = 'd-scheduled.bin'
FUTURE = 'e-no-early-start.bin'


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


class Fixture:
    def __init__(self):
        # Distinct position-dependent bytes detect duplicated, truncated or
        # misordered segments; names test grouping, not archive extraction.
        sizes = {name: 12*1024**2 for name in PACKAGE}
        sizes.update({RESUME: 24*1024**2, RECOVER: 24*1024**2,
                      RETRY: 1*1024**2, DUE: 1024**2, FUTURE: 1024**2})
        self.payload = {name: shake_256(name.encode()).digest(size) for name, size in sizes.items()}
        self.expected = {name: sha256(value).hexdigest() for name, value in self.payload.items()}
        self.fast = Event()
        self.retry_ready = Event()
        self.closing = Event()
        self.lock = Lock()
        self.requests = []
        self.inflight = {}
        self.peak_files = 0
        self.peak_requests = {}

    def matching(self, name, start=0):
        with self.lock:
            return [row.copy() for row in self.requests[start:] if row['name'] == name]

    def handler(self):
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_HEAD(self):
                self.serve_payload(False)

            def do_GET(self):
                self.serve_payload(True)

            def serve_payload(self, send):
                from urllib.parse import unquote, urlsplit
                name = unquote(urlsplit(self.path).path.rsplit('/',1)[-1])
                body = fixture.payload.get(name)
                a, b = 0, len(body or b'')-1
                span = re.fullmatch(r'bytes=(\d+)-(\d*)', self.headers.get('Range',''))
                if span:
                    a = int(span[1])
                    if span[2]:
                        b = min(b, int(span[2]))
                status = (404 if body is None or (name == RETRY and not fixture.retry_ready.is_set())
                          else 416 if a > b else 206 if span else 200)
                row = dict(name=name, method=self.command, status=status, first=a, last=b,
                           received_at_epoch_s=time.time(), bytes=0,
                           substantial=(send and status < 300 and b-a+1 >= CHUNK*2))
                with fixture.lock:
                    fixture.requests.append(row)
                    if row['substantial']:
                        n = fixture.inflight[name] = fixture.inflight.get(name,0)+1
                        fixture.peak_files = max(fixture.peak_files, len(fixture.inflight))
                        fixture.peak_requests[name] = max(fixture.peak_requests.get(name,0), n)
                try:
                    if status >= 400:
                        self.send_error(status)
                        return
                    self.send_response(status)
                    self.send_header('Content-Length', str(b-a+1))
                    self.send_header('Content-Type','application/octet-stream')
                    self.send_header('ETag','"release-gate-'+fixture.expected[name][:12]+'"')
                    self.send_header('Accept-Ranges','bytes')
                    if span:
                        self.send_header('Content-Range',f'bytes {a}-{b}/{len(body)}')
                    self.end_headers()
                    if not send:
                        return
                    for i in range(a,b+1,CHUNK):
                        if fixture.closing.is_set():
                            return
                        block = body[i:min(i+CHUNK,b+1)]
                        self.wfile.write(block)
                        with fixture.lock:
                            row['bytes'] += len(block)
                        if i+len(block) <= b:
                            # Ensure enough time for native UI Automation and
                            # deliberately interrupted TCP requests on CI.
                            if name in (RESUME, RECOVER) and not fixture.fast.is_set():
                                time.sleep(.16)
                            elif name in PACKAGE:
                                time.sleep(.035)
                except (ConnectionError, OSError) as exc:
                    with fixture.lock:
                        row['close_during_io'] = {'kind':type(exc).__name__,'errno':exc.errno}
                finally:
                    with fixture.lock:
                        if row['substantial']:
                            fixture.inflight[name] -= 1
                            if not fixture.inflight[name]:
                                fixture.inflight.pop(name)

        return Handler


class FixtureServer(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True


def run_trial(executable, segments, out, record):
    from pywinauto import Desktop
    from windows_design_v2_qa import click, pick, wait

    fixture = Fixture()
    record['expected_sha256'] = fixture.expected
    with TemporaryDirectory(prefix='ywd-clean-fg-',ignore_cleanup_errors=True) as scratch, FixtureServer(('127.0.0.1',0),fixture.handler()) as server:
        server_thread = Thread(target=server.serve_forever,daemon=True)
        server_thread.start()
        root = Path(scratch)
        downloads = root/'Downloads'
        config = root/'Roaming'/'YouWantDownload'
        downloads.mkdir()
        config.mkdir(parents=True)
        (config/'interface-design').write_text('v2\n',encoding='utf-8')
        (config/'startup-choice-v1').write_text('dismissed\n',encoding='utf-8')
        data = config/'downloads.json'
        host = f'http://127.0.0.1:{server.server_port}'
        now = datetime.now(timezone.utc)
        due_at = now+timedelta(seconds=30)
        future = now+timedelta(days=5)
        names = [RESUME,RECOVER,RETRY,*PACKAGE,DUE,FUTURE]
        items = []
        for i,name in enumerate(names):
            # Conventional no-query file URL with encoded spaces.
            from urllib.parse import quote
            job = dict(id=f'fg-{i}',fileName=name,url=host+'/'+quote(name),
                       directory=str(downloads),target=str(downloads/name),status='queued',
                       createdAt=(now-timedelta(seconds=i)).isoformat())
            if name in (DUE,FUTURE):
                job.update(status='held',queueHeld=True,queueId='due' if name==DUE else 'future',queuePosition=1)
            items.append(job)
        queues = [dict(id='due',name='Scheduled once',concurrency=2,scheduledAt=due_at.isoformat(),
                       stopAt=(due_at+timedelta(hours=1)).isoformat()),
                  dict(id='future',name='Future weekly',concurrency=2,weeklySchedule=dict(
                      localTime=future.strftime('%H:%M'),endLocalTime='',timeZone='UTC',
                      weekdays=[int(future.strftime('%w'))],nextAt=future.isoformat()))]
        write_json(data,dict(items=items,queues=queues,settings=dict(concurrency=4,segments=segments,
                   downloadDirectory=str(downloads),networkMode='system',interfaces=[],retries=0,autoPaste=False)))
        env = {k:v for k,v in os.environ.items() if not k.startswith(('YWD_QA_', 'WEBVIEW2_', 'WAILS_'))}
        env.update(APPDATA=str(config.parent),LOCALAPPDATA=str(root/'Local'),USERPROFILE=str(root),
                   WEBVIEW2_USER_DATA_FOLDER=str(root/'WebView2'))
        desktop = Desktop(backend='uia')
        process = None

        def state():
            return json.loads(data.read_text(encoding='utf-8-sig'))

        def job(name):
            return next(j for j in state()['items'] if j['fileName']==name)

        def launch():
            nonlocal process
            process = subprocess.Popen([str(executable)],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
            w = wait(lambda:next((x for x in desktop.windows(title=TITLE) if x.is_visible() and
                          x.element_info.process_id==process.pid),None),'Native main window absent',35)
            pick(w,'Search or paste a link',('Button',),True,20)
            # Size the real desktop window before exercising its controls.
            user = ctypes.windll.user32
            assert user.SetWindowPos(ctypes.c_void_p(w.handle),0,0,0,1040,700,0x04)
            w.set_focus()
            return w

        def kill():
            nonlocal process
            if process and process.poll() is None:
                subprocess.run(['taskkill','/pid',str(process.pid),'/t','/f'],capture_output=True,check=False)
                process.wait(timeout=12)
            process = None

        def complete(name):
            return job(name)['status']=='completed' and (downloads/name).is_file() and (downloads/name).stat().st_size==len(fixture.payload[name])

        def partial(name):
            return any(row['bytes'] >= 2*CHUNK for row in fixture.matching(name)) and job(name)['status']=='downloading'

        def resumed(name, index):
            return any(row['substantial'] and row['status']==206 and
                       (row['first'] > 0 if segments==1 else row['first'] not in initial_ranges[name])
                       for row in fixture.matching(name,index))

        def after_stage(label, **details):
            record.setdefault('verified',{})[label] = details
            print(f'PASS [{segments} configured] {label}',flush=True)

        def invoke(w, label, kinds=('Button',)):
            control=pick(w,label,kinds,False,15)
            # UIA invoke respects the actual native control and avoids
            # coordinate occlusion when lists return an off-screen element.
            if hasattr(control,'invoke'):
                control.invoke()
            else:
                control.click_input()
            return control

        def select_bundle_review(total):
            inbox=config/'browser-inbox'
            inbox.mkdir(exist_ok=True)
            selected_links=[f'{host}/review-archive.part{i:02d}.rar' for i in range(1,14)]
            selected_links.extend(f'{host}/link-{i:03d}.zip' for i in range(total-13))
            scratch=inbox/'.write'
            write_json(scratch,dict(links=selected_links,created=datetime.now(timezone.utc).isoformat()))
            scratch.replace(inbox/'review.json')
            review=wait(lambda:next((x for x in desktop.windows(title=REVIEW) if x.is_visible()),None),
                        'Independent native browser import did not open',25)
            try:
                def num_selected(n):
                    return any(re.match(rf'^{n} selected\b',x.window_text())
                               for x in review.descendants(control_type='Text'))
                all_visible = pick(review,'Select all visible',('CheckBox',),True,20)
                all_visible.click_input()
                wait(lambda:num_selected(total),f'Native review selection did not reach {total}',20)
                group=pick(review,'review-archive.rar',('CheckBox',),True,15)
                named=pick(review,'review-archive.part01.rar',('CheckBox',),True,15)
                named.click_input()
                wait(lambda:num_selected(total-1),'Partial archive selection count was not reflected',15)
                assert group.get_toggle_state()==2,'Archive group did not expose native indeterminate state'
                invoke(review,'Cancel')
                wait(lambda:not any(x.is_visible() for x in desktop.windows(title=REVIEW)),
                    'Native import remained after Cancel',10)
            finally:
                if review.is_visible():
                    review.close()

        try:
            w = launch()
            # Resume file receives a real partial, not just HEAD/Range probes.
            wait(lambda:partial(RESUME) and partial(RECOVER),'No persisted in-flight fixture data',22)
            initial_ranges = {name:{r['first'] for r in fixture.matching(name) if r['substantial']} for name in (RESUME,RECOVER)}
            invoke(w,'Pause '+RESUME)
            wait(lambda:job(RESUME)['status']=='paused','Pause did not persist',12)
            assert not (downloads/RESUME).exists(),'Paused incomplete payload became a final file'
            with fixture.lock:
                boundary=len(fixture.requests)
            invoke(w,'Resume '+RESUME)
            wait(lambda:resumed(RESUME,boundary),'Native Resume did not request a real partial range',20)
            after_stage('pause-and-resume',resumed_from_partial=True)

            with fixture.lock:
                boundary=len(fixture.requests)
            assert partial(RECOVER) and not (downloads/RECOVER).exists(),'Recovery fixture unexpectedly finished before kill'
            kill()
            w=launch()
            wait(lambda:resumed(RECOVER,boundary),'Unexpected-termination restart did not recover a partial range',25)
            fixture.fast.set()
            after_stage('unexpected-termination-recovery',durable_profile_retained=True,resumed_from_partial=True)

            wait(lambda:all(complete(n) for n in (RESUME,RECOVER,*PACKAGE)),'Concurrent durable transfers did not finish',75)
            for name in (RESUME,RECOVER,*PACKAGE):
                assert digest(downloads/name)==fixture.expected[name],f'Wrong bytes after transfer: {name}'
            assert fixture.peak_files>=3,f'Only {fixture.peak_files} different files overlapped'
            assert state()['settings']['segments']==segments,'Connection setting changed during restore'
            for name in PACKAGE:
                if segments==1:
                    assert fixture.peak_requests.get(name)==1,'Single-connection archive piece unexpectedly used parallel requests'
                else:
                    assert fixture.peak_requests.get(name,0)>=2,f'No actual parallel byte ranges for {name}'
            after_stage('archive-parts-and-concurrency',sha256={name:fixture.expected[name] for name in PACKAGE},
                        max_distinct_files=fixture.peak_files,peak_requests_per_file=dict(fixture.peak_requests),
                        resumed_sha256=fixture.expected[RESUME],recovered_sha256=fixture.expected[RECOVER])

            wait(lambda:job(RETRY)['status']=='error','404 did not persist as a failed transfer',15)
            assert any(row['status']==404 for row in fixture.matching(RETRY)),'No actual 404 received'
            invoke(w,'Failed')
            pick(w,'Select '+RETRY,('CheckBox','DataItem'),True,15)
            fixture.retry_ready.set()
            invoke(w,'Retry')
            wait(lambda:complete(RETRY),'Native Retry did not durably complete',25)
            assert digest(downloads/RETRY)==fixture.expected[RETRY]
            invoke(w,'All downloads')
            after_stage('failed-and-native-retry',first_http_status=404,sha256=fixture.expected[RETRY])

            wait(lambda:complete(DUE),'Persisted due one-time queue did not auto-start and durably complete',40)
            assert digest(downloads/DUE)==fixture.expected[DUE]
            seen=fixture.matching(DUE)
            assert seen and all(r['received_at_epoch_s']>=due_at.timestamp()-.30 for r in seen),'Queue reached server before its scheduled start'
            assert job(DUE)['queueId']=='due' and job(DUE)['queuePosition']==1
            q=next(q for q in state()['queues'] if q['id']=='future')
            assert q['weeklySchedule']['timeZone']=='UTC' and job(FUTURE)['queueHeld'] and not fixture.matching(FUTURE)
            after_stage('one-time-queue-execution-and-future-weekly-persistence',
                        scheduled_utc=due_at.isoformat(),first_http_utc=datetime.fromtimestamp(seen[0]['received_at_epoch_s'],timezone.utc).isoformat(),
                        sha256=fixture.expected[DUE],future_held=True)

            if segments==1:
                for size in (13,200):
                    select_bundle_review(size)
                assert not any(row['name'].startswith(('review-','link-')) for row in fixture.requests)
                pick(w,'Add URL',('Button',),True,10)
                after_stage('native-browser-import',counts=[13,200],partial_group=True,no_network_before_submission=True)
        finally:
            fixture.closing.set()
            kill()
            server.shutdown()
            server_thread.join(3)
            write_json(out/f'http-{segments}.json',fixture.requests)
            try:
                persisted=state()
                record['final_states']=[{key:j.get(key) for key in ('fileName','status','queueId','downloaded','error')}
                                        for j in persisted['items']]
            except OSError:
                pass


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--exe',required=True,type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('--sha256',required=True)
    parser.add_argument('--commit',required=True)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--segments', nargs='+',choices=(1,4),type=int,default=[1,4])
    args=parser.parse_args()
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        parser.error('Requires a disposable GitHub-hosted Windows desktop.')
    if not re.fullmatch(r'[a-f0-9]{40}',args.commit) or digest(args.exe)!=args.sha256.lower():
        parser.error('Release portable did not match the independently supplied source commit and SHA-256.')
    args.out.mkdir(parents=True,exist_ok=True)
    report=dict(candidate=args.commit,executable_sha256=args.sha256,run_id=os.environ.get('GITHUB_RUN_ID'),
                limitations=['Isolated loopback payloads: no third-party Internet transfer or crafted malformed payloads.',
                    'Archive-like names exercise independent part bytes and native grouping; no extraction claimed.',
                    'Inbox-to-window gate, not separate proof of Chromium extension registration or native host handoff.'],
                profiles=[])
    for segments in dict.fromkeys(args.segments):
        record = dict(segments=segments,passed=False)
        report['profiles'].append(record)
        try:
            run_trial(args.exe,segments,args.out,record)
            record['passed'] = True
        except Exception as exc:
            import traceback
            record['error'] = str(exc)
            record['traceback'] = traceback.format_exc()
            print(record['traceback'],flush=True)
        write_json(args.out/'release-transfer-gate.json',report)
    if not all(p['passed'] for p in report['profiles']):
        raise SystemExit(1)


if __name__=='__main__':
    main()
