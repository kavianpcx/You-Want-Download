"""Run the unmodified public v0.5.38 updater against real v0.5.39 release assets.
Disposable Windows GitHub-hosted CI only; no transport overrides or fixture binaries.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.request import Request, urlopen

import psutil
from pywinauto import Desktop
from windows_design_v2_qa import pick, wait
from windows_nova_installer_upgrade import (
    BASELINE_EXE_SHA, BASELINE_SETUP_SHA, EXE, UNINSTALL, action, assert_mode,
    assert_retained, capture, digest, fixture, installed, profile, readreg,
    run_setup, shutdown, text_match, uninstall, wait_window, write_json,
)
from windows_nova_portable_upgrade import portable_mode_no_install

REPO = "kavianpcx/You-Want-Download"
BASE = f"https://github.com/{REPO}/releases"
API = f"https://api.github.com/repos/{REPO}/releases"
SOURCE = "v0.5.38"
TARGET = "v0.5.39"
TARGET_EXE_SHA = "8e74a8e3fab269840e1a7bfe0159b793130fd3313853b0ae9e5d2cf22951b9a4"
TARGET_SETUP_SHA = "471e10b0802f193129cc9480e9d2187d43f89123c7512bbc5c38586dd59b5e40"


def get(url):
    return urlopen(Request(url, headers={"User-Agent": "YWD-public-update-QA"}), timeout=90)


def preflight(out):
    with get(API + "/latest") as response:
        release = json.load(response)
    assert release["tag_name"] == TARGET and not release["draft"] and not release["prerelease"], release["tag_name"]
    release_assets = {a["name"]: a for a in release["assets"]}
    with get(BASE + "/latest/download/update-manifest.json") as response:
        latest_body = response.read()
    with get(BASE + f"/download/{TARGET}/update-manifest.json") as response:
        tagged_body = response.read()
    assert latest_body == tagged_body, "Public latest and tagged feeds disagree"
    manifest = json.loads(latest_body)
    assert manifest["tag_name"] == TARGET
    for suffix, expected in (("x64-Setup.exe", TARGET_SETUP_SHA), ("Portable.exe", TARGET_EXE_SHA)):
        name = f"You-Want-Download-{TARGET[1:]}-{suffix}"
        asset = next(a for a in manifest["assets"] if a["name"] == name)
        assert asset["digest"] == f"sha256:{expected}", asset
        assert asset["state"] == "uploaded" and asset["size"] > 0
        assert asset["browser_download_url"] == BASE + f"/download/{TARGET}/{name}"
        public = release_assets[name]
        assert public["browser_download_url"] == asset["browser_download_url"] and public["size"] == asset["size"]
        if public.get("digest"):
            assert public["digest"] == asset["digest"]
    (out / "official-update-manifest.json").write_bytes(latest_body)
    return {"release_id": release["id"], "release_url": release["html_url"], "tag": release["tag_name"]}


def run(mode, out):
    if os.name != "nt" or os.getenv("GITHUB_ACTIONS") != "true" or os.getenv("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("Disposable hosted Windows only")
    assert readreg(UNINSTALL, "InstallLocation") is None, "Refusing an existing installation"
    out.mkdir(parents=True, exist_ok=True)
    report = {"passed": False, "mode": mode, "source": SOURCE, "target": TARGET,
              "feed_override": False, "checks": [], "run_id": os.getenv("GITHUB_RUN_ID"),
              "qa_script_commit": os.getenv("GITHUB_SHA"), "expected_updated_exe_sha256": TARGET_EXE_SHA,
              "expected_target_setup_sha256": TARGET_SETUP_SHA}
    current = None
    try:
        report["public_release"] = preflight(out)
        report["checks"].append("official public release latest and tagged feed match accepted artifact hashes")
        with tempfile.TemporaryDirectory(prefix="ywd-public-update-", ignore_cleanup_errors=True) as scratch:
            root = Path(scratch)
            data = root / "IsolatedProfile"
            cfg, env = profile(data)
            env = {k: v for k, v in env.items() if not k.startswith(("YWD_QA_", "YWD_RC_", "YWD_NOVA_PRIVATE_"))}
            state_path, expected, completed, previous_hash = fixture(cfg, data)
            write_json(state_path, expected)
            (cfg / "interface-design").write_text("v2\n", encoding="utf-8")
            suffix = "x64-Setup.exe" if mode == "installed" else "Portable.exe"
            name = f"You-Want-Download-{SOURCE[1:]}-{suffix}"
            source_binary = root / name
            with get(BASE + f"/download/{SOURCE}/{name}") as response, source_binary.open("wb") as destination:
                shutil.copyfileobj(response, destination)
            source_sha = BASELINE_SETUP_SHA if mode == "installed" else BASELINE_EXE_SHA
            assert digest(source_binary) == source_sha, "Stock baseline package does not match historical hash"
            report["baseline_package_sha256"] = source_sha
            if mode == "installed":
                target_dir = root / "Installed YWD"
                target = target_dir / EXE
            else:
                target_dir = root / "Portable YWD"
                target_dir.mkdir()
                target = target_dir / name
            try:
                if mode == "installed":
                    run_setup(source_binary, target_dir, SOURCE[1:])
                else:
                    shutil.copyfile(source_binary, target)
                    portable_mode_no_install(target)
                assert digest(target) == BASELINE_EXE_SHA
                report["checks"].append("stock public baseline executable launched without source modifications")
                desk = Desktop(backend="uia")
                proc = subprocess.Popen([str(target)], cwd=target_dir, env=env)
                current = wait_window(desk, target, None, 45)
                old_pid = current.element_info.process_id
                assert old_pid == proc.pid
                assert_mode(current, "v2")
                action(current, "Updates")
                wait(lambda: text_match(current, f"Update {TARGET} is available"),
                     "Public updater did not display the expected version offer", 45)
                wait(lambda: text_match(current, "A verified update is available to install."),
                     "Public updater did not report a verified offer", 20)
                pick(current, "Not now", ("Button",), False, 12).invoke()
                wait(lambda: not text_match(current, f"Update {TARGET} is available"),
                     "Public offer did not dismiss", 10)
                assert digest(target) == BASELINE_EXE_SHA
                cache = Path(env["LOCALAPPDATA"]) / "YouWantDownload" / "updates"
                assert not list(cache.glob("update-*")), "Package staged without consent"
                capture(current, out / "01-public-v0538-offers-v0539.png")
                report["checks"].append("public verified offer shown; no update staged before consent")
                button = pick(current, "Download and install", ("Button",), False, 25)
                wait(button.is_enabled, "Update action was not ready", 12)
                button.invoke()
                current = wait_window(desk, target, old_pid, 240)
                wait(lambda: not psutil.pid_exists(old_pid), "Old process did not exit", 25)
                report["updated_sha256"] = digest(target)
                assert report["updated_sha256"] == TARGET_EXE_SHA
                assert_mode(current, "v2")
                if mode == "installed":
                    installed(target_dir, TARGET[1:])
                else:
                    portable_mode_no_install(target)
                assert (cfg / "interface-design").read_text(encoding="utf-8-sig").strip() == "v2"
                assert_retained(state_path, expected, completed, previous_hash)
                report["checks"].extend(["updater restarted exact published target bytes",
                    "installer path and registry preserved" if mode == "installed" else "portable remained unregistered",
                    "fixture settings, history, queue, and completed file preserved"])
                capture(current, out / "02-exact-v0539-after-public-update.png")
            except Exception:
                if current is not None:
                    try:
                        capture(current, out / "diagnostic-failure.png")
                    except Exception:
                        pass
                raise
            finally:
                if mode == "installed" and (target_dir / "Uninstall.exe").exists():
                    # The stock NSIS launcher may hand removal to an asynchronous
                    # self-copy. Record the exact observed result rather than hiding
                    # cleanup failure behind successful upgrade.
                    shutdown(target)
                    report["cleanup_before"] = {
                        "registered_target_matches": Path(readreg(UNINSTALL, "InstallLocation") or "").resolve() == target_dir.resolve(),
                        "target_exists": target.exists(),
                        "uninstaller_exists": (target_dir / "Uninstall.exe").exists(),
                    }
                    completed_uninstall = subprocess.run(
                        [str(target_dir / "Uninstall.exe"), "/S"], cwd=root,
                        timeout=90, check=False)
                    report["silent_uninstall_launcher_exit"] = completed_uninstall.returncode
                    def cleanup_state():
                        result = {
                            "app_exists": target.exists(),
                            "uninstaller_exists": (target_dir / "Uninstall.exe").exists(),
                            "registration_exists": readreg(UNINSTALL, "InstallLocation") is not None,
                        }
                        report["cleanup_observed"] = result
                        return not result["app_exists"] and not result["registration_exists"]
                    wait(cleanup_state, "Silent uninstall did not remove installer-owned files/registration", 45)
                    assert completed_uninstall.returncode == 0
                    report["checks"].append("silent uninstall removed app and owned registration")
                elif target.exists():
                    shutdown(target)
            report["passed"] = True
    except Exception as error:
        report["failure"] = str(error)
        raise
    finally:
        write_json(out / "public-update-receipt.json", report)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mode", required=True, choices=("installed", "portable"))
    p.add_argument("--out", required=True, type=lambda s: Path(s).resolve())
    args = p.parse_args()
    run(args.mode, args.out)
