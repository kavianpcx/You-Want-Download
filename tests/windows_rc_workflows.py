"""Packaged Windows RC: real HTTP, mixed connection profiles, and native workflows."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from threading import Lock, Thread
import time

from pywinauto import Desktop
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import click, pick, wait

DATA=bytes(range(256))*131072
DIGEST=sha256(DATA).hexdigest()
CHUNK=65536


def trial(exe, segments, out, report):
    lock=Lock()
    calls=[]; active={}; peak_files=0
    peak_per_file={}

    class Fixture(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_HEAD(self): self.respond(False)
        def do_GET(self): self.respond(True)
        def respond(self,write):
            nonlocal peak_files
            name=self.path.rsplit('/',1)[-1]
            if not re.fullmatch(r'rc-bulk-[0-3]\.bin',name):
                with lock: calls.append(dict(name=name,status=404,request='GET' if write else 'HEAD'))
                return self.send_error(404)
            span=re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
            a,b=(int(span[1]),min(int(span[2]),len(DATA)-1) if span[2] else len(DATA)-1) if span else (0,len(DATA)-1)
            if a>b:return self.send_error(416)
            long=write and b-a+1>=CHUNK
            row=dict(name=name,start=a,end=b,request='GET' if write else 'HEAD',status=206 if span else 200,long=long,bytes=0,start_s=time.monotonic())
            with lock:
                calls.append(row)
                if long:
                    active[name]=active.get(name,0)+1
                    peak_files=max(peak_files,len(active))
                    peak_per_file[name]=max(peak_per_file.get(name,0),active[name])
            stage='headers'
            try:
                self.send_response(row['status'])
                self.send_header('Content-Length',str(b-a+1))
                self.send_header('Content-Type','application/octet-stream')
                self.send_header('Accept-Ranges','bytes')
                self.send_header('ETag','"rc-32m-fixture"')
                if span:self.send_header('Content-Range',f'bytes {a}-{b}/{len(DATA)}')
                self.end_headers()
                with lock:row['headers_sent_s']=time.monotonic()
                stage='body'
                if not write:return
                for i in range(a,b+1,CHUNK):
                    block=DATA[i:min(i+CHUNK,b+1)]
                    self.wfile.write(block)
                    with lock:
                        row['bytes']+=len(block);row['last_write_s']=time.monotonic()
                    if i+len(block)<=b:time.sleep(.12 if name=='rc-bulk-0.bin' else .035)
            except OSError as error:
                with lock:row.update(socket_error=dict(stage=stage,type=type(error).__name__,
                    errno=error.errno,winerror=getattr(error,'winerror',None),message=str(error)))
            finally:
                with lock:
                    row['finished_s']=time.monotonic()
                    if long:
                        active[name]-=1
                        if not active[name]:del active[name]

    class BenchServer(ThreadingHTTPServer):
        # Four files x eight workers, plus probes; set before socket.listen().
        request_queue_size=128

    with tempfile.TemporaryDirectory(prefix='ywd-rc-work-',ignore_cleanup_errors=True) as temp, BenchServer(('127.0.0.1',0),Fixture) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        host=f'http://127.0.0.1:{server.server_port}'
        root=Path(temp); folder=root/'Downloads';folder.mkdir()
        cfg=root/'Roaming'/'YouWantDownload';cfg.mkdir(parents=True)
        state=cfg/'downloads.json'
        (cfg/'interface-design').write_text('v2\n')
        (cfg/'startup-choice-v1').write_text('dismissed\n')
        names=[f'rc-bulk-{i}.bin' for i in range(4)]
        scheduled_at=(datetime.now(timezone.utc)+timedelta(days=2)).isoformat()
        stop_at=(datetime.now(timezone.utc)+timedelta(days=2,hours=2)).isoformat()
        items=[]
        for i,name in enumerate(names+['rc-missing.bin','rc-scheduled.bin']):
            item=dict(id=f'rc-{i}',fileName=name,url=host+'/'+name,target=str(folder/name),
                      directory=str(folder),status='queued',createdAt='2026-01-01T10:00:00Z')
            if name=='rc-scheduled.bin':item.update(status='held',queueId='rc-schedule',queuePosition=1,queueHeld=True)
            items.append(item)
        settings=dict(concurrency=4,segments=segments,downloadDirectory=str(folder),networkMode='system',interfaces=[],retries=0,autoPaste=False)
        state.write_text(json.dumps(dict(items=items,queues=[dict(id='rc-schedule',name='RC scheduled queue',concurrency=2,
                                                                    scheduledAt=scheduled_at,stopAt=stop_at)],settings=settings)),encoding='utf-8')
        env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(root/'Local'),USERPROFILE=str(root),WEBVIEW2_USER_DATA_FOLDER=str(root/'WebView2'))
        for key in ('YWD_QA_SCENARIO','YWD_QA_RESULT_DIR'):env.pop(key,None)
        proc=subprocess.Popen([str(exe)],env=env)
        desktop=Desktop(backend='uia')
        def win(title,pid=None,timeout=20):
            return wait(lambda:next((w for w in desktop.windows(title=title) if w.is_visible() and
                          (pid is None or w.element_info.process_id==pid)),None),f'Native window missing: {title}',timeout)
        def act(w,label):return click(w,label,('Button','Hyperlink','TabItem'),True,10)
        def app_state():return json.loads(state.read_text(encoding='utf-8-sig'))
        def find_job(name):return next(j for j in app_state()['items'] if j['fileName']==name)
        def snap(w,label):w.capture_as_image().save(out/f'connections-{segments}-{label}.png')
        try:
            w=win('You Want Download',proc.pid)
            def search(value):
                w.set_focus();send_keys('^f')
                edit=pick(w,'Search downloads',('Edit',),True,8)
                edit.click_input();send_keys('^a{BACKSPACE}')
                if value:
                    from windows_design_v2_qa import clipboard
                    clipboard(w,value);send_keys('^v')
            search(names[0])
            pick(w,'Select '+names[0],('DataItem',),True,8)
            wait(lambda:any(r['name']==names[0] and r['bytes']>=2*CHUNK for r in calls),'No real partial download',20)
            act(w,'Pause '+names[0]);pick(w,'Resume '+names[0],('Button',),True,10)
            wait(lambda:find_job(names[0])['status']=='paused','pause not persisted',12)
            with lock: resume_start=len(calls)
            act(w,'Resume '+names[0])
            wait(lambda:any(r['name']==names[0] and r.get('long') and r.get('start',0)>0 for r in calls[resume_start:]),'Resume never requested persisted partial range',20)
            search('')
            wait(lambda:all(find_job(name)['status']=='completed' and (folder/name).is_file()
                         for name in names),'32 MiB concurrent workload did not finish',130)
            durable_observed=time.monotonic()
            actual=[sha256((folder/name).read_bytes()).hexdigest() for name in names]
            assert actual==[DIGEST]*4,'Transfer hash mismatch'
            assert peak_files>=3,f'Only {peak_files} different files overlapped'
            assert app_state()['settings']['segments']==segments,'connection setting did not persist'
            report.update(files=4,bytes_per_file=len(DATA),digests=actual,max_concurrent_files=peak_files,
                          max_long_requests_per_file=peak_per_file,pause_persisted=True,partial_resume_range=True,
                          server_elapsed_s=max(r['last_write_s'] for r in calls if r.get('long') and 'last_write_s' in r)
                                           - min(r['start_s'] for r in calls if r.get('long')),
                          observed_durable_tail_s=durable_observed-max(r['last_write_s'] for r in calls if r.get('long') and 'last_write_s' in r))
            wait(lambda:find_job('rc-missing.bin')['status']=='error','404 not persisted as failure',20)
            assert any(r['name']=='rc-missing.bin' and r['status']==404 for r in calls)
            act(w,'Failed');search('rc-missing.bin')
            for n in range(2):
                row=pick(w,'Select rc-missing.bin',('DataItem',),True,8)
                r=row.rectangle();row.click_input(coords=(min(120,r.width()//3),r.height()//2))
                pick(w,'Copy error details',('Button',),True,8)
                if n: snap(w,'details-reopened')
                act(w,'Close details')
            search('rc-unmatched-4e9708e');pick(w,'No matching downloads',('Text','DataItem'),True,8);search('')
            report.update(failed_file_404=True,details_reopened=True,search_no_results=True)
            act(w,'Queues');act(w,'RC scheduled queue')
            pick(w,'RC scheduled queue',('Text','Header','Heading'),False,10)
            snap(w,'scheduled-queue');act(w,'All downloads')
            q=next(q for q in app_state()['queues'] if q['id']=='rc-schedule')
            assert q.get('scheduledAt') and q.get('stopAt') and find_job('rc-scheduled.bin').get('queueHeld')
            assert not any(r['name']=='rc-scheduled.bin' for r in calls)
            report['schedule']={'start':q['scheduledAt'],'stop':q['stopAt'],'future_item_held':True}
            inbox=cfg/'browser-inbox';inbox.mkdir(exist_ok=True)
            report['native_reviews']=[]
            for n in (3,13,180,200):
                archive=min(n,13) if n>=13 else 0
                links=[f'{host}/rc-review.part{i:03d}.rar' for i in range(1,archive+1)]
                links.extend(f'{host}/rc-review-{i:03d}.bin' for i in range(n-archive))
                payload={'links':links,'created':datetime.now(timezone.utc).isoformat()}
                scratch=inbox/'.write';scratch.write_text(json.dumps(payload),encoding='utf-8');scratch.replace(inbox/'review.json')
                rev=win('You Want Download - Review browser downloads')
                try:
                    click(rev,'Select all visible',('CheckBox',),True,15)
                    wait(lambda:any(f'{n} selected' in row.window_text() for row in rev.descendants(control_type='Text')),
                         f'{n} native links did not become selected',15)
                    snap(rev,f'native-review-{n}')
                finally:rev.close()
                wait(lambda:not any(x.is_visible() for x in desktop.windows(title='You Want Download - Review browser downloads')),
                     'Native Import window did not close',10)
                pick(w,'Add URL',('Button',),True,10)
                report['native_reviews'].append(dict(selected=n,companion_closed=True,main_still_responsive=True))
        except Exception:
            try:
                persisted=app_state()
                report['failure_persisted_jobs']=[{k:j.get(k) for k in ('fileName','status','error','downloaded','total')}
                                                   for j in persisted['items']]
                snap(w,'failure')
            except Exception:
                pass # Diagnostics must not replace the primary failure.
            raise
        finally:
            subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
            with lock:(out/f'http-connections-{segments}.json').write_text(json.dumps(calls,indent=2),encoding='utf-8')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    p.add_argument('--output',type=Path,default=Path('qa-rc-workflows'))
    p.add_argument('--connections',type=int,choices=(1,4,8),nargs='+',default=[1,4,8])
    args=p.parse_args()
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':p.error('requires disposable Windows GitHub runner')
    args.output.mkdir(parents=True,exist_ok=True)
    records=[]
    for segments in dict.fromkeys(args.connections):
        result={'connections_setting':segments,'passed':False}
        try:
            trial(args.exe,segments,args.output,result);result['passed']=True
        except Exception as error:
            result['error']=str(error)
        records.append(result)
        (args.output/'workflow-results.json').write_text(json.dumps(dict(exe_sha256=sha256(args.exe.read_bytes()).hexdigest(),
            profiles=records),indent=2),encoding='utf-8')
        print(result,flush=True)
    if not all(r['passed'] for r in records):raise SystemExit(1)


if __name__=='__main__':main()
