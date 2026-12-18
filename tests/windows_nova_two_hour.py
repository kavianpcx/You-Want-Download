"""QA-only mixed workload for the exact built Windows executable on a disposable runner.

The test uses localhost fixtures and WebView2's loopback automation port, enabled
only in this subprocess. It runs the real app and engine, not a QA instrumented
rebuild. Calls to the product's native binding isolate test setup and assertions;
Details and selection are exercised against actual rendered controls.
"""
import argparse
from collections import Counter
import ctypes
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
from threading import Lock, Thread
import time
from urllib.request import build_opener, ProxyHandler

import psutil
from playwright.sync_api import sync_playwright
import win32gui
import win32process

from windows_portable_capture import require_expected_receipt

SIZE = 10 * 1024 * 1024
DATA = bytes((n * 17 + n // 13) & 255 for n in range(4096)) * (SIZE // 4096)
DIGEST = sha256(DATA).hexdigest()
READ = '() => window.go.main.App.State()'
BOUND = 'args => window.go.main.App[args[0]](...args.slice(1))'


class Workload(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(('127.0.0.1', 0), Fixture)
        self.lock = Lock()
        self.counters = Counter()
        self.paths = Counter()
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
        start, end = 0, SIZE - 1
        if rng:
            match = re.fullmatch(r'bytes=(\d+)-(\d+)', rng)
            if match:
                start, end = map(int, match.groups())
            if not match or not 0 <= start <= end < SIZE:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{SIZE}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
        normal = not head and start != end
        with self.server.lock:
            self.server.counters['requests'] += 1
            if normal:
                self.server.active += 1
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
                self.send_header('Content-Range', f'bytes {start}-{end}/{SIZE}')
            self.end_headers()
            if head:
                return
            for offset in range(start, end+1, 65536):
                chunk = DATA[offset:min(offset+65536, end+1)]
                self.wfile.write(chunk)
                sent += len(chunk)
                if drop:
                    self.close_connection = True
                    return
                if normal:
                    time.sleep(.017 if 'slow' in path else .006)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        finally:
            with self.server.lock:
                self.server.counters['server_payload_written'] += sent
                self.server.paths[path] += sent
                if normal:
                    self.server.active -= 1


def until(fn, seconds, message):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = fn()
        if value:
            return value
        time.sleep(.14)
    raise RuntimeError(message)


def main(exe, out):
    if os.name != 'nt' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        raise RuntimeError('Disposable hosted Windows runner required')
    commit, exact = require_expected_receipt(exe, ('',''))
    out.mkdir(parents=True, exist_ok=False)
    report = dict(commit=commit, portable_sha256=exact, durationSeconds=0, verifiedFiles=0,
        cycles=[], observations=[], started=datetime.now(timezone.utc).isoformat(),
        limitations=['Behavioral QA uses a WebView2 loopback automation port and local HTTP sources.',
        'Server bytes written include range probes and may not equal bytes consumed by the client.',
        'IPv4 loopback; not the owner CDN. Browser-to-native import is checked in a separate native lane.'])
    destination = out/'two-hour.json'
    def persist():
        tmp=destination.with_suffix('.tmp')
        tmp.write_text(json.dumps(report,indent=2),encoding='utf-8')
        tmp.replace(destination)

    started = None
    with tempfile.TemporaryDirectory(prefix='nova-2h-') as name, Workload() as source:
        Thread(target=source.serve_forever,daemon=True).start()
        tmp=Path(name); saved=tmp/'roaming'/'YouWantDownload'; saved.mkdir(parents=True)
        dst=tmp/'downloads';dst.mkdir()
        (saved/'interface-design').write_text('v2\n')
        (saved/'startup-choice-v1').write_text('dismissed\n')
        seed=dict(items=[],settings=dict(concurrency=3,segments=32,downloadDirectory=str(dst),autoPaste=False,retries=1))
        (saved/'downloads.json').write_text(json.dumps(seed))
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        cdpendpoint=f'http://127.0.0.1:{port}'
        base=f'http://127.0.0.1:{source.server_port}'
        env=dict(os.environ,APPDATA=str(saved.parent),LOCALAPPDATA=str(tmp/'local'),USERPROFILE=str(tmp),
            WEBVIEW2_USER_DATA_FOLDER=str(tmp/'webview'),WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f'--remote-debugging-port={port}')
        env.pop('WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER',None)
        proc=subprocess.Popen([str(exe)],cwd=tmp,env=env)
        monitor=psutil.Process(proc.pid)
        def app_window():
            found=[]
            win32gui.EnumWindows(lambda w,_:found.append(w) if win32gui.IsWindowVisible(w) and
                win32process.GetWindowThreadProcessId(w)[1]==proc.pid and win32gui.GetWindowText(w)=='You Want Download' else None,None)
            return next(iter(found),None)
        direct=build_opener(ProxyHandler({}))
        def endpoint():
            try:
                with direct.open(cdpendpoint+'/json/version',timeout=1) as response:
                    return json.load(response)['webSocketDebuggerUrl']
            except OSError:
                return None
        try:
            hwnd=until(app_window,45,'Main native window did not open')
            ws=until(endpoint,45,'Private WebView2 observation endpoint unavailable')
            with sync_playwright() as pw:
                browser=pw.chromium.connect_over_cdp(ws,timeout=10000)
                page=until(lambda:next((p for c in browser.contexts for p in c.pages
                    if p.locator('#download-list').count()),None),35,'Main WebView missing')
                page.locator('html[data-interface-design="v2"].v2-shell-ready').wait_for(timeout=30000)
                def snapshot():
                    return page.evaluate(READ)
                def call(method,*args):
                    return page.evaluate(BOUND,[method,*args])
                def observe(mark):
                    processes=[monitor]+monitor.children(recursive=True)
                    def metric(fn):
                        total=0
                        for process in processes:
                            try: total+=fn(process)
                            except (psutil.NoSuchProcess,psutil.AccessDenied): pass
                        return total
                    # Cost sampled during, not mistaken for clean idle benchmark.
                    info=dict(elapsedSeconds=round(time.monotonic()-started,3),phase=mark,
                        treeRSS=metric(lambda p:p.memory_info().rss),treeHandles=metric(lambda p:p.num_handles()),
                        treeCPUSeconds=metric(lambda p:p.cpu_times().user+p.cpu_times().system),
                        diskBytes=shutil.disk_usage(dst).used)
                    report['observations'].append(info)
                def jobs(ids):
                    d={j['id']:j for j in snapshot()['items'] if j['id'] in ids}
                    return d if len(d)==len(ids) else None

                started=time.monotonic(); deadline=started+7200
                cycle=0
                while time.monotonic()<deadline:
                    cycle+=1
                    options=snapshot()['settings']
                    options.update(segments=(64 if cycle%2 else 32),segmentsAuto=not bool(cycle%2),retries=0)
                    call('UpdateSettings',options)
                    names=[f'c{cycle:04d}-interrupt.bin',f'c{cycle:04d}-slow.bin',
                           f'c{cycle:04d}-mixed.part01.rar',f'c{cycle:04d}-mixed.part02.rar']
                    ids=[call('Add',dict(url=f'{base}/{n}',fileName=n,directory=str(dst),sha256=DIGEST)) for n in names]
                    paused=ids[1]; retried=set(); paused_once=False; resized=0
                    high=min(1280,ctypes.windll.user32.GetSystemMetrics(0)-25)
                    height=min(820,ctypes.windll.user32.GetSystemMetrics(1)-55)
                    end_cycle=time.monotonic()+80
                    cycle_peak_tmp=0
                    def path_bytes(root):
                        size=0
                        for path in root.rglob('*'):
                            try:
                                if path.is_file() and (path.name.startswith('.ywd-') or '.ywd-cache' in path.parts):
                                    size+=path.stat().st_size
                            except FileNotFoundError: pass
                        return size
                    for frame in range(200):
                        sample=jobs(ids)
                        if not sample or time.monotonic()>end_cycle: break
                        cycle_peak_tmp=max(cycle_peak_tmp,path_bytes(dst))
                        target=sample[paused]
                        if not paused_once and target['status']=='downloading' and 0<target['downloaded']<SIZE:
                            call('Pause',paused)
                            response=until(lambda:(jobs(ids) or {}).get(paused,{}).get('status')=='paused',5,'Pause did not persist')
                            call('Resume',paused);paused_once=bool(response)
                        for id_,job in sample.items():
                            if job['status']=='error':
                                if id_ in retried: raise RuntimeError(f'Retry failed ({job.get("error","unknown")})')
                                call('Resume',id_);retried.add(id_)
                        if all(j['status']=='completed' and not j.get('cleanupPending') for j in sample.values()):
                            break
                        if high>=820 and height>=575 and resized<5:
                            widths=[min(high,1100),min(high,1024),820,min(high,1100),high]
                            win32gui.SetWindowPos(hwnd,0,4,4,widths[resized],max(575,height-26*(4-resized)),0)
                            resized+=1
                        if frame==2:
                            filename=page.locator('#download-list .file-text strong').filter(has_text=names[1])
                            if filename.count() and filename.first.is_visible(): filename.first.click(timeout=2500)
                        time.sleep(.10)
                    else:
                        raise RuntimeError('Cycle did not finish in assertion frame budget')
                    sample=jobs(ids)
                    if not sample or not all(j['status']=='completed' and not j.get('cleanupPending') for j in sample.values()):
                        raise RuntimeError('Cycle did not complete and clean up')
                    for item in sample.values():
                        path=Path(item['target'])
                        with path.open('rb') as binary:
                            observed=hashlib_sha256_file(binary)
                        if observed!=DIGEST or not item.get('verified'):
                            raise RuntimeError('Final SHA-256 integrity mismatch')
                        path.unlink()
                        call('Remove',item['id'])
                    leftover=path_bytes(dst)
                    if leftover:
                        raise RuntimeError(f'{leftover} temporary bytes after cleanup')
                    observe('completed-cycle')
                    report['verifiedFiles']+=len(ids)
                    report['cycles'].append(dict(cycle=cycle,auto=options['segmentsAuto'],cap=options['segments'],
                        paused_and_resumed=paused_once,manual_retries=len(retried),resize_steps=resized,
                        sampled_peak_logical_temp_bytes=cycle_peak_tmp,remaining_temp_bytes=leftover))
                    report['durationSeconds']=round(time.monotonic()-started,3)
                    with source.lock:
                        report['server']=dict(source.counters)
                    persist()
                if not any(c['paused_and_resumed'] for c in report['cycles']):raise RuntimeError('No real pause/resume observed')
                if not report.get('server',{}).get('interrupted'):raise RuntimeError('No server interruptions observed')
                assert report['durationSeconds']>=7200 and report['verifiedFiles']>=8
                report['result']='pass'
        except BaseException as exc:
            report['result']='failed';report['error']=str(exc)
            raise
        finally:
            if started is not None: report['durationSeconds']=round(time.monotonic()-started,3)
            persist()
            try:
                for child in monitor.children(recursive=True): child.terminate()
            except psutil.NoSuchProcess: pass
            if proc.poll() is None: proc.terminate();proc.wait(timeout=12)


def hashlib_sha256_file(handle):
    digest=sha256()
    for chunk in iter(lambda:handle.read(1024*1024),b''):
        digest.update(chunk)
    return digest.hexdigest()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe',type=lambda x:Path(x).resolve())
    parser.add_argument('--out',required=True,type=lambda x:Path(x).resolve())
    args=parser.parse_args()
    main(args.exe,args.out)
