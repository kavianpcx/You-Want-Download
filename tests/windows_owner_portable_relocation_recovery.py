"""Exact Portable upgrade, on a non-system local volume of disposable Windows CI only."""
import argparse
from contextlib import contextmanager
import ctypes
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Lock, Thread
import time
import winreg

import psutil
from pywinauto import Desktop
import win32api
import win32file

from windows_design_v2_qa import click, pick, wait
from windows_nova_browser_management import (
    HOST, ORIGIN, clipboard_text, close_runner_browser, current_registration,
    current_windows, restore_registration,
)
from windows_nova_installer_upgrade import (
    BASELINE_EXE_SHA, BASELINE_VERSION, DATA, EXPECTED_PAYLOAD, FILE_ID, FILE_NAME,
    INITIAL, REL, UNINSTALL, VERSION, action, assert_mode, assert_retained, capture,
    digest, fixture, partial_server, profile, readreg, shutdown, text_match,
    wait_out_baseline_update_check_cache, wait_window, write_json,
)

BASELINE_ASSET = f"You-Want-Download-{BASELINE_VERSION}-Portable.exe"
PORTABLE_ASSET = f"You-Want-Download-{VERSION}-Portable.exe"
BASELINE_BYTES = {"0.5.38": 18_251_264, "0.5.39": 18_406_912, "0.6.0": 20_863_488, "0.6.1": 20_944_384, "0.6.2": 21_456_384, "0.6.3": 21_473_280}[BASELINE_VERSION]

def hosted():
    return (os.name == "nt" and os.getenv("GITHUB_ACTIONS") == "true"
            and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted")

def volume_info(path):
    drive = Path(path).resolve(strict=True).anchor
    return (drive, win32api.GetVolumeInformation(drive)[1], win32file.GetDriveType(drive))

def non_system_workspace(requested, allow_same_volume=False):
    system = volume_info(os.environ["SystemRoot"])
    paths = [requested] if requested else [
        os.getenv("GITHUB_WORKSPACE"), os.getenv("RUNNER_TEMP"), os.getenv("RUNNER_WORKSPACE"),
    ]
    for path in filter(None, paths):
        p = Path(path).resolve(strict=True)
        drive, serial, kind = volume_info(p)
        if p.is_dir() and drive.casefold() != system[0].casefold() and serial != system[1] and kind == 3:
            return p, {"system_drive": system[0], "portable_drive": drive,
                       "different_local_volume": True}
    if allow_same_volume:
        # Relocation and self-upgrade on a fixed local volume remain valid
        # even if this disposable host lacks a second distinct drive.
        p = Path(requested or os.environ["RUNNER_TEMP"]).resolve(strict=True)
        drive, serial, kind = volume_info(p)
        if p.is_dir() and kind == 3:
            return p, {"system_drive": system[0], "portable_drive": drive,
                       "different_local_volume": drive.casefold() != system[0].casefold() and serial != system[1]}
    raise RuntimeError("No second distinct writable local fixed volume available. Non-system-drive acceptance not exercised.")

def portable_mode_no_install(exe):
    assert readreg(UNINSTALL, "InstallLocation") is None, "Refusing an existing Setup installation"
    assert readreg(UNINSTALL, "DisplayVersion") is None, "Unexpected installer registration"
    assert not (exe.parent / "Uninstall.exe").exists(), "Portable unexpectedly created an uninstaller"

def untouched_registration_snapshot():
    """Compare only YWD-owned integration names, not unrelated account registry."""
    from win32com.shell import shell, shellcon
    desktop = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_DESKTOPDIRECTORY, None, 0))
    programs = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_PROGRAMS, None, 0))
    paths = (desktop / "You Want Download.lnk", programs / "You Want Download" / "You Want Download.lnk",
             programs / "You Want Download" / "Uninstall.lnk")
    # Include recognized browser registry roots exercised by Setup; without
    # explicit integration setup a portable run must not change these.
    families = (r"Google\Chrome", r"Microsoft\Edge", r"BraveSoftware\Brave-Browser", r"Vivaldi",
                r"Chromium", r"Mozilla", r"Opera Software", r"Waterfox", r"LibreWolf")
    return {
        "uninstall_registration": current_registration(UNINSTALL),
        "startup": readreg(r"Software\Microsoft\Windows\CurrentVersion\Run", "KavianPCX.YouWantDownload"),
        "browser_hosts": [current_registration(fr"Software\{family}\NativeMessagingHosts\{HOST}") for family in families],
        "shortcuts": [digest(path) if path.is_file() else None for path in paths],
    }


@contextmanager
def portable_feed(portable):
    """Serve exact bytes and require both the manifest and package in the real updater."""
    data = portable.read_bytes()
    package = REL + f"/download/v{VERSION}/{PORTABLE_ASSET}"
    latest = REL + "/latest/download/update-manifest.json"
    tagged = REL + f"/download/v{VERSION}/update-manifest.json"
    manifest = json.dumps({
        "tag_name": "v" + VERSION, "draft": False, "prerelease": False,
        "assets": [{
            "name": PORTABLE_ASSET, "size": len(data), "state": "uploaded",
            "digest": "sha256:" + sha256(data).hexdigest(),
            "browser_download_url": "https://github.com" + package,
        }],
    }).encode()
    requests, lock = [], Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_): pass

        def do_GET(self):
            labels = {latest: "latest-manifest", tagged: "tagged-manifest", package: PORTABLE_ASSET}
            label = labels.get(self.path, "unexpected")
            with lock:
                requests.append(label)
            if label == "unexpected":
                return self.send_error(404)
            payload = data if self.path == package else manifest
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream" if self.path == package else "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", requests, lock
        finally:
            server.shutdown()
            worker.join(timeout=3)
            assert not worker.is_alive(), "Update fixture did not shut down"

def mark(report, name, value=True):
    report["checks"][name] = value
    print("PASS " + name, flush=True)

def prepare_packaged_chrome(wnd, desktop, cfg):
    """Use the actual Portable setup UI; leave independent browser trust tests intact."""
    key = rf"Software\Google\Chrome\NativeMessagingHosts\{HOST}"
    previous = current_registration(key)
    close_runner_browser("chrome.exe")
    try:
        click(wnd, "Set up in browser", ("Button",))
        pick(wnd, "Browser", ("ComboBox", "Button")).click_input()
        click(wnd, "Google Chrome", ("ListItem", "MenuItem", "RadioButton", "Button", "Text"))
        sequence = ctypes.windll.user32.GetClipboardSequenceNumber()
        click(wnd, "Set up extension", ("Button",))
        wait(lambda: ctypes.windll.user32.GetClipboardSequenceNumber() != sequence,
             "Fresh Portable browser setup did not send a new Chrome address", 25)
        assert wait(clipboard_text, "Browser address not available", 8) == "chrome://extensions/"
        wait(lambda: current_windows(desktop, "chrome.exe"),
             "Fresh Portable browser setup did not start stock Chrome", 20)
        registration = current_registration(key)[2]
        assert registration, "Fresh Portable did not register the exact native host"
        packet_path = Path(registration[0]).resolve(strict=True)
        assert packet_path.is_relative_to(cfg.resolve(strict=True)), packet_path
        packet = json.loads(packet_path.read_text(encoding="utf-8-sig"))
        assert packet["type"] == "stdio" and packet["name"] == HOST and packet["allowed_origins"] == [ORIGIN]
        helper = Path(packet["path"]).resolve(strict=True)
        assert helper.is_file() and helper.is_relative_to(cfg.resolve(strict=True)), helper
        prepared = packet_path.parent / "browser-extension" / "manifest.json"
        # The exact bundled extension has its own lifecycle, independent of the app.
        extension_version = json.loads(prepared.read_text(encoding="utf-8-sig"))["version"]
        manifest = Path(__file__).resolve().parents[1] / "browser-extension" / "manifest.json"
        assert extension_version == json.loads(manifest.read_text(encoding="utf-8"))["version"]
        return {"helper_sha256": digest(helper), "extension_version": extension_version,
                "stock_chrome_launched": True, "copied_address": "chrome://extensions/",
                "native_messaging_session_verified": False}
    finally:
        try:
            close_runner_browser("chrome.exe")
        finally:
            restore_registration(previous)

def fresh_exact_portable(args, root, report):
    desktop = Desktop(backend="uia")
    fresh = root / "Fresh portable - یوونت"
    fresh.mkdir()
    target = fresh / PORTABLE_ASSET
    shutil.copyfile(args.portable, target)
    expected_hash = report["candidate"]["portable_sha256"]
    assert digest(target) == expected_hash
    cfg, env = profile(root / "Fresh profile")
    portable_mode_no_install(target)
    proc = subprocess.Popen([str(target)], cwd=fresh, env=env)
    try:
        wnd = wait_window(desktop, target, None, 45)
        assert wnd.element_info.process_id == proc.pid
        pick(wnd, "Add URL", ("Button",), True, 20)
        action(wnd, "Settings")
        pick(wnd, "Set up in browser", ("Button",), True, 20)
        browser_setup = prepare_packaged_chrome(wnd, desktop, cfg)
        capture(wnd, args.out / "01-fresh-native-portable-browser-setup.png")
        portable_mode_no_install(target)
        assert digest(target) == expected_hash
        mark(report, "fresh_exact_native_portable_without_installer", {"sha256": expected_hash, "version": VERSION,
             "browser_setup": browser_setup})
    finally:
        shutdown(target)

def upgrade(args, root, report):
    desktop = Desktop(backend="uia")
    staging = root / "Existing portable - یوونت"
    staging.mkdir()
    target = staging / BASELINE_ASSET
    p = root / "Retained portable profile"
    cfg, env = profile(p)
    env = {k: v for k, v in env.items() if not k.startswith(("YWD_QA_", "YWD_RC_", "YWD_NOVA_PRIVATE_"))}
    state_path, expected, completed, preexisting = fixture(cfg, p)
    expected["settings"]["segments"] = 1
    (cfg / "interface-design").write_text("v2\n", encoding="utf-8")
    cache = Path(env["LOCALAPPDATA"]) / "YouWantDownload" / "updates"
    last_window = None
    relocated_target = None
    registration_before = untouched_registration_snapshot() if args.upgrade_only else None
    update_requests, request_lock = [], Lock()

    def feed_requests():
        with request_lock:
            return tuple(update_requests)

    def job():
        state = json.loads(state_path.read_text(encoding="utf-8-sig"))
        return next((j for j in state["items"] if j["id"] == FILE_ID), {})

    try:
        # First prove the stock public Portable can launch here without Setup.
        shutil.copyfile(args.baseline, target)
        assert digest(target) == BASELINE_EXE_SHA
        portable_mode_no_install(target)
        write_json(state_path, expected)
        stock = subprocess.Popen([str(target)], cwd=staging, env=env)
        old = wait_window(desktop, target, None, 45)
        last_window = old
        assert old.element_info.process_id == stock.pid
        assert_mode(old, "v2")
        portable_mode_no_install(target)
        shutdown(target)
        mark(report, "exact_stock_public_portable_launch_without_installer", {"sha256": BASELINE_EXE_SHA})

        # Replace the baseline only. Its production code and updater validation
        # are unchanged except for the pinned loopback HTTP transport.
        shutil.copyfile(args.fixture_baseline, target)
        mark(report, "fixture_baseline_transport_only", {"sha256": digest(target)})

        with partial_server() as (url, prefix_sent, proceed, ranges, range_lock), \
             portable_feed(args.portable) as (origin, update_requests, request_lock):
            expected["items"].append(dict(id=FILE_ID, url=url, fileName=FILE_NAME, directory=str(p / "Downloads"),
                target=str(p / "Downloads" / FILE_NAME), status="paused", createdAt=datetime.now(timezone.utc).isoformat()))
            write_json(state_path, expected)
            env["YWD_NOVA_PRIVATE_UPDATE_FIXTURE"] = origin
            subprocess.Popen([str(target)], cwd=staging, env=env)
            old = wait_window(desktop, target, None, 45)
            last_window = old
            assert_mode(old, "v2")
            old_pid = old.element_info.process_id
            for name in (FILE_NAME, "Upgrade completed proof.bin", "Upgrade queued proof.zip"):
                pick(old, "Select " + name, ("CheckBox", "DataItem", "Text"), True, 25)
            action(old, "Updates")
            # Stock v0.5.38 checks on startup. When its offer arrives, the
            # newly visible Install control moves the Check button. Do not
            # click stale coordinates while that presentation is changing.
            verified_offer = ("Package integrity will be checked before installation." if BASELINE_VERSION in ("0.6.2","0.6.3") else "A verified update is available to install.")
            wait(lambda: text_match(old, verified_offer), "No background Portable offer", 12)
            wait(lambda: text_match(old, "Update v" + VERSION + " is available"),
                 "No real background offer prompt", 8)
            offer_seen_at = time.monotonic()
            assert feed_requests().count("latest-manifest") >= 1
            assert PORTABLE_ASSET not in feed_requests() and not list(cache.glob("update-*")), (
                "Background offer staged or fetched an update without consent"
            )
            pick(old, "Not now", ("Button",), False, 8).invoke()
            wait(lambda: not text_match(old, "Update v" + VERSION + " is available"),
                 "The background offer did not dismiss", 8)
            request_count = feed_requests().count("latest-manifest")
            wait_out_baseline_update_check_cache(offer_seen_at)
            check = pick(old, "Check for updates", ("Button",), False, 14)
            wait(check.is_enabled, "Update check stayed busy", 12)
            check.invoke()  # Native UI Automation on the exact labeled control, not stale coordinates.
            wait(lambda: feed_requests().count("latest-manifest") > request_count, "Manual check did not reach the updater", 12)
            wait(lambda: text_match(old, verified_offer), "No verified manual Portable offer", 15)
            wait(lambda: text_match(old, "v" + VERSION), "Wrong offered version", 8)
            assert PORTABLE_ASSET not in feed_requests() and not list(cache.glob("update-*")), (
                "Manual check staged or fetched an update without consent"
            )
            mark(report, "background_and_manual_portable_offers_do_not_download", {
                "background_manifest_requests": request_count,
                "total_manifest_requests": feed_requests().count("latest-manifest"),
            })
            capture(old, args.out / "02-stock-ancestry-portable-offer.png")
            # Start the real fixture only now, so slow startup UI cannot
            # consume the baseline's 30-second stalled-body watchdog.
            action(old, "All downloads")
            action(old, "Resume " + FILE_NAME)
            assert prefix_sent.wait(24), "No actual restrained partial network transfer"
            partial = p / "Downloads" / f".ywd-{FILE_ID}-0.part"
            wait(lambda: partial.stat().st_size == INITIAL,
                 "Baseline did not commit the exact stalled fixture prefix", 8)
            action(old, "Updates")
            wait(lambda: job().get("status") == "downloading",
                 "Stalled fixture must still be actively downloading at actual install consent", 4)
            action(old, "Download and install")
            wait(lambda: text_match(old, "Pause or finish active downloads before installing the update."),
                 "Active download should block upgrade", 15)
            assert psutil.pid_exists(old_pid) and not list(cache.glob("update-*"))
            with request_lock:
                assert PORTABLE_ASSET not in update_requests, "Portable downloaded despite active-transfer block"
            mark(report, "offer_no_auto_install_and_active_transfer_block")

            action(old, "All downloads")
            action(old, "Pause " + FILE_NAME)
            wait(lambda: job().get("status") == "paused" and job().get("downloaded", 0) > 0,
                 "Pause did not persist partial bytes", 25)
            paused = job()
            assert paused["downloaded"] == INITIAL < len(DATA), paused
            expected["items"][-1] = paused
            action(old, "Updates")
            retry = pick(old, "Retry", ("Button",), False, 14)
            wait(retry.is_enabled, "Portable install control stayed disabled", 20)
            started = time.monotonic()
            retry.click_input()        # No harness call to the updater helper or replacement executable.
            new = wait_window(desktop, target, old_pid, 220)
            last_window = new
            wait(lambda: not psutil.pid_exists(old_pid), "Old Portable process remained alive", 25)
            updated_hash = digest(target)
            assert updated_hash == report["candidate"]["portable_sha256"], "Updater relaunched unexpected executable bytes"
            assert_mode(new, "v2")
            portable_mode_no_install(target)
            with request_lock:
                assert update_requests.count(PORTABLE_ASSET) == 1 and "tagged-manifest" in update_requests and "unexpected" not in update_requests, update_requests
                report["loopback_update_feed_requests"] = list(update_requests)
            mark(report, "actual_portable_helper_atomic_replace_and_restart", dict(
                target_name=target.name, replacement_sha256=updated_hash,
                elapsed_seconds=round(time.monotonic() - started, 3), no_setup_registration=True))
            assert (cfg / "interface-design").read_text(encoding="utf-8-sig").strip() == "v2"
            assert_retained(state_path, expected, completed, preexisting)
            assert not (staging / PORTABLE_ASSET).exists(), "Unexpected duplicate Portable file"
            capture(new, args.out / "03-updated-native-portable-retained.png")
            mark(report, "settings_history_queues_interface_and_completed_file_preserved")

            resume = pick(new, "Resume " + FILE_NAME, ("Button",), True, 20)
            with range_lock:
                before = len(ranges)
                assert not any(r["allowed_after_restart"] for r in ranges), "Transfer resumed without consent"
            proceed.set()
            resume.click_input()
            download = p / "Downloads" / FILE_NAME
            wait(lambda: job().get("status") == "completed" and download.is_file(), "Resumed download did not complete", 50)
            assert digest(download) == EXPECTED_PAYLOAD
            with range_lock:
                after = ranges[before:]
                probes = [r for r in after if r["first"] == r["last"] == 0]
                payload = [r for r in after if r not in probes]
                assert len(probes) <= 1, "Excess capability probe traffic"
                assert len(payload) == 1 and payload[0]["first"] == paused["downloaded"] and payload[0]["last"] == len(DATA) - 1, after
            mark(report, "actual_partial_resumed_without_duplicate_file_payload", dict(
                start=paused["downloaded"], remaining_payload_bytes=len(DATA) - paused["downloaded"],
                requested_capability_probe_bytes=len(probes), sha256=EXPECTED_PAYLOAD))
            capture(new, args.out / "04-updated-native-portable-transfer-verified.png")
            wait(lambda: not any((entry / "handoff.json").exists() or (entry / "ready").exists()
                                for entry in cache.glob("update-*")), "Helper did not release staging artifacts", 35)
            portable_mode_no_install(target)
            if args.upgrade_only:
                # Relaunch the exact verified replacement after moving the
                # executable to another Unicode/space-containing local path.
                # This uses the documented per-user profile (not a fabricated
                # adjacent-data portability claim).
                expected["items"][-1] = job()
                shutdown(target)
                moved = root / "Relocated portable - منتقل شده"
                moved.mkdir()
                relocated_target = moved / PORTABLE_ASSET
                shutil.move(str(target), str(relocated_target))
                assert not target.exists() and digest(relocated_target) == updated_hash
                portable_mode_no_install(relocated_target)
                clean_env = dict(env)
                clean_env.pop("YWD_NOVA_PRIVATE_UPDATE_FIXTURE", None)
                relaunched = subprocess.Popen([str(relocated_target)], cwd=moved, env=clean_env)
                last_window = wait_window(desktop, relocated_target, None, 45)
                assert last_window.element_info.process_id == relaunched.pid
                assert_mode(last_window, "v2")
                for name in (FILE_NAME, "Upgrade completed proof.bin", "Upgrade queued proof.zip"):
                    pick(last_window, name, ("Text", "DataItem"), False, 20)
                assert_retained(state_path, expected, completed, preexisting)
                assert digest(download) == EXPECTED_PAYLOAD
                assert (cfg / "interface-design").read_text(encoding="utf-8-sig").strip() == "v2"
                portable_mode_no_install(relocated_target)
                assert registration_before == untouched_registration_snapshot(), "Portable altered installation, startup, shortcut or browser registration"
                capture(last_window, args.out / "05-relocated-exact-candidate-retained.png")
                mark(report, "relocated_exact_portable_retains_profile_without_system_registration", {
                    "sha256": digest(relocated_target), "version": VERSION,
                    "same_user_profile": True, "old_path_absent": True,
                    "unmodified_startup_shortcuts_browser_registration": True,
                    "partial_completed_sha256": digest(download),
                })
    except Exception:
        if last_window is not None:
            try: capture(last_window, args.out / "failure-portable-window.png")
            except Exception: pass
        report["failure"] = {
            "portable_exists": target.is_file(),
            "loopback_update_feed_requests": list(feed_requests()),
            "observed_update_staging": [{name: True for name in ("ready", "error", "handoff.json")
                                         if (entry / name).is_file()} for entry in cache.glob("update-*")],
        }
        try:
            snapshot = job()
            report["failure"]["partial"] = {key: snapshot.get(key) for key in ("status", "downloaded", "total")}
        except (OSError, ValueError):
            pass
        raise
    finally:
        if relocated_target is not None:
            shutdown(relocated_target)
        shutdown(target)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "fixture-baseline", "portable", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--workspace", type=Path, help="Workspace on a distinct local fixed drive; default is discovered from the runner")
    parser.add_argument("--artifact-id", required=True, type=int, help="Exact same-run distribution artifact ID")
    parser.add_argument("--upgrade-only", action="store_true", help="Focused existing portable upgrade and relocation only (no unrelated browser setup; allow same fixed volume when another is unavailable).")
    args = parser.parse_args()
    if not hosted():
        raise RuntimeError("Run only on disposable GitHub-hosted Windows CI")
    for field in ("baseline", "fixture_baseline", "portable"):
        setattr(args, field, getattr(args, field).resolve(strict=True))
    args.out.mkdir(parents=True, exist_ok=True)
    report = dict(passed=False, checks={}, candidate_commit=os.getenv("CANDIDATE_SHA"), ci_run_id=os.getenv("CANDIDATE_RUN"),
        recovery_run_id=os.getenv("GITHUB_RUN_ID"), recovery_driver_commit=os.getenv("GITHUB_SHA"),
        distribution_artifact_id=args.artifact_id,
        baseline={"version": BASELINE_VERSION, "bytes": args.baseline.stat().st_size, "sha256": digest(args.baseline)},
        candidate={"version": VERSION, "portable_bytes": args.portable.stat().st_size, "portable_sha256": digest(args.portable)},
        limitations=["Disposable stock Windows runner; no user machine or removable storage qualification.",
            f"Public v{BASELINE_VERSION} portable runs stock, then pinned v{BASELINE_VERSION} source with fixture transport only exercises the same updater.",
            "Candidate executable is exact and unmodified. No production feed or TLS settings changed."])
    if args.upgrade_only:
        report["limitations"].append("Relocation keeps the documented per-user profile; no claim of roaming between accounts or removable-drive qualification. Browser setup is a separate acceptance lane.")
    else:
        report["limitations"].append("Fresh Portable launches real stock Chrome and registers the scoped host via UI; extension permission, native messaging and browser traffic require the separate browser gate.")
    try:
        assert re.fullmatch(r"[a-f0-9]{40}", report["candidate_commit"] or "")
        assert re.fullmatch(r"[1-9][0-9]*", report["ci_run_id"] or "") and args.artifact_id > 0
        assert args.portable.name == PORTABLE_ASSET and args.baseline.name == BASELINE_ASSET
        assert args.baseline.stat().st_size == BASELINE_BYTES and digest(args.baseline) == BASELINE_EXE_SHA
        assert digest(args.fixture_baseline) not in (BASELINE_EXE_SHA, report["candidate"]["portable_sha256"])
        workspace, report["volume"] = non_system_workspace(args.workspace, allow_same_volume=args.upgrade_only)
        with tempfile.TemporaryDirectory(prefix="ywd nova portable ", dir=workspace, ignore_cleanup_errors=True) as folder:
            if not args.upgrade_only:
                fresh_exact_portable(args, Path(folder), report)
            upgrade(args, Path(folder), report)
        report["passed"] = True
    except Exception as exc:
        report["error"] = str(exc)
        raise
    finally:
        write_json(args.out / "nova-portable-upgrade-results.json", report)

if __name__ == "__main__":
    main()
