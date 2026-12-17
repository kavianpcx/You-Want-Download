"""Two exact installed-app design restarts with a real throttled Range transfer."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from threading import Condition, Thread

from pywinauto import Desktop
from windows_design_v2_qa import pick, wait
from windows_rc_install import EXE, UNINSTALL, assert_mode, assert_retained, capture, change, digest, fixture, profile, readreg, run_setup, uninstall, window_for

NAME='Real design restart transfer.bin'
ID='ywd-0536-active-design-proof'
MIB=1024**2
DATA=bytes(range(256))*32768
CHUNK=32*1024
CAPS=(2*MIB,4*MIB,len(DATA))


@contextmanager
def range_server():
    condition=Condition()
    stage=0
    stopped=False
    requests=[]

    class TestServer(ThreadingHTTPServer):
        daemon_threads=True

    class File(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_HEAD(self): self.respond(False)
        def do_GET(self): self.respond(True)
        def respond(self,write):
            if self.path!='/active.bin':
                self.send_error(404)
                return
            raw=self.headers.get('Range','')
            match=re.fullmatch(r'bytes=(\d+)-(\d*)',raw)
            first,last=0,len(DATA)-1
            if match:
                first=int(match[1]);last=min(int(match[2]) if match[2] else last,last)
            if first>last:
                self.send_response(416);self.send_header('Content-Range',f'bytes */{len(DATA)}');self.end_headers();return
            self.send_response(206 if match else 200)
            self.send_header('Content-Length',str(last-first+1))
            self.send_header('Accept-Ranges','bytes')
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('ETag','"design-restart-fixture-immutable"')
            if match:self.send_header('Content-Range',f'bytes {first}-{last}/{len(DATA)}')
            self.end_headers()
            if not write:return
            with condition:
                trace={'sequence':len(requests),'start':first,'end':last,'stage':stage,'delivered':0,'sentThrough':first}
                requests.append(trace)
            try:
                for pos in range(first,last+1,CHUNK):
                    with condition:
                        condition.wait_for(lambda:pos<CAPS[stage] or stopped)
                        if stopped:return
                    end=min(pos+CHUNK,last+1)
                    self.wfile.write(DATA[pos:end]);self.wfile.flush()
                    with condition:
                        trace['delivered']+=end-pos;trace['sentThrough']=end
            except (OSError,ConnectionError):pass

    with TestServer(('127.0.0.1',0),File) as server:
        thread=Thread(target=server.serve_forever)
        thread.start()
        def move(next_stage):
            nonlocal stage
            with condition:
                stage=next_stage
                condition.notify_all()
        def evidence():
            with condition:return [dict(r) for r in requests]
        try:yield f'http://127.0.0.1:{server.server_port}/active.bin',move,evidence
        finally:
            with condition:
                stopped=True
                condition.notify_all()
            server.shutdown()
            thread.join(5)
            assert not thread.is_alive(),'Loopback listener did not stop cleanly'


def verify(args, out, report, root):
    d=root/'Installed candidate'; exe=d/EXE
    assert readreg(UNINSTALL,'InstallLocation') is None,'Existing installation; refusing modification'
    cfg,env=profile(root/'User profile')
    env={k:v for k,v in env.items() if not k.startswith(('YWD_QA_','YWD_RC_'))}
    datafile,old,existing,existing_sha=fixture(cfg,root/'User profile')
    old['settings']['segments']=1
    target=root/'User profile'/'Downloads'/NAME
    desk=Desktop(backend='uia')
    with range_server() as (url,move,evidence):
        active=dict(id=ID,url=url,fileName=NAME,directory=str(target.parent),target=str(target),status='queued',createdAt=datetime.now(timezone.utc).isoformat())
        datafile.write_text(json.dumps({**old,'items':[*old['items'],active]}),encoding='utf-8')
        def recorded():
            return next(x for x in json.loads(datafile.read_text(encoding='utf-8-sig'))['items'] if x['id']==ID)
        def retained():
            # Take one durable snapshot: the active row can change concurrently.
            snapshot=json.loads(datafile.read_text(encoding='utf-8-sig'))
            live=[item for item in snapshot['items'] if item['id']==ID]
            assert len(live)==1,'Active transfer record lost, duplicated, or re-created'
            snapshot['items']=[item for item in snapshot['items'] if item['id']!=ID]
            check=root/'history-only.json'
            check.write_text(json.dumps(snapshot),encoding='utf-8')
            assert_retained(check,old,existing,existing_sha)
        def range_after(seed):
            return next((r for r in evidence() if r['sequence']>=seed and 0<r['start']<r['end']),None)
        def reached(after,limit):
            return any(r['sequence']>=after and r['sentThrough']>=limit and r['delivered']>CHUNK for r in evidence())
        try:
            run_setup(args.setup,d,args.version)
            assert digest(exe)==digest(args.portable),'Installed executable differs from exact portable'
            subprocess.Popen([str(exe)],cwd=d,env=env)
            w=window_for(desk,exe)
            assert_mode(w,'original')
            wait(lambda:reached(0,CAPS[0]),'No real partial transfer before Original→V2',24)
            pick(w,'Pause '+NAME,('Button',),True,14)
            capture(w,out/'01-original-active.png')
            start=len(evidence())
            w=change(desk,w,exe,cfg,'v2')
            first=wait(lambda:range_after(start),'V2 did not safely resume at a positive byte offset',24)
            assert first['start']==CAPS[0],(first,CAPS)
            retained()
            report['checks']['original-to-v2-range-offset']=first['start']
            move(1)
            wait(lambda:reached(start,CAPS[1]),'V2 did not move the download beyond its first restart',24)
            pick(w,'Pause '+NAME,('Button',),True,14)
            capture(w,out/'02-v2-active.png')
            start=len(evidence())
            w=change(desk,w,exe,cfg,'original')
            second=wait(lambda:range_after(start),'Original did not safely resume from the second positive offset',24)
            assert second['start']==CAPS[1],(second,CAPS)
            retained()
            report['checks']['v2-to-original-range-offset']=second['start']
            move(2)
            wait(lambda:recorded().get('status')=='completed' and target.is_file(),'Transfer not durably complete after restart',36)
            wanted=sha256(DATA).hexdigest()
            assert digest(target)==wanted,'SHA-256 mismatch after two design restarts'
            retained()
            report['checks']['verified-transfer-sha256']=wanted
            report['checks']['one-history-row-and-existing-queue-settings-unchanged']=True
            assert digest(exe)==digest(args.portable),'Design switching changed the installed executable'
            capture(w,out/'03-completed-original.png')
        finally:
            report['http']=evidence()
            uninstall(d)


def main():
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Run only on disposable hosted Windows CI')
    p=argparse.ArgumentParser()
    p.add_argument('--setup',required=True,type=lambda v:Path(v).resolve(strict=True))
    p.add_argument('--portable',required=True,type=lambda v:Path(v).resolve(strict=True))
    p.add_argument('--version',required=True)
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    report={'version':a.version,'setup_sha256':digest(a.setup),'portable_sha256':digest(a.portable),'checks':{}}
    with tempfile.TemporaryDirectory(prefix='ywd-0536-design-restart-',ignore_cleanup_errors=True) as tmp:
        try:
            verify(a,a.out,report,Path(tmp))
            report['passed']=True
        except Exception as e:
            report.update({'passed':False,'failure':str(e)})
            raise
        finally:(a.out/'active-design-restart-results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')


if __name__=='__main__':main()
