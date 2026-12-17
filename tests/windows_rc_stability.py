"""Bounded soak against an installed Windows executable. No QA JS/Go injected."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import tempfile
from threading import Lock, Thread
import time

import psutil
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import click, clipboard, pick, wait

DATA = bytes(range(256)) * 32768
DIGEST = sha256(DATA).hexdigest()


@contextmanager
def managed_server(handler):
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
        worker=Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            yield server
        finally:
            # Stop the selector before closing the Windows socket. A cleanup
            # race after a failure obscures whether the server was live at timeout.
            server.shutdown()
            worker.join(timeout=3)


def run(args, out, summary):
    marks, lock = {}, Lock()

    class Fixture(BaseHTTPRequestHandler):
        def log_message(self, *_): pass
        def do_HEAD(self): self.respond(False)
        def do_GET(self): self.respond(True)
        def respond(self, write):
            name = self.path.rsplit('/',1)[-1]
            if re.fullmatch(r'rc-work-\d+\.bin', name):
                with lock:
                    marks.setdefault(name,{}).setdefault('requests',[]).append(
                        dict(method=self.command, range=self.headers.get('Range',''), time=time.monotonic()))
            if not re.fullmatch(r'rc-(?:work|review)-\d+\.bin', name):
                return self.send_error(404)
            r = re.fullmatch(r'bytes=(\d+)-(\d*)', self.headers.get('Range',''))
            first, last = (int(r[1]), min(int(r[2]),len(DATA)-1) if r[2] else len(DATA)-1) if r else (0,len(DATA)-1)
            if first > last: return self.send_error(416)
            self.send_response(206 if r else 200)
            if r: self.send_header('Content-Range',f'bytes {first}-{last}/{len(DATA)}')
            self.send_header('Content-Length', str(last-first+1))
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Accept-Ranges','bytes')
            self.send_header('ETag','"rc-soak-data-1"')
            self.end_headers()
            if not write: return
            # Probes are not evidence of real transferred bytes.
            large = last-first+1 >= 65536
            if large:
                with lock: marks.setdefault(name,{})['first_request_s'] = min(
                    marks.get(name,{}).get('first_request_s',float('inf')),time.monotonic())
            try:
                for i in range(first,last+1,65536):
                    self.wfile.write(DATA[i:min(i+65536,last+1)])
                    if large:
                        with lock:
                            marks[name]['last_server_write_s']=time.monotonic()
                            marks[name]['server_bytes']=marks[name].get('server_bytes',0)+min(65536,last-i+1)
                        if i+65536<=last:time.sleep(.02)
            except OSError as exc:
                if large:
                    with lock:
                        marks.setdefault(name,{}).setdefault('socket_write_errors',[]).append(
                            dict(first=first,last=last,winerror=getattr(exc,'winerror',None),message=str(exc)))

    with tempfile.TemporaryDirectory(prefix='ywd-rc-soak-',ignore_cleanup_errors=True) as temp, managed_server(Fixture) as server:
        host=f'http://127.0.0.1:{server.server_port}'
        profile=Path(temp); cfg=profile/'Roaming'/'YouWantDownload';cfg.mkdir(parents=True)
        sink=profile/'Downloads';sink.mkdir()
        state=cfg/'downloads.json'
        (cfg/'interface-design').write_text('v2\n')
        (cfg/'startup-choice-v1').write_text('dismissed\n')
        # Bounded initial disk history, no real profile or browser accounts.
        items=[dict(id=f'archived-{i}',fileName=f'Review snapshot {i:04d}.zip', url=f'{host}/archived-{i}',
                    target=str(sink/f'Review snapshot {i:04d}.zip'),directory=str(sink),status='completed',
                    createdAt='2026-01-01T10:00:00Z') for i in range(1000)]
        state.write_text(json.dumps(dict(items=items,queues=[dict(id='rc-queue',name='RC soak queue',concurrency=2)],
                    settings=dict(concurrency=3,segments=1,downloadDirectory=str(sink),autoPaste=False))),encoding='utf-8')
        env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),
                 WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
        for key in ('YWD_QA_SCENARIO','YWD_QA_RESULT_DIR'): env.pop(key,None)
        proc=subprocess.Popen([str(args.exe)],env=env)
        root=psutil.Process(proc.pid); desktop=Desktop(backend='uia')
        def win(title,pid=None,timeout=20):
            return wait(lambda:next((w for w in desktop.windows(title=title) if w.is_visible() and
                          (pid is None or w.element_info.process_id==pid)),None),f'Native window missing: {title}',timeout)
        def process_snapshot():
            if proc.poll() is not None: raise RuntimeError(f'app exited with {proc.returncode}')
            rows=[]
            for p in [root,*root.children(recursive=True)]:
                try:
                    name=p.name();m=p.memory_info();c=p.cpu_times()
                    rows.append(dict(pid=p.pid,role='main' if p.pid==proc.pid else 'webview2' if 'webview2' in name.lower()
                        else 'app-child' if name.lower()==args.exe.name.lower() else 'other',rss=m.rss,
                        private=getattr(m,'private',None),cpu_s=c.user+c.system))
                except psutil.Error: continue
            if not any(r['role']=='main' for r in rows): raise RuntimeError('No live root process sample')
            return rows
        def log_sample(phase):
            now=time.monotonic()
            with (out/'processes.jsonl').open('a',encoding='utf-8') as file:
                file.write(json.dumps(dict(seconds=round(now-start,3),phase=phase,processes=process_snapshot()))+'\n')
        def action(w,label):
            return click(w,label,('Button','Hyperlink','TabItem'),True,8)
        try:
            w=win('You Want Download',proc.pid)
            pick(w,'All downloads',('Button',),True,20)
            # V2-only sidebar control confirms the actual selected design.
            action(w,'Settings');pick(w,'Appearance',('Button','TabItem'),True,10)
            action(w,'All downloads')
            start=time.monotonic(); deadline=start+args.minutes*60
            log_sample('start')
            index=0
            next_cycle=start
            while time.monotonic()<deadline:
                if time.monotonic()<next_cycle or deadline-time.monotonic()<90:
                    log_sample('idle')
                    time.sleep(max(.1,min(15,deadline-time.monotonic())))
                    continue
                count=index+1
                name=f'rc-work-{count}.bin'; target=sink/name
                w.set_focus(); action(w,'Add URL')
                click(w,'Paste links',('Edit',),True,8)
                clipboard(w,host+'/'+name);send_keys('^v')
                button=pick(w,'Start selected now',('Button',),True,8)
                wait(button.is_enabled,'Add URL not enabled',8)
                entry=pick(w,'Paste links',('Edit',),True,8)
                expected_url=host+'/'+name
                assert entry.get_value().strip()==expected_url,'Clipboard did not populate the exact QA link'
                button.click_input()
                log_sample('submitted')
                observed_phases={}
                def completed():
                    now=time.monotonic()
                    try:
                        if target.is_file() and target.stat().st_size==len(DATA):
                            observed_phases.setdefault('first_full_file_s',now)
                        records=json.loads(state.read_text(encoding='utf-8-sig'))['items']
                    except (OSError,ValueError) as exc:
                        observed_phases['state_read_errors']=observed_phases.get('state_read_errors',0)+1
                        observed_phases['last_state_read_error']=str(exc)
                        return None
                    job=next((j for j in records if j.get('fileName')==name or j.get('url')==expected_url),None)
                    if job:
                        observed_phases.setdefault('first_durable_row_s',now)
                        observed_phases['last_durable_status']=job.get('status')
                        if job.get('status')=='completed':
                            observed_phases.setdefault('first_durable_completion_s',now)
                    return job if ('first_full_file_s' in observed_phases and
                                   job and job.get('status')=='completed') else None
                try:
                    wait(completed,'Download not durably complete',25)
                except (AssertionError,TimeoutError) as error:
                    failure=dict(cycle=count,elapsed_s=time.monotonic()-start,error=str(error),
                                 process_exit=proc.poll(),observation=observed_phases,target_exists=target.exists(),
                                 target_size=target.stat().st_size if target.is_file() else None)
                    with lock:failure['http']=dict(marks.get(name,{}))
                    try:
                        jobs=json.loads(state.read_text(encoding='utf-8-sig'))['items']
                        failure['durable_rows']=[{k:j.get(k) for k in ('fileName','status','error','downloaded','size','segments')}
                                                 for j in jobs if j.get('fileName')==name or j.get('url')==expected_url]
                    except Exception as diagnostic:failure['durable_read_error']=str(diagnostic)
                    try:
                        failure['visible_controls']=[x.window_text() for x in w.descendants() if x.is_visible() and x.window_text()][:150]
                        w.capture_as_image().save(out/'timeout-window.png')
                    except Exception as diagnostic:failure['window_diagnostic_error']=str(diagnostic)
                    summary['failed_cycle']=failure
                    (out/'timeout-details.json').write_text(json.dumps(failure,indent=2),encoding='utf-8')
                    log_sample('download-timeout')
                    raise
                observed=time.monotonic()
                if sha256(target.read_bytes()).hexdigest()!=DIGEST: raise AssertionError('download digest mismatch')
                with lock: transfer=dict(marks.get(name,{}))
                if transfer.get('server_bytes')!=len(DATA): raise AssertionError(f'Unexpected server bytes: {transfer}')
                summary['cycles'].append(dict(number=count,sha256=DIGEST,server_payload_s=transfer['last_server_write_s']-transfer['first_request_s'],
                    observed_durable_tail_s=observed-transfer['last_server_write_s'],observation=observed_phases))
                action(w,'Settings'); action(w,'Downloads')
                action(w,'All downloads')
                log_sample('navigation')
                inbox=cfg/'browser-inbox';inbox.mkdir(exist_ok=True)
                payload={'links':[f'{host}/rc-review-{j}.bin' for j in range(180)],'created':datetime.now(timezone.utc).isoformat()}
                scratch=inbox/'.write';scratch.write_text(json.dumps(payload),encoding='utf-8');scratch.replace(inbox/'review.json')
                rev=win('You Want Download - Review browser downloads')
                try:
                    click(rev,'Select all visible',('CheckBox',),True,15)
                    wait(lambda:any('180 selected' in x.window_text() for x in rev.descendants(control_type='Text')),'180 distinct links did not become selected',15)
                    log_sample('native-import-open')
                finally:
                    rev.close()
                wait(lambda:not any(x.is_visible() for x in desktop.windows(title='You Want Download - Review browser downloads')),
                     'Native Import window did not close',10)
                log_sample('native-import-closed')
                index+=1
                summary['cycles'][-1]['native_import_selected']=180
                (out/'soak-summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
                next_cycle=start+index*args.cycle_minutes*60
            log_sample('finish')
            summary['elapsed_minutes']=(time.monotonic()-start)/60
            summary['passed']=index>=max(1,int((args.minutes-1.5)/args.cycle_minutes)) and summary['elapsed_minutes']>=args.minutes
            if not summary['passed']:raise AssertionError('Soak duration or workflow minimum not reached')
        finally:
            subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    parser.add_argument('--minutes',type=float,default=120)
    parser.add_argument('--cycle-minutes',type=float,default=5)
    parser.add_argument('--output',type=Path,default=Path('qa-rc-stability'))
    args=parser.parse_args()
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':
        parser.error('requires a disposable Windows GitHub runner')
    if not 2<=args.minutes<=120 or not 1<=args.cycle_minutes<=15:
        parser.error('bounded duration is 2–120 minutes and bounded cycle interval is 1–15 minutes')
    args.output.mkdir(parents=True,exist_ok=True)
    summary=dict(passed=False,requested_minutes=args.minutes,cycle_minutes=args.cycle_minutes,cycles=[],
                 exe_sha256=sha256(args.exe.read_bytes()).hexdigest(),os=platform.platform(),
                 logical_cpus=psutil.cpu_count(),ram=psutil.virtual_memory().total,
                 note='Production executable, isolated local profile/HTTP. Test duration starts after launch. No production service or forced resource exhaustion.')
    try:
        run(args,args.output,summary)
    except Exception as error:
        summary['error']=str(error)
        raise
    finally:
        (args.output/'soak-summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')


if __name__=='__main__':main()
