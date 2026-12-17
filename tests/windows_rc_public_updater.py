"""Post-release, real stable-channel upgrade from installed 0.5.36 on disposable CI.

No interception, updater fixtures, staged installer injection, or external
installer launch after baseline setup. The only test HTTP server is an
unrelated local partial download to exercise the shipped updater's safety gate.
"""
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
from threading import Event, Lock, Thread
import time
from urllib.request import Request, urlopen

import psutil
from pywinauto import Desktop
from windows_design_v2_qa import pick, wait
from windows_rc_install import (
    BASELINE_VERSION, EXE, UNINSTALL, action, assert_mode, assert_retained,
    capture, digest, fixture, installed, profile, readreg, release_version,
    run_setup, shutdown, uninstall, window_for,
)

BASELINE_SETUP_SHA = 'be49f8e65080e5fcfbdb7fc69bf0184b1e7dc020371d189a160114af15c1858b'
BASELINE_EXE_SHA = '4e06b1e6fc5659dd6124d28649dfb3e50225e8d81598c8ebb38e9a038f289dc9'
HOME = 'https://github.com/kavianpcx/You-Want-Download/releases'
API = 'https://api.github.com/repos/kavianpcx/You-Want-Download/releases/latest'
FILE_NAME = 'Update recovery proof.bin'
FILE_ID = 'rc-active-update-gate'
CHUNK = 65536
INITIAL = CHUNK*32
DATA = bytes(range(256))*32768
EXPECTED_PAYLOAD = sha256(DATA).hexdigest()


def official_json(url):
    request = Request(url, headers={'User-Agent':'YWD-native-stable-update-QA','Cache-Control':'no-cache'})
    with urlopen(request, timeout=22) as response:
        return json.load(response)


def preflight(candidate, expected_setup_sha):
    release = official_json(API)
    tag = 'v'+candidate
    assert release['tag_name']==tag and not release['draft'] and not release['prerelease'], (
        f'Expected public stable {tag}, found {release.get("tag_name")!r}')
    filename = f'You-Want-Download-{candidate}-x64-Setup.exe'
    expected_url = f'{HOME}/download/{tag}/{filename}'
    def exact_asset(source):
        matches = [a for a in source['assets'] if a['name']==filename]
        assert len(matches)==1, f'Missing or duplicate {filename}'
        asset=matches[0]
        assert asset['digest']=='sha256:'+expected_setup_sha and asset['browser_download_url']==expected_url
        assert asset['size']>0 and asset['state']=='uploaded'
        return {key:asset[key] for key in ('name','digest','size','browser_download_url','state')}
    result=exact_asset(release)
    for endpoint in (f'{HOME}/latest/download/update-manifest.json', f'{HOME}/download/{tag}/update-manifest.json'):
        manifest=official_json(endpoint)
        assert manifest['tag_name']==tag and exact_asset(manifest)==result, 'Stable/tagged manifest disagrees with public asset'
    return result


@contextmanager
def partial_server():
    proceed, prefix_sent, stop = Event(), Event(), Event()
    requests, lock = [], Lock()

    class Server(ThreadingHTTPServer):
        daemon_threads=True
        request_queue_size=32

    class File(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_HEAD(self): self.respond(False)
        def do_GET(self): self.respond(True)
        def respond(self, write):
            if self.path!='/active.bin':
                return self.send_error(404)
            raw=self.headers.get('Range','')
            parsed=re.fullmatch(r'bytes=(\d+)-(\d*)',raw)
            first,last=0,len(DATA)-1
            if parsed:
                first=int(parsed[1]);last=min(int(parsed[2]),last) if parsed[2] else last
            if first>last:
                return self.send_error(416)
            self.send_response(206 if parsed else 200)
            self.send_header('Content-Length',str(last-first+1))
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Accept-Ranges','bytes')
            self.send_header('ETag','"real-update-qa-immutable"')
            if parsed:self.send_header('Content-Range',f'bytes {first}-{last}/{len(DATA)}')
            self.end_headers()
            if not write:return
            with lock:requests.append(dict(first=first,last=last,allowed_after_restart=proceed.is_set()))
            try:
                for pos in range(first,last+1,CHUNK):
                    if pos>=INITIAL and not proceed.is_set():
                        prefix_sent.set()
                        while not (proceed.wait(.15) or stop.is_set()):pass
                        if stop.is_set():return
                    self.wfile.write(DATA[pos:min(pos+CHUNK,last+1)])
                    self.wfile.flush()
            except (ConnectionAbortedError,ConnectionResetError,BrokenPipeError):
                return

    with Server(('127.0.0.1',0),File) as server:
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}/active.bin',prefix_sent,proceed,requests,lock
        finally:
            stop.set()
            server.shutdown()
            thread.join(timeout=3)
            assert not thread.is_alive(), 'Fixture listener did not shut down cleanly'


def text_match(window, needle):
    for item in window.descendants():
        if item.element_info.control_type not in ('Text','Group','DataItem','StatusBar') or not item.is_visible():continue
        if needle in item.window_text():return item.window_text()
    return None


def verify(args, out, report, temp):
    desktop=Desktop(backend='uia')
    app_dir=temp/'Verified installed app'
    exe=app_dir/EXE
    p=temp/'Isolated upgrade profile'
    cfg,env=profile(p)
    env={k:v for k,v in env.items() if not k.startswith('YWD_QA_') and not k.startswith('YWD_RC_')}
    Path(env['LOCALAPPDATA']).mkdir(exist_ok=True)
    state_path,expected,completed,preexisting=fixture(cfg,p)
    # Both public builds support V2. Require the previous choice before
    # and after the genuine stable-channel update, not merely a seeded file.
    (cfg/'interface-design').write_text('v2\n',encoding='utf-8')
    expected['settings']['segments']=1
    cache=Path(env['LOCALAPPDATA'])/'YouWantDownload'/'updates'

    def mark(name, value=True):
        report['checks'][name]=value
        print('PASS '+name,flush=True)

    def state():
        return json.loads(state_path.read_text(encoding='utf-8-sig'))

    def job():
        return next((j for j in state()['items'] if j['id']==FILE_ID),{})

    last_window=None
    with partial_server() as (url,prefix_sent,proceed,requests,lock):
      expected['items'].append(dict(
        id=FILE_ID,url=url,fileName=FILE_NAME,directory=str(p/'Downloads'),
        target=str(p/'Downloads'/FILE_NAME),status='queued',createdAt=datetime.now(timezone.utc).isoformat()))
      state_path.write_text(json.dumps(expected),encoding='utf-8')
      try:
        run_setup(args.baseline,app_dir,BASELINE_VERSION)
        assert digest(exe)==BASELINE_EXE_SHA,'Baseline installer did not install the pinned .35 executable'
        subprocess.Popen([str(exe)],cwd=app_dir,env=env)
        old=window_for(desktop,exe);last_window=old
        assert_mode(old,'v2')
        old_pid=old.element_info.process_id
        for name in (FILE_NAME,'Upgrade completed proof.bin','Upgrade queued proof.zip'):
            pick(old,'Select '+name,('CheckBox','DataItem','Text'),True,18)
        assert prefix_sent.wait(20),'Controlled download did not reach the active, incomplete point'
        mark('official-installed-baseline-and-real-active-download')
        action(old,'Updates')
        check=pick(old,'Check for updates',('Button',),True,14)
        wait(check.is_enabled,'Update check button stayed busy',20)
        check.click_input()
        shown=wait(lambda:(text_match(old,'Update available') and text_match(old,'v'+args.candidate_version)),
                   'Old app did not show the exact new public stable version',28)
        pick(old,'Download and install',('Button',),True,12)
        assert psutil.pid_exists(old_pid) and digest(exe)==BASELINE_EXE_SHA
        assert not list(cache.glob('update-*')),'Old installation staged an update without consent'
        capture(old,out/'01-real-stable-update-offered.png')
        mark('exact-stable-release-discovered-with-no-automatic-install',shown)

        action(old,'Download and install')
        blocked=wait(lambda:text_match(old,'Pause or finish active downloads before installing the update.'),
                     'Updater did not show the expected active-download safety block',15)
        assert psutil.pid_exists(old_pid) and digest(exe)==BASELINE_EXE_SHA and not list(cache.glob('update-*'))
        capture(old,out/'02-active-download-update-safety.png')
        mark('consent-with-active-transfer-was-safely-blocked',blocked)

        action(old,'All downloads')
        action(old,'Pause '+FILE_NAME)
        wait(lambda:job().get('status')=='paused' and job().get('downloaded',0)>0,
             'Pausing did not preserve actual partial bytes',20)
        paused=job()
        assert 0<paused['downloaded']<len(DATA)
        expected['items'][-1]=paused
        mark('real-partial-paused',paused['downloaded'])
        action(old,'Updates')
        install=pick(old,'Download and install',('Button',),True,14)
        wait(install.is_enabled,'Download and install stayed disabled',20)
        started=time.monotonic()
        install.click_input()  # The only native candidate installer entry point.
        new=window_for_with_timeout(desktop,exe,old_pid,240)
        last_window=new
        wait(lambda:not psutil.pid_exists(old_pid),'The old process is still alive after restart',25)
        new_pid=new.element_info.process_id
        assert new_pid!=old_pid
        installed(app_dir,args.candidate_version)
        new_hash=digest(exe)
        assert new_hash==args.candidate_exe_sha256,'New binary differs from the preverified public portable hash'
        assert_mode(new,'v2')
        assert (cfg/'interface-design').read_text(encoding='utf-8-sig').strip()=='v2'
        # These fixtures represent stable records, and the partial record is
        # compared against persisted bytes captured after the real Pause action.
        assert_retained(state_path,expected,completed,preexisting)
        resume=pick(new,'Resume '+FILE_NAME,('Button',),True,15)
        capture(new,out/'03-restarted-v2-with-paused-transfer.png')
        mark('native-install-restart-kept-profile-and-verified-executable',dict(
            version=args.candidate_version,sha256=new_hash,elapsed_seconds=round(time.monotonic()-started,3)))

        def no_old_requests():
            with lock:return not any(r['allowed_after_restart'] for r in requests)
        assert no_old_requests(),'Unapproved restart of the paused transfer'
        proceed.set()
        resume.click_input()
        def positive_range():
            with lock:return next((r['first'] for r in requests if r['allowed_after_restart'] and r['first']>0),None)
        offset=wait(positive_range,'Resumed request did not start at a positive partial offset',25)
        target=p/'Downloads'/FILE_NAME
        wait(lambda:job().get('status')=='completed' and target.is_file(),'Resumed transfer did not complete',40)
        assert digest(target)==EXPECTED_PAYLOAD,'Resumed file integrity mismatch'
        mark('real-partial-resumed-with-byte-range-and-exact-sha256',dict(offset=offset,sha256=EXPECTED_PAYLOAD))
        action(new,'Updates')
        check=pick(new,'Check for updates',('Button',),True,12)
        wait(check.is_enabled,'Candidate update check remained busy',18)
        check.click_input()
        latest=wait(lambda:text_match(new,'You have the latest published version.'),
                    'Newly installed app did not verify itself as current',22)
        wait(lambda:text_match(new,'v'+args.candidate_version),'Upgrade version label is missing',12)
        assert not any(x.is_visible() and x.window_text()=='Download and install' for x in new.descendants())
        capture(new,out/'04-new-version-current.png')
        mark('new-process-reports-exact-current-stable-version',latest)
      except Exception:
        if last_window is not None:
            try: capture(last_window,out/'failure-window.png')
            except Exception: pass
        # Only exact controlled paths belong here. Markers provide native helper
        # evidence without editing the updater package or spawning its process.
        report['failure_state']=dict(registry_version=readreg(UNINSTALL,'DisplayVersion'),
          stages=[{m:True for m in ('ready','error','handoff.json') if (entry/m).is_file()} for entry in cache.glob('update-*')])
        try:report['failure_state']['partial']=job()
        except Exception:pass
        raise
      finally:
        # Keep the actual upgrade result distinct from disposal of the isolated
        # CI install. Preserve failures and wait for the real helper to release
        # the verified launch before starting the separately checked uninstall.
        import sys
        primary_error=sys.exc_info()[0] is not None
        if exe.is_file():
            try:
                wait(lambda:not any((entry/'handoff.json').is_file() or (entry/'ready').is_file()
                                    for entry in cache.glob('update-*')),
                     'Updater did not finish releasing its private handoff',30)
                shutdown(exe)
                # The downloader/WebView tree and Defender can briefly retain
                # handles, even after the app process is gone.
                time.sleep(2)
                uninstall(app_dir)
                report['cleanup']={'passed':True}
            except Exception as cleanup_error:
                report['cleanup']={'passed':False,'error':str(cleanup_error),
                                   'app_path_exists':exe.exists(),
                                   'uninstaller_exists':(app_dir/'Uninstall.exe').exists(),
                                   'registry_location':readreg(UNINSTALL,'InstallLocation')}
                shutdown(exe)
                if not primary_error: raise


def window_for_with_timeout(desktop,path,old_pid,timeout):
    def matching():
        for window in desktop.windows(title='You Want Download'):
            pid=window.element_info.process_id
            if pid==old_pid or not window.is_visible():continue
            try:
                if Path(psutil.Process(pid).exe()).resolve()==path.resolve():return window
            except (psutil.NoSuchProcess,psutil.AccessDenied):
                pass
    return wait(matching,'Real updater did not launch the replacement executable',timeout)


def sha_argument(value):
    if not re.fullmatch(r'[0-9a-f]{64}', value):
        raise argparse.ArgumentTypeError('A whole lowercase SHA-256 digest is required')
    return value


def main():
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('For disposable GitHub-hosted Windows runners only')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',required=True,type=Path,help='Exact public v0.5.36 official Setup file')
    parser.add_argument('--candidate-version',required=True,type=release_version)
    parser.add_argument('--candidate-setup-sha256',required=True,type=sha_argument)
    parser.add_argument('--candidate-exe-sha256',required=True,type=sha_argument)
    parser.add_argument('--out',type=Path,default=Path('qa-public-updater'))
    args=parser.parse_args()
    args.baseline=args.baseline.resolve(strict=True)
    assert args.baseline.is_file() and digest(args.baseline)==BASELINE_SETUP_SHA,'Official older Setup SHA-256 mismatch'
    assert readreg(UNINSTALL,'InstallLocation') is None,'Refusing to modify an existing installation'
    assert tuple(map(int,args.candidate_version.split('.')))>tuple(map(int,BASELINE_VERSION.split('.')))
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    report=dict(passed=False,checks={},baseline_version=BASELINE_VERSION,candidate_version=args.candidate_version)
    try:
        report['public_asset']=preflight(args.candidate_version,args.candidate_setup_sha256)
        with tempfile.TemporaryDirectory(prefix='ywd public updater ',ignore_cleanup_errors=True) as folder:
            verify(args,out,report,Path(folder))
        report['passed']=True
    except Exception as exc:
        report['error']=str(exc)
        raise
    finally:
        (out/'public-updater-results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')


if __name__=='__main__':
    main()
