"""Native Nova installer + isolated updater QA, on disposable Windows CI only."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Event, Lock, Thread
import time
import winreg

import psutil
from pywinauto import Desktop, mouse
from windows_design_v2_qa import pick, click, wait

VERSION = "0.5.39"
BASELINE_VERSION = "0.5.38"
BASELINE_CHECK_CACHE_SECONDS = 15
BASELINE_SETUP_SHA = "a4cecec38dbb285d525ce1b8fd4ca1a84572c80bf3cc21298af73107d76fe0d8"
BASELINE_EXE_SHA = "f0c3723b2c9a73040551494cc0272933eef6179ca7ea89cde1119aa58fc3953d"
BASELINE_SETUP_BYTES = 6193920
# Test-only opt-in for the next-generation candidate. Keep the prior lane default.
if os.environ.get("YWD_QA_BASELINE") == "0.5.39":
    if os.environ.get("YWD_QA_CANDIDATE_VERSION") != "0.6.0":
        raise ValueError("Unrecognized next-generation candidate/version pair")
    VERSION = "0.6.0"
    BASELINE_VERSION = "0.5.39"
    BASELINE_SETUP_SHA = "471e10b0802f193129cc9480e9d2187d43f89123c7512bbc5c38586dd59b5e40"
    BASELINE_EXE_SHA = "8e74a8e3fab269840e1a7bfe0159b793130fd3313853b0ae9e5d2cf22951b9a4"
    BASELINE_SETUP_BYTES = 6362304
if os.environ.get("YWD_QA_BASELINE") == "0.6.0":
    if os.environ.get("YWD_QA_CANDIDATE_VERSION") != "0.6.1":
        raise ValueError("Unrecognized patch candidate/version pair")
    VERSION = "0.6.1"
    BASELINE_VERSION = "0.6.0"
    BASELINE_SETUP_SHA = "12f645198c7fef5e62df3a726953b6bd62e6419ea64ab747c189e2792d2640f5"
    BASELINE_EXE_SHA = "5deb891f92897823ece70aaa52565c0c7a80d300f959cedcf8bbd64f833f4fe2"
    BASELINE_SETUP_BYTES = 7291731
if os.environ.get("YWD_QA_BASELINE") == "0.6.1":
    if os.environ.get("YWD_QA_CANDIDATE_VERSION") != "0.6.2":
        raise ValueError("Unrecognized product logic candidate/version pair")
    VERSION = "0.6.2"
    BASELINE_VERSION = "0.6.1"
    BASELINE_SETUP_SHA = "409cec0343f5918d529e86f5d5a28ea7493cdb36da9222d6ce8ad6cf3048f644"
    BASELINE_EXE_SHA = "add2fdf8f4f4f74d420e48172fa1fe4372e3d404e1e8d264a78a5fefa18787cd"
    BASELINE_SETUP_BYTES = 7308644
if os.environ.get("YWD_QA_BASELINE") == "0.6.2":
    if os.environ.get("YWD_QA_CANDIDATE_VERSION") != "0.6.3":
        raise ValueError("Unrecognized quality refinement candidate/version pair")
    VERSION = "0.6.3"
    BASELINE_VERSION = "0.6.2"
    BASELINE_SETUP_SHA = "1a9b4d28a4004ea990de50916e06716308b54430685eb7936c41a553041d9235"
    BASELINE_EXE_SHA = "7ab12a5f9e64c43646fcc1b00d5960124f1a702ba8511fcc01d798174bb100c6"
    BASELINE_SETUP_BYTES = 7445586
if os.environ.get("YWD_QA_BASELINE") == "0.6.3":
    if os.environ.get("YWD_QA_CANDIDATE_VERSION") != "0.6.4":
        raise ValueError("Unrecognized daily controls candidate/version pair")
    VERSION = "0.6.4"
    BASELINE_VERSION = "0.6.3"
    BASELINE_SETUP_SHA = "9dcf8025cfa8c488b7003c4cd5b1e33172a12944087be12cc3c577f28ae708b9"
    BASELINE_EXE_SHA = "2aa05ca196328de3389bb3285f1d42458d6e59a4c582a7e836b4529fa33f6ba3"
    BASELINE_SETUP_BYTES = 7447349
MAXIMUM_SETUP_BYTES = 7500000
FILE_NAME = "Nova interrupted update transfer.bin"
FILE_ID = "nova-stageb-update-active"
CHUNK = 65536
INITIAL = CHUNK * 32
DATA = bytes(range(256)) * 32768
EXPECTED_PAYLOAD = sha256(DATA).hexdigest()
REL = "/kavianpcx/You-Want-Download/releases"
NAME = f"You-Want-Download-{VERSION}-x64-Setup.exe"

EXE = 'You-Want-Download.exe'
UNINSTALL = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\YouWantDownload'


def digest(path):
    with path.open('rb') as f:
        from hashlib import file_digest
        return file_digest(f, 'sha256').hexdigest()


def readreg(key, value=''):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            return winreg.QueryValueEx(handle, value)[0]
    except FileNotFoundError:
        return None


def installed(path, expected_version):
    actual=readreg(UNINSTALL, 'DisplayVersion')
    assert actual==expected_version, f'Unexpected installer registry version: {actual!r}; expected {expected_version!r}'
    location = readreg(UNINSTALL, 'InstallLocation')
    assert location and Path(location).resolve() == path.resolve(), f'Unexpected install location: {location}'
    assert (path / EXE).is_file() and (path / 'Uninstall.exe').is_file(), 'Distribution payload missing'
    version_info = {}
    if expected_version in ("0.6.1", "0.6.2", "0.6.3", "0.6.4"):
        # ProductVersion in the prior public binary was blank through the
        # Windows managed VersionInfo API, although registry version matched.
        # Verify the actual installed executable AND generated uninstaller.
        command = "(Get-Item -LiteralPath $env:YWD_QA_IDENTITY_PATH).VersionInfo | Select-Object ProductVersion,FileVersion,ProductName,FileDescription | ConvertTo-Json -Compress"
        for binary in (path / EXE, path / 'Uninstall.exe'):
            data = subprocess.check_output(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                env=dict(os.environ, YWD_QA_IDENTITY_PATH=str(binary)), text=True, timeout=15)
            info = json.loads(data)
            allowed = {expected_version, expected_version + ".0"}
            assert info["ProductVersion"] in allowed and info["FileVersion"] in allowed and info["ProductName"] == "You Want Download" and info["FileDescription"].startswith("You Want Download"), (str(binary), info)
            version_info[binary.name] = info
    return version_info


def run_setup(setup, path, expected_version):
    # NSIS requires the last /D argument unquoted, including spaces in its value.
    subprocess.run(f'"{setup}" /S /D={path}', executable=str(setup), check=True, timeout=100)
    installed(path, expected_version)


def shutdown(path):
    matches=[]
    for process in psutil.process_iter(['exe']):
        try:
            if process.info['exe'] and Path(process.info['exe']).resolve() == path.resolve():
                process.terminate();matches.append(process)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    _, alive=psutil.wait_procs(matches,timeout=7)
    for process in alive:
        try:process.kill()
        except psutil.NoSuchProcess:pass
    psutil.wait_procs(alive,timeout=4)


def uninstall(path):
    shutdown(path / EXE)
    uninstaller=path / 'Uninstall.exe'
    if uninstaller.exists():
        subprocess.run([str(uninstaller), '/S'], check=True, timeout=90)
        wait(lambda:not (path / EXE).exists() and readreg(UNINSTALL,'InstallLocation') is None,
             'Silent uninstall did not remove the installer-owned files/registration',14)


def profile(root):
    cfg = root/'Roaming'/'YouWantDownload'
    cfg.mkdir(parents=True)
    (root/'Downloads').mkdir()
    # Prevent an unrelated first-launch suggestion from covering the real app.
    (cfg/'startup-choice-v1').write_text('dismissed\n')
    (root/'Local').mkdir()
    env=dict(os.environ, APPDATA=str(cfg.parent), LOCALAPPDATA=str(root/'Local'), USERPROFILE=str(root), WEBVIEW2_USER_DATA_FOLDER=str(root/'WebView2'))
    return cfg,env


def wait_out_baseline_update_check_cache(offer_seen_at):
    # Stock v0.5.38 CheckGate uses the same cached answer for startup and
    # explicit checks until 15s after the network result completed. A visible
    # startup offer is after that completion. Wait only the remaining time
    # (with a small margin) when requiring a second actual HTTP request.
    fresh_at=offer_seen_at+BASELINE_CHECK_CACHE_SECONDS+.25
    time.sleep(max(0,fresh_at-time.monotonic()))


def window_for(desktop, path, old=None):
    def matching():
        for window in desktop.windows(title='You Want Download'):
            pid=window.element_info.process_id
            if pid==old or not window.is_visible():continue
            try:
                if Path(psutil.Process(pid).exe()).resolve()==path.resolve():return window
            except (psutil.NoSuchProcess, psutil.AccessDenied):pass
    return wait(matching,'Installed Wails main window did not appear',35)


def capture(window,path):
    window.set_focus()
    r=window.rectangle()
    mouse.move(coords=(max(0,r.left-6),max(0,r.top-6)))
    time.sleep(.28)
    image=window.capture_as_image()
    assert image.getbbox(), 'Captured window is empty'
    image.save(path)


def action(window,label):
    return click(window,label,('Button','TabItem','MenuItem'),True)


def assert_mode(window,mode):
    if mode=='original':
        pick(window,'Tasks',('Button','MenuItem','Group','Text'),True,22)
    else:
        pick(window,'Search or paste a link',('Button','Edit','Group','Text'),True,22)
    pick(window,'Add URL',('Button',),True,14)


def fixture(cfg, root):
    d=root/'Downloads'
    completed=d/'Upgrade completed proof.bin'
    completed.write_bytes(b'Installed upgrade must preserve exact existing download bytes.\n'*96)
    now=datetime.now(timezone.utc)
    items=[
        dict(id='rc-completed',url='https://downloads.example.com/rc-completed.bin',fileName=completed.name,
             directory=str(d),target=str(completed),status='completed',downloaded=completed.stat().st_size,
             total=completed.stat().st_size,createdAt=now.isoformat()),
        dict(id='rc-queued',url='https://downloads.example.com/rc-held.zip',fileName='Upgrade queued proof.zip',
             directory=str(d),target=str(d/'Upgrade queued proof.zip'),status='held',queueId='rc-history-queue',
             queuePosition=1,queueHeld=True,downloaded=0,total=4096,createdAt=now.isoformat()),
    ]
    state=dict(items=items,settings=dict(concurrency=2,segments=8,retries=1,autoPaste=False,downloadDirectory=str(d),networkMode='system'),
               queues=[dict(id='rc-history-queue',name='Upgrade retained queue',concurrency=2,
                            scheduledAt=(now+timedelta(days=7)).isoformat())])
    path=cfg/'downloads.json';path.write_text(json.dumps(state),encoding='utf-8')
    (cfg/'interface-design').write_text('original\n')
    return path,state,completed,digest(completed)


def assert_retained(path, expected, completed, original_hash):
    current=json.loads(path.read_text(encoding='utf-8-sig'))
    lookup={x['id']:x for x in current['items']}
    assert len(lookup)==len(current['items'])==len(expected['items']), 'History IDs duplicated or lost'
    for old in expected['items']:
        item=lookup[old['id']]
        for key in ('fileName','url','target','status','downloaded','total','queueId','queuePosition','queueHeld'):
            assert item.get(key)==old.get(key),(key,item.get(key),old.get(key))
    queues={q['id']:q for q in current['queues']}
    for old in expected['queues']:
        for key in ('id','name','concurrency'):
            assert queues[old['id']].get(key)==old.get(key),(key,queues)
        loaded=datetime.fromisoformat(queues[old['id']]['scheduledAt'].replace('Z','+00:00'))
        saved=datetime.fromisoformat(old['scheduledAt'])
        assert abs((loaded-saved).total_seconds())<1, (loaded,saved)
    for key in ('concurrency','segments','retries','autoPaste','downloadDirectory','networkMode'):
        assert current['settings'].get(key,False if key=='autoPaste' else None)==expected['settings'][key],key
    assert digest(completed)==original_hash,'Installer altered downloaded file contents'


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


@contextmanager
def update_fixture(setup):
    """Serve the candidate bytes, while the baseline validates the original HTTPS metadata shape."""
    requests, lock = [], Lock()
    data=setup.read_bytes()
    path = REL + f"/download/v{VERSION}/" + NAME
    manifest=json.dumps({
        "tag_name":"v"+VERSION, "draft":False, "prerelease":False,
        "assets":[{"name": NAME, "state":"uploaded", "digest":"sha256:"+sha256(data).hexdigest(),
                   "browser_download_url":"https://github.com"+path, "size":len(data)}]
    }).encode()
    latest=REL+"/latest/download/update-manifest.json"
    tagged=REL+f"/download/v{VERSION}/update-manifest.json"
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_GET(self):
            if self.path not in (latest,tagged,path):
                return self.send_error(404)
            payload=data if self.path==path else manifest
            with lock: requests.append(self.path.rsplit("/", 1)[-1] if self.path==path else
                                       ("latest-manifest" if self.path==latest else "tagged-manifest"))
            self.send_response(200)
            self.send_header("Content-Type","application/octet-stream" if self.path==path else "application/json")
            self.send_header("Content-Length",str(len(payload)))
            self.end_headers(); self.wfile.write(payload)
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try: yield f"http://127.0.0.1:{server.server_port}", requests, lock
        finally:
            server.shutdown()
            thread.join(timeout=3)


def shortcut_targets(path):
    import pythoncom
    from win32com.shell import shell, shellcon
    folder = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_PROGRAMS, None, 0)) / "You Want Download"
    paths = []
    for link in (folder / "You Want Download.lnk", folder / "Uninstall.lnk"):
        if not link.is_file():
            continue
        # WScript.Shell.TargetPath replaced non-ANSI characters with '?' on
        # this runner. Read the actual stored target with IShellLinkW.
        shortcut = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None,
                pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLinkW)
        shortcut.QueryInterface(pythoncom.IID_IPersistFile).Load(str(link))
        target, _ = shortcut.GetPath(0x0004)  # SLGP_RAWPATH from ShObjIdl_core.h
        assert target, f"Shell link has no filesystem target: {link}"
        paths.append(Path(target).resolve())
    return paths


def check_shortcuts(path):
    expected = {Path(path / EXE).resolve(), Path(path / "Uninstall.exe").resolve()}
    actual = set(shortcut_targets(path))
    assert actual == expected, f"Start menu target mismatch: expected {expected!r}, found {actual!r}"


def wait_window(desktop,path,old_pid,timeout):
    def matching():
        for window in desktop.windows(title="You Want Download"):
            pid=window.element_info.process_id
            if pid==old_pid or not window.is_visible():continue
            try:
                if Path(psutil.Process(pid).exe()).resolve()==path.resolve():return window
            except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    return wait(matching,"The actual updater did not restart into the candidate binary",timeout)


def write_json(path, obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")


def verify(args, out, report, temp):
    desktop=Desktop(backend="uia")
    # /D in older NSIS may retain an 8.3 alias of the user's starting
    # directory. The updater resolves that same file to its long path. Test
    # that realistic spelling mismatch when this hosted volume provides it.
    import win32api
    short_parent = win32api.GetShortPathName(str(temp))
    assert Path(short_parent).resolve(strict=True) == temp.resolve(strict=True)
    app_dir=Path(short_parent)/"Install path with spaces - یوونت"
    exe=app_dir/EXE
    p=temp/"Isolated upgrade profile"
    cfg,env=profile(p)
    env={k:v for k,v in env.items() if not k.startswith(("YWD_QA_","YWD_RC_","YWD_NOVA_PRIVATE_"))}
    state_path,expected,completed,preexisting=fixture(cfg,p)
    (cfg/"interface-design").write_text("v2\n",encoding="utf-8")
    expected["settings"]["segments"]=1
    cache=Path(env["LOCALAPPDATA"])/"YouWantDownload"/"updates"
    observed_setup_windows=[]
    last_window=None

    def mark(name, value=True):
        report["checks"][name]=value
        print("PASS "+name,flush=True)

    def state():
        return json.loads(state_path.read_text(encoding="utf-8-sig"))

    def job():
        return next((j for j in state()["items"] if j["id"]==FILE_ID),{})

    stop_watch=Event()
    def observer():
        # Look only at visible windows owned by the exact unique candidate setup filename.
        import ctypes
        from ctypes import wintypes
        user32=ctypes.WinDLL("user32",use_last_error=True)
        user32.IsWindowVisible.argtypes=[wintypes.HWND]
        user32.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
        callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
        @callback_type
        def inspect(hwnd,_):
            if not user32.IsWindowVisible(hwnd):return True
            pid=wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
            try:
                process=psutil.Process(pid.value)
                is_update=Path(process.exe()).name==NAME and cache in Path(process.exe()).parents
                if is_update:
                    title=ctypes.create_unicode_buffer(256)
                    user32.GetWindowTextW(hwnd,title,256)
                    observed_setup_windows.append(title.value)
            except (psutil.NoSuchProcess,psutil.AccessDenied):
                pass
            return True
        while not stop_watch.is_set():
            user32.EnumWindows(inspect,0)
            stop_watch.wait(.04)

    with partial_server() as (url,prefix_sent,proceed,range_requests,range_lock), \
         update_fixture(args.setup) as (origin,update_requests,request_lock):
      expected["items"].append(dict(id=FILE_ID,url=url,fileName=FILE_NAME,directory=str(p/"Downloads"),
        target=str(p/"Downloads"/FILE_NAME),status="paused",createdAt=datetime.now(timezone.utc).isoformat()))
      write_json(state_path,expected)
      try:
        # First use the exact previously published installer and verify matching stock EXE.
        run_setup(args.baseline,app_dir,BASELINE_VERSION)
        assert digest(exe)==BASELINE_EXE_SHA,f"Baseline Setup did not install the verified public {BASELINE_VERSION} bytes"
        check_shortcuts(app_dir)
        registered = readreg(UNINSTALL, 'InstallLocation')
        long_parent = win32api.GetLongPathName(str(app_dir))
        assert Path(registered).resolve(strict=True) == Path(long_parent).resolve(strict=True)
        report["install_location_spellings"] = {
            "registered_baseline": registered, "long_win32": long_parent,
            "eight_dot_three_alias_exercised": os.path.normcase(registered) != os.path.normcase(long_parent),
        }
        mark("verified_public_v"+BASELINE_VERSION.replace(".","")+"_install",{"setup_sha256":BASELINE_SETUP_SHA,"installed_sha256":BASELINE_EXE_SHA})

        # Only the installed baseline executable in this disposable folder is then
        # exchanged for the pinned source rebuild. Registry/install identity/profile
        # remain from the real installer. The candidate is never rebuilt or patched.
        shutil.copyfile(args.fixture_baseline,exe)
        mark("fixture_baseline_transport_only",{"sha256":digest(exe)})
        env["YWD_NOVA_PRIVATE_UPDATE_FIXTURE"]=origin
        subprocess.Popen([str(exe)],cwd=app_dir,env=env)
        old=wait_window(desktop,exe,None,45);last_window=old
        assert_mode(old,"v2")
        old_pid=old.element_info.process_id
        for name in (FILE_NAME,"Upgrade completed proof.bin","Upgrade queued proof.zip"):
            pick(old,"Select "+name,("CheckBox","DataItem","Text"),True,25)
        action(old,"Updates")
        # Settle the one real background lookup before the manual check. In
        # stock v0.5.38 it can otherwise arrive *after* the active-transfer
        # block and restore the offer, replacing Retry with Download/install.
        verified_offer=("Package integrity will be checked before installation." if BASELINE_VERSION in ("0.6.2","0.6.3") else "A verified update is available to install.")
        offer_title="Update v"+VERSION+" is available"
        wait(lambda:text_match(old,verified_offer),"No background Setup offer",12)
        wait(lambda:text_match(old,offer_title),"No real background offer prompt",8)
        offer_seen_at=time.monotonic()
        with request_lock:
            initial_count=update_requests.count("latest-manifest")
            assert initial_count>=1 and NAME not in update_requests,"Background checked installer staged a package"
        assert not list(cache.glob("update-*")),"Background offer staged without consent"
        pick(old,"Not now",("Button",),False,8).invoke()
        wait(lambda:not text_match(old,offer_title),"The background offer did not dismiss",8)
        wait_out_baseline_update_check_cache(offer_seen_at)
        check=pick(old,"Check for updates",("Button",),False,14)
        wait(check.is_enabled,"Update check stayed busy",12)
        check.invoke()

        def manual_manifest_requested():
            with request_lock:
                return update_requests.count("latest-manifest")>initial_count

        wait(manual_manifest_requested,"Manual Setup check did not reach the updater",12)
        shown=wait(lambda:text_match(old,verified_offer),"No verified manual Setup offer",15)
        wait(lambda:text_match(old,"v"+VERSION),"The exact replacement version was not visible",8)
        with request_lock:
            assert NAME not in update_requests,"Manual offer fetched Setup without consent"
            mark("background_and_manual_manifest_requests",update_requests.count("latest-manifest"))
        assert not list(cache.glob("update-*")),"Manual offer staged without consent"
        capture(old,out/"01-baseline-offers-isolated-update.png")
        mark("verified_offer_without_auto_install",shown)

        # Start the real fixture only after the offer checks, so the baseline's
        # 30-second stalled-body watchdog cannot consume the acceptance window.
        action(old,"All downloads")
        action(old,"Resume "+FILE_NAME)
        assert prefix_sent.wait(24),"No real stalled partial network transfer"
        part=p/"Downloads"/f".ywd-{FILE_ID}-0.part"
        wait(lambda:part.stat().st_size==INITIAL,"Baseline did not commit the exact stalled fixture prefix",8)
        action(old,"Updates")
        wait(lambda:job().get("status")=="downloading",
             "Stalled fixture must still be actively downloading at actual install consent",4)
        action(old,"Download and install")
        blocked=wait(lambda:text_match(old,"Pause or finish active downloads before installing the update."),
                     "Active download should block upgrade",15)
        assert psutil.pid_exists(old_pid) and not list(cache.glob("update-*"))
        with request_lock: assert NAME not in update_requests,"Downloaded update against active-transfer safety gate"
        mark("active_transfer_block",blocked)
        action(old,"All downloads")
        action(old,"Pause "+FILE_NAME)
        wait(lambda:job().get("status")=="paused" and job().get("downloaded",0)>0,
             "Pause did not persist partial bytes",25)
        paused=job()
        assert paused["downloaded"]==INITIAL<len(DATA),paused
        expected["items"][-1]=paused
        action(old,"Updates")
        # v0.5.38's V2 controller labels an eligible action Retry after the
        # active-download gate surfaces a recoverable failure. It retains the
        # already verified offer; the user need not check/download it anew.
        install=pick(old,"Retry",("Button",),False,14)
        wait(install.is_enabled,"Install control stayed disabled",20)
        started=time.monotonic()
        watcher=Thread(target=observer,daemon=True);watcher.start()
        try:
            install.click_input()  # No test harness call to the candidate process or Setup.
            new=wait_window(desktop,exe,old_pid,220);last_window=new
            wait(lambda:not psutil.pid_exists(old_pid),"Old process stayed alive after restart",25)
        finally:
            stop_watch.set();watcher.join(timeout=3)
        report["installed_version_info"] = installed(app_dir,VERSION)
        assert digest(exe)==digest(args.portable),"Silent Setup installed different bytes than exact packaged Portable"
        assert not observed_setup_windows, f"Silent update displayed an installer window: {observed_setup_windows}"
        with request_lock:
            assert update_requests.count(NAME)>=1 and "tagged-manifest" in update_requests,update_requests
            report["isolated_feed_requests"]=list(update_requests)
        mark("actual_native_helper_silent_setup_restart",dict(
            installed_sha256=digest(exe), elapsed_seconds=round(time.monotonic()-started,3),
            installer_window_sampling_interval_seconds=.04))
        assert_mode(new,"v2")
        assert (cfg/"interface-design").read_text(encoding="utf-8-sig").strip()=="v2"
        assert_retained(state_path,expected,completed,preexisting)
        check_shortcuts(app_dir)
        # Compare the actual registered executable, not 8.3 versus long spelling.
        # Require a fully quoted path with no arguments, and the same installed file.
        registered_uninstall=readreg(UNINSTALL,"UninstallString")
        quoted=re.fullmatch(r'"([^"]+)"', registered_uninstall or "")
        assert quoted and Path(quoted[1]).is_absolute(), f"Unexpected UninstallString: {registered_uninstall!r}"
        registered_path=Path(quoted[1])
        assert registered_path.name.casefold()=="uninstall.exe" and registered_path.samefile(app_dir/"Uninstall.exe"), (
            f"Registered uninstaller did not identify this installation: {registered_uninstall!r}"
        )
        report["uninstaller_sha256"]=digest(app_dir/"Uninstall.exe")
        report["uninstaller_bytes"]=(app_dir/"Uninstall.exe").stat().st_size
        capture(new,out/"02-candidate-restored-v2-profile.png")
        mark("retained_history_settings_queue_interface_and_shortcuts",paused["downloaded"])
        resume=pick(new,"Resume "+FILE_NAME,("Button",),True,20)
        with range_lock:
            assert not any(r["allowed_after_restart"] for r in range_requests),"Unexpected resume before consent"
        proceed.set();resume.click_input()
        def positive_range():
            with range_lock:
                return next((r["first"] for r in range_requests if r["allowed_after_restart"] and r["first"]>0),None)
        offset=wait(positive_range,"No Range resumed at positive offset",30)
        target=p/"Downloads"/FILE_NAME
        wait(lambda:job().get("status")=="completed" and target.is_file(),"Paused transfer did not complete",50)
        assert digest(target)==EXPECTED_PAYLOAD,"Resume corrupted controlled file"
        capture(new,out/"03-candidate-completed-resumed-transfer.png")
        mark("actual_partial_resumed_exact_sha256",dict(offset=offset,sha256=EXPECTED_PAYLOAD))

        wait(lambda:not any((entry/"handoff.json").is_file() or (entry/"ready").is_file()
                            for entry in cache.glob("update-*")),
             "Update helper did not release staging artifacts",35)
        if BASELINE_VERSION in ("0.5.39", "0.6.0", "0.6.1", "0.6.2", "0.6.3"):
            # This is the actual installation just returned by the existing
            # application's in-app updater, not a manual Setup substitution.
            # Capture ordinary /S launcher and exact three-part removal.
            from windows_nova_installer_lifecycle import diagnose_silent_uninstall
            shutdown(exe)
            before_removal = {"app_sha256": digest(exe), "uninstaller_sha256": digest(app_dir/"Uninstall.exe"),
                              "registry_install_location": readreg(UNINSTALL, "InstallLocation")}
            report["post_in_app_upgrade_uninstall_identity"] = before_removal
            diagnose_silent_uninstall(app_dir, temp, report, cwd=Path.cwd())
            assert report["checks"]["stock_silent_uninstall"]["passed"] is True
        else:
            uninstall(app_dir)
        assert not shortcut_targets(app_dir),"Installer-owned Start menu shortcuts remained after uninstall"
        assert state_path.exists() and digest(target)==EXPECTED_PAYLOAD and digest(completed)==preexisting
        assert (cfg/"interface-design").read_text(encoding="utf-8-sig").strip()=="v2"
        mark("actual_uninstall_preserved_profile_and_downloaded_data")
      except Exception:
        if last_window is not None:
            try: capture(last_window,out/"failure-window.png")
            except Exception: pass
        with request_lock:
            failed_requests=list(update_requests)
        report["failure"]={"registry_version": readreg(UNINSTALL,"DisplayVersion"),
                           "isolated_feed_requests":failed_requests,
                           "observed_setup_windows": observed_setup_windows,
                           "installed_binary_exists": exe.is_file(),
                           "helper_stages": [{m: True for m in ("ready","error","handoff.json") if (entry/m).is_file()}
                                             for entry in cache.glob("update-*")]}
        shutdown(exe)
        raise


def verify_recovery(args, out, report, temp):
    """Reject an existing foreign EXE at a path valid for the Welcome page."""
    from pywinauto import Application
    foreign_dir=temp/"non-owned setup destination"
    foreign_dir.mkdir()
    file_path=foreign_dir/EXE
    file_path.write_bytes(b"Unrelated file must not be modified.")
    pinned=digest(file_path)
    cli=f'"{args.setup}" /D={foreign_dir}'
    proc=subprocess.Popen(cli,executable=str(args.setup))
    try:
        app=Application(backend="win32").connect(process=proc.pid,timeout=30)
        window=app.window(title_re=r"You Want Download .*",class_name="#32770")
        window.wait("visible",timeout=30)
        destination=window.child_window(class_name="Edit")
        destination.wait("visible",timeout=12)
        assert Path(destination.window_text()).resolve()==foreign_dir.resolve(), "Unexpected destination in actual welcome"
        launch=window.child_window(title_re=r"(?:&)?Install",class_name="Button")
        launch.wait("visible enabled",timeout=15).click_input()
        failure=window.child_window(title="Installation failed",class_name="Static")
        try:
            failure.wait("visible",timeout=35)
            # P14 separates the reason from the action. Assert both actual
            # captions instead of the obsolete single caption, without
            # weakening the existing foreign-file protection assertions.
            if VERSION in ("0.6.0", "0.6.1", "0.6.2", "0.6.3", "0.6.4"):
                reason="This folder contains application files not owned by this installation."
                recovery="Close Setup and restart it to choose another folder."
                window.child_window(title=recovery,class_name="Static").wait("visible",timeout=9)
            else:
                reason="Choose another folder. This destination already contains application files not owned by this installation."
            window.child_window(title=reason,class_name="Static").wait("visible",timeout=9)
            window.capture_as_image().save(out/"04-setup-real-error.png")
            details=window.child_window(title="Show technical details",class_name="Button")
            details.wait("visible enabled",timeout=10).click_input()
            window.child_window(title="Hide technical details",class_name="Button").wait("visible",timeout=8)
            diagnostic=window.child_window(class_name="Edit")
            diagnostic.wait("visible",timeout=8)
            assert reason in diagnostic.window_text()
            assert f"Package {VERSION}" in diagnostic.window_text()
            assert "Installation folder:" in diagnostic.window_text()
            if VERSION in ("0.6.0", "0.6.1", "0.6.2", "0.6.3", "0.6.4"):
                # The lifecycle suite independently checks actual clipboard
                # bytes; confirm this action is reachable in the real outcome.
                window.child_window(title="Copy diagnostic details",class_name="Button").wait("visible enabled",timeout=8)
                report["checks"]["foreign_destination_recovery_guidance"]={
                    "reason":reason,"instruction":recovery,"copy_details_visible":True}
            window.capture_as_image().save(out/"05-setup-real-error-details.png")
        except Exception:
            if window.exists():
                window.capture_as_image().save(out/"04-setup-unexpected-recovery-state.png")
            raise
        window.child_window(control_id=1, title_re=r"^(?:&)?Close$",class_name="Button").click_input()
        assert proc.wait(timeout=20)!=0,"Interactive setup falsely reported success"
    finally:
        if proc.poll() is None:proc.terminate()
    silent=subprocess.run(f'"{args.setup}" /S /D={foreign_dir}',executable=str(args.setup),timeout=60)
    assert silent.returncode!=0,"Silent setup falsely reported success on a foreign target"
    assert digest(file_path)==pinned,"Setup overwrote an unrelated user file"
    assert readreg(UNINSTALL,"InstallLocation") is None,"Failed Setup left a live registry installation"
    report["checks"]["genuine_setup_failure_preserves_non_owned_data"]={"silent_exit":silent.returncode}
    correct=temp/"Successful recovery path"
    run_setup(args.setup,correct,VERSION)
    assert digest(correct/EXE)==digest(args.portable),"Recovery setup installed different bytes"
    uninstall(correct)
    report["checks"]["retry_after_failure_succeeds"]=True


def main():
    if os.name!="nt" or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise RuntimeError("Run only on a disposable GitHub-hosted Windows runner.")
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("baseline","fixture-baseline","setup","portable","out"):
        parser.add_argument("--"+name,required=True,type=Path)
    args=parser.parse_args()
    for name in ("baseline","fixture_baseline","setup","portable"):
        setattr(args,name,getattr(args,name).resolve(strict=True))
    args.out.mkdir(parents=True,exist_ok=True)
    report=dict(passed=False,checks={},candidate_commit=os.environ.get("GITHUB_SHA"),ci_run_id=os.environ.get("GITHUB_RUN_ID"),
                baseline={"version":BASELINE_VERSION,"setup_bytes":BASELINE_SETUP_BYTES},
                candidate={"version":VERSION,
                           "setup_bytes":args.setup.stat().st_size,"setup_sha256":digest(args.setup),
                           "portable_bytes":args.portable.stat().st_size,"portable_sha256":digest(args.portable)},
                transport_scope=f"The exact public installer is verified before substituting the pinned {BASELINE_VERSION} "
                  "fixture-only updater transport. Candidate uses exact distribution bytes; GitHub production "
                  "feed, account and TLS certificate trust store never touched.")
    try:
        assert args.setup.name==NAME,"Unexpected candidate setup filename"
        assert args.baseline.stat().st_size==BASELINE_SETUP_BYTES and digest(args.baseline)==BASELINE_SETUP_SHA
        assert args.setup.stat().st_size<=MAXIMUM_SETUP_BYTES,"Candidate exceeds the 7,500,000-byte budget"
        assert readreg(UNINSTALL,"InstallLocation") is None,"Refusing to overwrite an unrelated Windows installation"
        with tempfile.TemporaryDirectory(prefix="ywd nova installer ",ignore_cleanup_errors=True) as folder:
            verify(args,args.out,report,Path(folder))
            verify_recovery(args,args.out,report,Path(folder))
        report["passed"]=True
    except Exception as exc:
        report["error"]=str(exc)
        raise
    finally:
        write_json(args.out/"nova-installer-upgrade-results.json",report)


if __name__=="__main__":
    main()
