"""Exact packaged Windows scheduler: hold before start and preserve bytes at stop."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from windows_design_v2_qa import wait
from windows_nova_installer_upgrade import DATA, INITIAL, partial_server


def snapshot(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def run(exe, design, receipt):
    with tempfile.TemporaryDirectory(prefix="ywd-schedule-acceptance-", ignore_cleanup_errors=True) as scratch, partial_server() as fixture:
        url, prefix_sent, _, requests, lock = fixture
        root = Path(scratch)
        data = root / "roaming" / "YouWantDownload"
        dest = root / "downloads"
        data.mkdir(parents=True)
        dest.mkdir()
        (data / "interface-design").write_text(design + "\n")
        (data / "startup-choice-v1").write_text("dismissed\n")
        db = data / "downloads.json"
        now = datetime.now(timezone.utc)
        start = now + timedelta(seconds=25)
        # Stop while the fixture is still stalled, before the independent
        # 30-second transport watchdog can interrupt it on its own.
        end = start + timedelta(seconds=20)
        name = "scheduled-fixture.bin"
        final = dest / name
        db.write_text(json.dumps({
            "items": [{"id":"scheduled-fixture","fileName":name,"url":url,"directory":str(dest),
                       "target":str(final),"status":"held","queueId":"window-test","queuePosition":1,
                       "queueHeld":True,"createdAt":now.isoformat()}],
            "settings":{"concurrency":1,"segments":1,"downloadDirectory":str(dest),"autoPaste":False,
                        "networkMode":"system"},
            "queues":[{"id":"window-test","name":"Real scheduled transfer","concurrency":1,
                       "scheduledAt":start.isoformat(),"stopAt":end.isoformat()}],
        }),encoding="utf-8")
        env = dict(os.environ, APPDATA=str(data.parent), LOCALAPPDATA=str(root/"local"),
                   USERPROFILE=str(root), WEBVIEW2_USER_DATA_FOLDER=str(root/"webview"))
        for key in ("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS","WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER"):
            env.pop(key,None)
        proc = subprocess.Popen([str(exe)],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
        def job():
            return next(iter(snapshot(db).get("items",[])),{})
        try:
            assert not prefix_sent.wait(timeout=12), "Scheduler downloaded before the configured window"
            with lock:
                assert not requests, "Scheduled transfer contacted its source early"
            assert proc.poll() is None, "Application exited before schedule"
            assert prefix_sent.wait(timeout=43), "No real HTTP payload by scheduled start"
            observed_start = datetime.now(timezone.utc)
            assert observed_start >= start - timedelta(seconds=1), (observed_start,start)
            # Active progress is in memory; the engine does not rewrite
            # downloads.json on every write. Check the real partial file
            # before stop and require durable metadata after stop.
            def committed_prefix():
                for folder in (dest, dest / ".ywd-cache" / "scheduled-fixture"):
                    for path in folder.glob(".ywd-scheduled-fixture-*.part"):
                        try:
                            if path.stat().st_size == INITIAL and path.read_bytes() == DATA[:INITIAL]:
                                return path
                        except OSError:
                            continue
                return None
            part = wait(committed_prefix, "Exact partial payload did not reach disk", 10)
            assert datetime.now(timezone.utc) < end, "Did not verify an in-flight partial before cutoff"
            assert not final.exists(), "Expected interrupted, not a fully downloaded fixture"
            def stopped():
                state=job()
                if state.get("queueHeld") and state.get("status") in ("held","paused") and state.get("downloaded",0)>0:
                    return state
                return None
            state=wait(stopped,"Scheduled stop never returned the running download to held",55)
            observed_stop=datetime.now(timezone.utc)
            assert observed_stop >= end-timedelta(seconds=1), (observed_stop,end)
            assert state["downloaded"] == INITIAL < state["total"] == len(DATA)
            assert part.read_bytes() == DATA[:INITIAL] and not final.exists(), "Stop lost partial or published incomplete data"
            with lock:
                request_count=len(requests)
            time.sleep(3)
            with lock:
                assert len(requests)==request_count, "Transfer resumed unexpectedly after scheduled stop"
            receipt.update(scheduled_start=start.isoformat(),scheduled_stop=end.isoformat(),
                           observed_payload=observed_start.isoformat(),observed_hold=observed_stop.isoformat(),
                           retained_bytes=state["downloaded"],expected_total=state["total"],body_requests=request_count,passed=True)
        finally:
            subprocess.run(["taskkill","/pid",str(proc.pid),"/t","/f"],capture_output=True,check=False)


if __name__=="__main__":
    if os.name!="nt" or os.getenv("RUNNER_ENVIRONMENT")!="github-hosted":
        raise RuntimeError("Run only on disposable hosted Windows CI")
    p=argparse.ArgumentParser()
    p.add_argument("exe",type=lambda s:Path(s).resolve(strict=True))
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    identity=args.exe.with_name("COMMIT.txt").read_text().strip()
    digest=sha256(args.exe.read_bytes()).hexdigest()
    expected=args.exe.with_name("SHA256SUMS.txt").read_text().split()[0].lower()
    assert identity==os.getenv("GITHUB_SHA") and digest==expected, "Wrong packaged candidate"
    report={"product_receipt":identity,"runner_commit":os.getenv("GITHUB_SHA"),"run":os.getenv("GITHUB_RUN_ID"),
            "exe_sha256":digest,"cases":[],
            "scope":"Actual packaged scheduler with seeded window and gated loopback HTTP; this does not verify dragging the visual interface."}
    try:
        for mode in ("original","v2"):
            case={"interface":mode,"passed":False}
            report["cases"].append(case)
            run(args.exe,mode,case)
    finally:
        args.out.write_text(json.dumps(report,indent=2),encoding="utf-8")
