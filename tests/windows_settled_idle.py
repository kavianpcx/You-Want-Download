"""Warm, settled Windows process-tree benchmark for two pinned clean portable EXEs.

No WebView probe/debugging, application instrumentation, timed user input, screenshot,
foreground control, uploads, navigation, or loopback service during measurement.
"""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import re
import statistics
import subprocess
import tempfile
import time

PUBLIC_TAG = "v0.5.36"
PUBLIC_SHA = "4e06b1e6fc5659dd6124d28649dfb3e50225e8d81598c8ebb38e9a038f289dc9"


class InvalidSample(RuntimeError):
    """Sample could not satisfy the protocol; never treat it as a pass."""


def bootstrap_median(values, repetitions=12_000):
    """Deterministic percentile bootstrap; interval is descriptive at small n."""
    rng = random.Random(73129)
    means = sorted(statistics.median(rng.choices(values, k=len(values))) for _ in range(repetitions))
    return [means[math.floor(.025 * (repetitions - 1))], means[math.ceil(.975 * (repetitions - 1))]]


def paired_stats(pairs, metric):
    deltas = [pair["candidate"][metric] - pair["public"][metric] for pair in pairs]
    nonzero = [d for d in deltas if abs(d) > 1e-12]
    low_count = min(sum(d > 0 for d in nonzero), sum(d < 0 for d in nonzero))
    n = len(nonzero)
    return {
        "public_median": statistics.median(pair["public"][metric] for pair in pairs),
        "candidate_median": statistics.median(pair["candidate"][metric] for pair in pairs),
        "median_paired_delta": statistics.median(deltas),
        "minimum_paired_delta": min(deltas),
        "maximum_paired_delta": max(deltas),
        "bootstrap_95_percent_median_delta": bootstrap_median(deltas),
        "two_sided_sign_test_p": min(1., 2 * sum(math.comb(n, k) for k in range(low_count + 1)) / 2**n),
        "pairs": len(pairs),
        "candidate_higher_pairs": sum(d > 0 for d in nonzero),
        "candidate_lower_pairs": sum(d < 0 for d in nonzero),
        "equal_pairs": len(deltas) - len(nonzero),
        "order_deltas": {
            "-then-".join(order): [d for d, pair in zip(deltas, pairs) if pair["order"] == order]
            for order in (["public", "candidate"], ["candidate", "public"])
        },
    }


def file_sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def isolated_environment(root, count, design):
    # Independently warmed per-variant profile, retaining ordinary caching.
    config = root / "Roaming" / "YouWantDownload"
    config.mkdir(parents=True)
    (root / "Downloads").mkdir()
    (config / "startup-choice-v1").write_text("dismissed\n", encoding="utf-8")
    (config / "interface-design").write_text(design + "\n", encoding="utf-8")
    jobs = []
    for i in range(count):
        name = f"Idle fixture {i:05d}.zip"
        target = root / "Downloads" / name
        jobs.append(dict(id=f"idle-{i}", fileName=name, status="paused",
                         url=f"http://127.0.0.1:1/idle-{i}", directory=str(target.parent),
                         target=str(target), total=16 * 1024**2, downloaded=0,
                         createdAt="2026-01-01T10:00:00Z"))
    statefile = config / "downloads.json"
    statefile.write_text(json.dumps({
        "items": jobs,
        "settings": {"autoPaste": False, "concurrency": 3, "segments": 1,
                     "downloadDirectory": str(root / "Downloads")},
    }), encoding="utf-8")
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("YWD_", "WEBVIEW2_", "WAILS_"))}
    env.update(APPDATA=str(config.parent), LOCALAPPDATA=str(root / "Local"),
               USERPROFILE=str(root), WEBVIEW2_USER_DATA_FOLDER=str(root / "WebView2"))
    return env, statefile


def idle_state(statefile, expected):
    state = json.loads(statefile.read_text(encoding="utf-8-sig"))
    jobs = state.get("items") or []
    if len(jobs) != expected or any(job["status"] != "paused" or (job.get("downloaded") or 0) != 0
                                   or job.get("queueId") or job.get("queueRetryAt") for job in jobs):
        raise InvalidSample("Persisted history changed or includes non-paused records/retries/queues.")


def report_benchmark(args):
    import psutil
    from pywinauto import Desktop
    import winreg

    if platform.system() != "Windows" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("Run only on disposable hosted Windows CI, with desktop access.")
    hashes = {"public": file_sha(args.baseline), "candidate": file_sha(args.candidate)}
    if hashes != {"public": args.baseline_sha256.lower(), "candidate": args.candidate_sha256.lower()}:
        raise RuntimeError(f"Clean executable SHA-256 mismatch: {hashes}")
    args.out.mkdir(parents=True, exist_ok=True)
    desktop = Desktop(backend="uia")
    u32 = ctypes.windll.user32
    u32.GetForegroundWindow.restype = wintypes.HWND
    u32.IsIconic.argtypes = [wintypes.HWND]
    u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, wintypes.UINT]
    u32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]

    class LastInput(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    def last_input():
        info = LastInput(ctypes.sizeof(LastInput), 0)
        if not u32.GetLastInputInfo(ctypes.byref(info)):
            raise InvalidSample("Could not verify session input.")
        return int(info.dwTime)

    def geometry(window):
        rect = wintypes.RECT()
        if not u32.GetClientRect(window.handle, ctypes.byref(rect)):
            raise InvalidSample("GetClientRect unavailable.")
        return [rect.right - rect.left, rect.bottom - rect.top]

    def process_snapshot(proc):
        result = {}
        for process in [proc, *proc.children(recursive=True)]:
            try:
                cpu = process.cpu_times()
                name = process.name()
                memory = process.memory_info()
                identity = f"{process.pid}@{process.create_time():.6f}"
                result[identity] = dict(pid=process.pid, name=name,
                    group="main" if proc.pid == process.pid else
                    "webview2" if "webview2" in name.lower() else "other_descendants",
                    seconds=cpu.user + cpu.system, working_set_bytes=memory.rss,
                    private_bytes=memory.private)
            except psutil.NoSuchProcess:
                # A child was observed but already rotated out: the sample's
                # cumulative CPU delta would be incomplete.
                raise InvalidSample("An application process exited during the snapshot.")
        if not {value["group"] for value in result.values()} >= {"main", "webview2"}:
            raise InvalidSample("Incomplete native process tree.")
        return result

    def wait_ready(proc):
        """Read ordinary accessibility output before—not during—measurement."""
        deadline = time.monotonic() + 40
        last = []
        window_observations = []
        number = rf"{args.dataset:,}|{args.dataset}"
        # v0.6.0 calls the same all-history rows "files" in V2. Retain the
        # exact requested numeric count and still require an actual visible
        # fixture row, nonloading state, and the correct interface below.
        complete = re.compile(rf"^(?:{number}) (?:downloads?|files?)(?:\s*[·•]\s*0 active\b|$)")
        all_count = re.compile(rf"^(?:{number})$")
        filter_count = re.compile(rf"^(?:All|All downloads)\s*(?:{number})$")
        positioned = False
        while time.monotonic() < deadline:
            if not proc.is_running():
                raise InvalidSample("Application exited during startup.")
            windows = [window for window in desktop.windows(title="You Want Download")
                       if window.element_info.process_id == proc.pid and window.is_visible()]
            if len(windows) != 1:
                # Record only process-matched public/candidate benchmark windows.
                # Never weaken the readiness condition or inspect unrelated apps.
                window_observations.append(len(windows))
            if len(windows) == 1:
                window = windows[0]
                if not positioned:
                    work = wintypes.RECT()
                    if not u32.SystemParametersInfoW(0x0030, 0, ctypes.byref(work), 0):
                        raise InvalidSample("Cannot measure the Windows work area.")
                    width = min(1280, work.right - work.left)
                    height = min(760, work.bottom - work.top)
                    if not u32.SetWindowPos(window.handle, None, work.left, work.top, width, height, 0x14):
                        raise InvalidSample("Could not position the native benchmark window.")
                    positioned = True
                    time.sleep(.25)
                try:
                    # Use genuine, exposed UI text. Public and candidate have
                    # slightly different count groupings; normalize only commas.
                    last = [(desc.element_info.automation_id, desc.window_text())
                            for desc in window.descendants() if desc.is_visible()]
                except Exception:
                    time.sleep(.25)
                    continue
                labels = [text for _, text in last]
                summary = next((s for s in labels if complete.match(s)), "")
                count_text = next((s for id_, s in last
                                   if (id_ == "cnt-all" and all_count.match(s)) or filter_count.match(s)), "")
                visible_content = (
                    any("Idle fixture " in s for s in labels) if args.dataset
                    else any(re.search(r"\bno downloads\b", s, re.I) for s in labels)
                )
                hydration_text = any(re.search(r"loading (?:more downloads|download history)|could not load.*history", s, re.I)
                                     for s in labels)
                expected_design_labels = ({"Tasks"} if args.design == "original" else
                    {"Search or paste a link", "Search or paste a link (Ctrl+K)"})
                design_label = next((label.strip() for label in labels if label.strip() in expected_design_labels), "")
                if visible_content and (summary or count_text) and not hydration_text and design_label:
                    return window, dict(visible_summary=summary, ui_a_total=count_text, design_label=design_label)
            time.sleep(.25)
        raise InvalidSample(f"Native full-history count, nonloading state and visible content not verified; non-single-window observations={window_observations[-12:]}; positioned={positioned}; labels={last[:100]}")

    def runtime_version():
        # Process file metadata is Windows-managed; this registry entry
        # records the installed evergreen runtime independent of the app.
        key_path = (r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients"
                    r"\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}")
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
                return winreg.QueryValueEx(key, "pv")[0]
        except OSError:
            return None

    result = {
        "schema": 1, "candidate_commit": args.candidate_commit, "baseline_label": args.baseline_tag,
        "baseline_kind": args.baseline_kind, "public_tag": args.baseline_tag if args.baseline_kind == "public" else None,
        "legacy_metric_key_note": "public denotes the baseline executable in paired samples; it is not a public release when baseline_kind=candidate.",
        "binary_sha256": hashes, "fixture_history_rows": args.dataset, "design": args.design,
        "setup": {
            "runner": os.environ.get("ImageOS"), "runner_image": os.environ.get("ImageVersion"),
            "github_run_id": os.environ.get("GITHUB_RUN_ID"), "os": platform.platform(),
            "psutil_version": psutil.__version__, "python": platform.python_version(),
            "cpu_logical_count": psutil.cpu_count(), "cpu_physical_count": psutil.cpu_count(logical=False),
            "ram_total_bytes": psutil.virtual_memory().total,
            "webview2_registry_version": runtime_version(), "settle_seconds": args.settle_seconds,
            "sample_seconds": args.sample_seconds, "sample_interval_seconds": args.interval_seconds,
            "required_pairs": args.pairs, "extra_attempt_budget": args.extra_attempts,
            "fixture_state": "paused only; no queues or loopback workload",
            "metric_unit": "CPU percentage of one logical core; absolute differences are percentage points",
            "profile": "one independent primed profile and WebView cache per binary, reused for warm sessions",
            "order": "alternate AB and BA, sequential within the same hosted runner",
            "confidence": "descriptive paired bootstrap percentile interval and two-sided exact sign test",
        },
        "limits": [
            "The baseline app's normal launch-time update check is not modified; settling begins only after UI readiness and exceeds the updater manifest timeouts.",
            f"Only {args.design} warm process-tree CPU and memory on this hosted runner; not cold startup, energy, graphics, whole-system usage, or a physical PC.",
            "CPU sampling uses cumulative counters for stable observed process identities. A process entirely between snapshots is unobservable.",
            "Confidence estimates from this workload’s limited paired samples are coarse and do not establish equivalence or causal attribution.",
        ],
        "priming": {}, "priming_attempts": {}, "attempts": [],
    }
    output = args.out / "windows-settled-idle.json"

    def save():
        output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def run(exe, env, statefile, prime=False):
        idle_state(statefile, args.dataset)
        launched = time.perf_counter()
        child = subprocess.Popen([str(exe)], cwd=Path(env["USERPROFILE"]), env=env,
                                 creationflags=subprocess.CREATE_NO_WINDOW,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            proc = psutil.Process(child.pid)
            window, receipt = wait_ready(proc)
            # Same native UIA predicate for both variants. This is measured
            # time until the checker observes hydrated rows, not first-paint time.
            hydrated_uia_ms = (time.perf_counter() - launched) * 1000
            # Foreground consistently BEFORE the dwell; no input is generated once settled.
            window.set_focus()
            client = geometry(window)
            grace = max(6, args.settle_seconds) if not prime else 7
            time.sleep(grace)
            idle_state(statefile, args.dataset)
            if prime:
                return dict(client_px=client, readiness=receipt, usable=True, hydrated_uia_ms=hydrated_uia_ms)
            samples = []
            input_stamp = last_input()
            start = time.monotonic()
            while True:
                when = time.monotonic()
                if last_input() != input_stamp:
                    raise InvalidSample("Input occurred during the settled measurement.")
                if u32.IsIconic(window.handle) or u32.GetForegroundWindow() != window.handle:
                    raise InvalidSample("Native window was minimized or backgrounded during measurement.")
                processes = process_snapshot(proc)
                if samples and processes.keys() != samples[0]["processes"].keys():
                    first = samples[0]["processes"]
                    joined = [f'{processes[k]["name"]}({processes[k]["pid"]})' for k in sorted(processes.keys() - first.keys())]
                    exited = [f'{first[k]["name"]}({first[k]["pid"]})' for k in sorted(first.keys() - processes.keys())]
                    raise InvalidSample(f"Process-tree membership changed after {when-start:.1f}s; joined: {joined}; exited: {exited}.")
                samples.append(dict(monotonic_s=when - start, processes=processes))
                if when - start >= args.sample_seconds:
                    break
                time.sleep(min(args.interval_seconds, args.sample_seconds - (when - start)))
            idle_state(statefile, args.dataset)
            if geometry(window) != client:
                raise InvalidSample("Native client geometry changed during the timed window.")
            elapsed = samples[-1]["monotonic_s"] - samples[0]["monotonic_s"]
            a, b = samples[0]["processes"], samples[-1]["processes"]
            group_cpu = {group: 100 * sum(b[k]["seconds"] - a[k]["seconds"] for k, v in a.items()
                                          if v["group"] == group) / elapsed
                         for group in ("main", "webview2", "other_descendants")}
            if any(value < 0 for value in group_cpu.values()):
                raise InvalidSample("Process CPU counters did not remain monotonic.")
            return dict(
                client_px=client, readiness=receipt, elapsed_seconds=elapsed, samples=samples,
                hydrated_uia_ms=hydrated_uia_ms,
                cpu_pct_one_core=sum(group_cpu.values()), cpu_pct_by_group=group_cpu,
                main_cpu_pct_one_core=group_cpu["main"], webview2_cpu_pct_one_core=group_cpu["webview2"],
                working_set_mib=statistics.median(sum(p["working_set_bytes"] for p in s["processes"].values()) / 1024**2 for s in samples),
                private_mib=statistics.median(sum(p["private_bytes"] for p in s["processes"].values()) / 1024**2 for s in samples),
            )
        finally:
            subprocess.run(["taskkill", "/pid", str(child.pid), "/t", "/f"], capture_output=True, check=False)
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired as exc:
                raise InvalidSample("Could not close the disposable benchmark process.") from exc

    executable = {"public": args.baseline, "candidate": args.candidate}
    pairs = []
    with tempfile.TemporaryDirectory(prefix="ywd-settled-pair-", ignore_cleanup_errors=True) as scratch:
        root = Path(scratch)
        data = {}
        for who, exe in executable.items():
            # Priming itself is not a measurement. A cold UIA launch may fail
            # before any timed comparison (P13 public baseline). Allow one
            # independent clean-profile retry for either binary, and retain
            # every attempt. Do not retry unboundedly, reuse a failed profile,
            # relax readiness, discard a measured pair, or change the timing.
            result["priming_attempts"][who] = []
            for attempt in (1, 2):
                data[who] = isolated_environment(root / f"{who}-prime-{attempt}", args.dataset, args.design)
                try:
                    receipt = run(exe, *data[who], prime=True)
                except (InvalidSample, OSError, psutil.Error) as exc:
                    result["priming_attempts"][who].append({"attempt": attempt, "error": str(exc)})
                    result["priming"][who] = {"error": str(exc)}
                    save()
                    if attempt == 2:
                        result["conclusion"] = "inconclusive: could not independently prime both clean variants"
                        save()
                        raise SystemExit(f'{result["conclusion"]} ({who}): {exc}') from exc
                    continue
                result["priming_attempts"][who].append({"attempt": attempt, **receipt})
                result["priming"][who] = receipt
                save()
                break
        for i in range(args.pairs + args.extra_attempts):
            order = ["public", "candidate"] if len(pairs) % 2 == 0 else ["candidate", "public"]
            pair = dict(attempt=i + 1, order=order)
            result["attempts"].append(pair)
            for who in order:
                try:
                    pair[who] = run(executable[who], *data[who])
                except (InvalidSample, OSError, psutil.Error) as exc:
                    pair[who] = {"error": str(exc)}
                    pair["invalid"] = f"{who}: {exc}"
                    break
            if "invalid" not in pair:
                if pair["public"]["client_px"] != pair["candidate"]["client_px"]:
                    pair["invalid"] = "Native client geometry differed across the pair."
                else:
                    pairs.append(pair)
            print(f"Dataset {args.dataset}, attempt {i + 1} ({order}): {pair.get('invalid', 'valid')}", flush=True)
            save()
            if len(pairs) == args.pairs:
                break
    if pairs:
        result["paired_summary"] = {metric: paired_stats(pairs, metric)
            for metric in ("cpu_pct_one_core", "main_cpu_pct_one_core", "webview2_cpu_pct_one_core",
                           "working_set_mib", "private_mib", "hydrated_uia_ms")}
    result["valid_pairs"] = len(pairs)
    result["conclusion"] = ("sufficient paired observations; interpret the uncertainty before classifying a regression"
                            if len(pairs) == args.pairs else "inconclusive: fewer valid pairs than requested")
    save()
    if len(pairs) != args.pairs:
        raise SystemExit(result["conclusion"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument("--candidate", required=True, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument("--baseline-sha256", default=PUBLIC_SHA)
    parser.add_argument("--baseline-tag", default=PUBLIC_TAG)
    parser.add_argument("--baseline-kind", choices=["public", "candidate"], default="public")
    parser.add_argument("--candidate-commit", required=True)
    parser.add_argument("--candidate-sha256", required=True)
    parser.add_argument("--design", choices=["original", "v2"], default="v2")
    parser.add_argument("--dataset", required=True, type=int, choices=[0, 100, 1000, 5000, 10000])
    parser.add_argument("--pairs", type=int, default=6)
    parser.add_argument("--extra-attempts", type=int, default=2)
    parser.add_argument("--settle-seconds", type=float, default=30)
    parser.add_argument("--sample-seconds", type=float, default=60)
    parser.add_argument("--interval-seconds", type=float, default=2)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", args.candidate_commit) or not re.fullmatch(r"[a-fA-F0-9]{64}", args.candidate_sha256):
        parser.error("Use a full candidate commit SHA and SHA-256 checksum.")
    if not (2 <= args.pairs <= 16 and 0 <= args.extra_attempts <= 4 and args.settle_seconds >= 25
            and args.sample_seconds >= 30 and 1 <= args.interval_seconds <= 5):
        parser.error("Require >=25s settle, >=30s observation, and 2–16 pairs.")
    report_benchmark(args)


if __name__ == "__main__":
    main()
