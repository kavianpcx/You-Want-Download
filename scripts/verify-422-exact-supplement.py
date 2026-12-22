"""One exact v0.5.39 package run + a separately completed same-byte acceptance.

This is NOT a generic failed-run override: every identity, job, failed step,
receipt and candidate artifact is fixed. Other versions retain the original
successful-run gate. Both run identities and the original binary checksums are pinned.
"""
import hashlib
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

REPOSITORY = "kavianpcx/You-Want-Download"
CANDIDATE = "422fd2a076e204f836ab6eabafbd08e0b33a446c"
ORIGINAL_RUN = "50962562459"
SUPPLEMENTAL_RUN = "50965998276"
SUPPLEMENTAL_SHA = "138fc10afb71a6377dda426598267eda8826c175"
ORIGINAL_BRANCH = "feat/ywd-v0539-preview"
SUPPLEMENTAL_BRANCH = "qa/ywd-v0539-exact-browser-ownership"
SUPPLEMENTAL_PATH = ".github/workflows/nova-exact-browser-ownership.yml"
FAILED_STEP = "Verify explicit published-artifact consent and same-browser observation"
WINDOWS_JOB = "Build Windows release assets"
WINDOWS_JOB_ID = 157330903193
SKIPPED_JOBS = {"nova-stress-and-performance / mixed-desktop", "Publish tested Windows and Linux release"}
SKIP_FRAMEWORK = {"Post Run actions/setup-python@v5", "Post Run actions/setup-node@v4", "Post Run actions/setup-go@v5"}
REQUIRED = {
    "Test Go downloader and interactive menus (Linux)": {
        "Verify downloader, byte integrity, routing, race safety, folder settings",
        "Go format check", "JavaScript syntax check",
        "Exercise menus, clipboard prefill, settings tabs, queue controls, and shortcuts",
        "Measure first-click browser and desktop payload ownership",
    },
    "Test downloader on Windows": {"Run downloader tests", "Verify global Resume only releases eligible paused downloads"},
    "Build Debian/Ubuntu Linux release asset": {"Build Linux application", "Package Debian/Ubuntu amd64 release", "Run actions/upload-artifact@v4"},
    "nova-installer-qa / installed-upgrade": {
        "Record exact candidate artifact provenance", "Build isolated v0.5.38 updater fixture",
        "Verify the exact published installer, then upgrade via the native UI and updater helper",
    },
    "nova-installer-qa / portable-upgrade": {
        "Build transport-only v0.5.38 Portable update fixture",
        "Verify genuine Portable and perform isolated native in-place upgrade",
    },
    "nova-installer-qa / interactive-lifecycle": {"Install, roll back a real sharing violation, upgrade, and uninstall"},
}
for distribution in ("installed", "portable"):
    for interface in ("original", "v2"):
        REQUIRED[f"nova-installer-qa / add-url ({distribution}, {interface})"] = {
            "Check genuine Add URL selections and intake against a local file server"
        }
for profile in ("range", "limited-4", "non-range"):
    REQUIRED[f"nova-stress-and-performance / connection-matrix ({profile})"] = {
        "Run paired Range, throttled or non-Range comparison"
    }
for dataset in (100, 1000, 5000, 10000):
    for interface in ("original", "v2"):
        REQUIRED[f"nova-stress-and-performance / paired-settled-idle ({dataset}, {interface})"] = {
            "Measure paired idle CPU and memory without a WebView debug endpoint"
        }

# The original exact failed job's full step-name sequence; post-action skips
# are framework hooks, not tests. Every other recorded step must remain green.
WINDOWS_STEPS = [
    "Set up job", "Run actions/checkout@v4", "Run actions/setup-go@v5",
    "Run actions/setup-node@v4", "Install Wails CLI",
    "Build native-frame Windows executable",
    "Windows app startup / custom chrome and resize smoke check (when GUI session is available)",
    "Build NSIS installer and portable executable", "Bundle optional browser integration",
    "Record exact Windows package sizes, signatures and hashes",
    "Run actions/upload-artifact@v4",
    "Upgrade verified v0.5.5 Windows setup and verify portable parity",
    "Run actions/setup-python@v5",
    "Verify and package the unsigned Firefox review artifact",
    "Run actions/upload-artifact@v4",
    "Verify the optional desktop shortcut interactively",
    "Test opt-in Windows sign-in and restore behavior",
    "Provision isolated Chrome for native extension acceptance",
    "Test Add URL with the installed Windows app and local downloads",
    "Run actions/upload-artifact@v4", "Prepare exact portable for native QA",
    "Check genuine browser management pages and packaged setup",
    "Record actual native transfer through a network stall and recovery",
    "Test bundle-based native handshake and 200-link review while minimized",
    "Measure exact-ID pause and cancellation in an isolated Chromium fixture",
    FAILED_STEP,
    "Record actual Chromium request attribution without taking ownership",
    "Observe a held Chromium prefix and resume the same browser item",
    "Measure cooperative Chromium prefix and isolated Go suffix",
    "Verify native cleanup consent, locked files and retained data",
    "Verify genuine scheduled transfer starts and stops in both interfaces",
    "Drag and save the native queue timeline in both interfaces",
    "Record natural startup from the exact packaged app",
    "Capture the exact native responsive app, themes and RTL",
    "Capture actual Appearance and Network in both interfaces and all six themes",
    "Run actions/upload-artifact@v4", "Post Run actions/setup-python@v5",
    "Post Run actions/setup-node@v4", "Post Run actions/setup-go@v5",
    "Post Run actions/checkout@v4", "Complete job",
]
SUPPLEMENTAL = {
    "exact-windows-ownership": {
        "Verify the original CI workflow and exact source pin",
        "Verify unchanged distribution and stage the genuine browser bundle",
        "Test actual one-click ownership in installed Google Chrome and record the real workflow",
        "Independently verify result, fixture cleanup, screenshot and recording hashes",
        "Run actions/upload-artifact@v4",
    },
    "exact-published-artifact-consent": {
        "Verify original failed-step run and unchanged source",
        "Verify packaged bytes, stage clean native executable and pin original Chrome for Testing",
        "Make a diagnostic-only wrapper from exact tracked acceptance source",
        "Verify explicit published-artifact consent and same-browser observation on the exact candidate",
        "Independently verify true refusal, approval, same browser bytes, no desktop download and exact receipt",
        "Run actions/upload-artifact@v4",
    },
}
PORTABLE = "8e74a8e3fab269840e1a7bfe0159b793130fd3313853b0ae9e5d2cf22951b9a4"
BROWSER = "2e567318b9a3d3e888e0f0867d8851d1e8a262b8729b71e0c9ecd0c308f7631f"
HELPER = "c223e9928b228fdaa43ca31cb54b437cda49691a38cde591f160be59b625dd87"
SETUP = "471e10b0802f193129cc9480e9d2187d43f89123c7512bbc5c38586dd59b5e40"
LINUX = "78541662a5f8d23837843c3ebde84de1bb62b5f72c4a781fa6ef8185c32115bd"
FILES = {
    "You-Want-Download-0.5.39-Portable.exe": PORTABLE,
    "You-Want-Download-0.5.39-browser-windows-x64.zip": BROWSER,
    "You-Want-Download-0.5.39-x64-Setup.exe": SETUP,
    "You-Want-Download-0.5.39-linux-amd64.deb": LINUX,
}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def json_read(path):
    need(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size < 4_000_000,
         f"Missing/invalid JSON: {path.name}")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size > 0,
         f"Missing/invalid evidence file: {path.name}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def supplement_id(candidate, run):
    need((candidate, run) == (CANDIDATE, ORIGINAL_RUN), "No exception for this candidate or original run")
    need(re.fullmatch(r"[1-9][0-9]{0,19}", SUPPLEMENTAL_RUN)
         and SUPPLEMENTAL_RUN != ORIGINAL_RUN
         and re.fullmatch(r"[0-9a-f]{40}", SUPPLEMENTAL_SHA),
         "Specific reviewed supplementary run and source commit are not pinned")
    return SUPPLEMENTAL_RUN


def run_identity(data, run, sha, branch, path, conclusion):
    need(str(data["id"]) == run and data["head_sha"] == sha
         and data["head_branch"] == branch and data["head_repository"]["full_name"] == REPOSITORY
         and data["repository"]["full_name"] == REPOSITORY and data["event"] == "push"
         and data["path"] == path and data["status"] == "completed"
         and data["run_attempt"] == 1 and data["conclusion"] == conclusion,
         f"Wrong or incomplete Actions run identity: {run}")


def map_jobs(data, expected, run):
    jobs = data["jobs"]
    need(data["total_count"] == len(jobs) == len(expected), f"Wrong job count in run {run}")
    need({j["name"] for j in jobs} == expected, f"Required job set mismatch: {run}")
    need(all(str(j["run_id"]) == run and j["status"] == "completed" for j in jobs),
         f"Nonfinal or wrong-run job in {run}")
    return {j["name"]: j for j in jobs}


def green_job(job, required_steps):
    need(job["conclusion"] == "success", f"Required job not green: {job['name']}")
    steps = job["steps"]
    need(required_steps <= {s["name"] for s in steps}, f"Missing test step: {job['name']}")
    need(all(s["status"] == "completed" and s["conclusion"] == "success" for s in steps),
         f"Failure or skipped step in {job['name']}")


def verify_metadata(original, original_jobs, supplemental, supplemental_jobs):
    sid = supplement_id(CANDIDATE, ORIGINAL_RUN)
    run_identity(original, ORIGINAL_RUN, CANDIDATE, ORIGINAL_BRANCH, ".github/workflows/release.yml", "failure")
    expected = set(REQUIRED) | SKIPPED_JOBS | {WINDOWS_JOB}
    jobs = map_jobs(original_jobs, expected, ORIGINAL_RUN)
    for name, steps in REQUIRED.items():
        green_job(jobs[name], steps)
    for name in SKIPPED_JOBS:
        need(jobs[name]["conclusion"] == "skipped", f"Unexpected optional job status: {name}")
    windows = jobs[WINDOWS_JOB]
    need(windows["id"] == WINDOWS_JOB_ID and windows["conclusion"] == "failure",
         "Not the original exact failed Windows job")
    need([s["name"] for s in windows["steps"]] == WINDOWS_STEPS,
         "Wrong original Windows step sequence")
    for step in windows["steps"]:
        target = ("failure" if step["name"] == FAILED_STEP else
                  "skipped" if step["name"] in SKIP_FRAMEWORK else "success")
        need(step["status"] == "completed" and step["conclusion"] == target,
             f"Unexpected original Windows result: {step['name']}")
    run_identity(supplemental, sid, SUPPLEMENTAL_SHA, SUPPLEMENTAL_BRANCH,
                 SUPPLEMENTAL_PATH, "success")
    jobs = map_jobs(supplemental_jobs, set(SUPPLEMENTAL), sid)
    for name, required_steps in SUPPLEMENTAL.items():
        green_job(jobs[name], required_steps)


def same_bytes_receipt(receipt):
    need(receipt["candidate_commit"] == CANDIDATE and receipt["portable_sha256"] == PORTABLE
         and receipt["browser_zip_sha256"] == BROWSER and receipt["helper_sha256"] == HELPER
         and str(receipt["original_run"]) == ORIGINAL_RUN
         and str(receipt["supplemental_run"]) == supplement_id(CANDIDATE, ORIGINAL_RUN)
         and str(receipt["run_attempt"]) == "1" and receipt["acceptance_verified"] is True,
         "Wrong exact supplemental receipt identity, result or package bytes")


def verify_receipts(release, stock, consent, license_path):
    for name, expected in FILES.items():
        need(digest(release / name) == expected, f"Wrong independently pinned release bytes: {name}")
    with ZipFile(release / "You-Want-Download-0.5.39-browser-windows-x64.zip") as archive:
        matches = [n for n in archive.namelist() if n == "ywd-browser-host.exe"]
        need(len(matches) == 1 and hashlib.sha256(archive.read(matches[0])).hexdigest() == HELPER,
             "Wrong browser bundle helper bytes")
    receipt = json_read(consent / "exact-candidate-receipt.json")
    same_bytes_receipt(receipt)
    need(receipt["original_failed_step"] == FAILED_STEP
         and receipt["chrome_for_testing_version"] == "159.0.8154.59"
         and receipt["chrome_archive_sha256"] == "111c3b64dde36b711af2b676d7a36ed224f7de9cce7f59690b272e5809b7716d",
         "Consent retry was not the independently pinned Chromium fixture")
    scope_path = consent / "scope.json"
    need(digest(scope_path) == receipt["consent_scope_sha256"], "Consent scope receipt hash mismatch")
    need(receipt["screenshot"]["file"] == "desktop-approval.png"
         and digest(consent / "desktop-approval.png") == receipt["screenshot"]["sha256"],
         "Consent screenshot hash mismatch")
    scope = json_read(scope_path)
    need(scope["commit"] == CANDIDATE and scope["exact_exe_sha256"] == PORTABLE
         and scope["native_helper_sha256"] == HELPER
         and all(scope[key] is True for key in (
             "app_prepared_exact_embedded_bundle", "app_registered_native_helper",
             "optional_download_permission", "native_refusal_no_offer",
             "genuine_desktop_confirmation", "matched_original_browser_item",
         ))
         and scope["original_browser_sha256"] == digest(license_path)
         and scope["original_browser_bytes"] == license_path.stat().st_size
         and type(scope["desktop_downloads"]) is int and scope["desktop_downloads"] == 0
         and scope["scope"] == "browser observation only; no cancellation or desktop transfer"
         and not list(consent.glob("*failure*.json")), "Consent test did not verify the exact item and scope")
    receipt = json_read(stock / "exact-candidate-receipt.json")
    same_bytes_receipt(receipt)
    report_path = stock / "run-notes.json"
    need(digest(report_path) == receipt["ownership_report_sha256"], "Stock browser scope receipt hash mismatch")
    report = json_read(report_path)
    manifest_path = stock / "CAPTURE-MANIFEST.json"
    need(digest(manifest_path) == receipt["screenshot_manifest_sha256"], "Stock screenshot manifest hash mismatch")
    manifest = json_read(manifest_path)
    expected_checks = {
        "exact-v2-isolated-profile", "registered-unverified-standalone-host-echo",
        "stock-chrome-documented-developer-install",
        "eligible-one-click-one-native-job-and-no-browser-payload",
        "opaque-query-stays-browser-owned-with-no-desktop-job",
        "stock-chrome-native-process-attribution",
    }
    need(report["commit"] == manifest["candidate_commit"] == CANDIDATE
         and report["exe_sha256"] == manifest["portable_sha256"] == PORTABLE
         and report["native_helper_sha256"] == HELPER
         and report["extension_source_commit"] == CANDIDATE and not report["failures"]
         and set(report["checks"]) == expected_checks
         and all(x == "pass" for x in report["checks"].values())
         and all(report[key] is True for key in (
             "stock_context_close_returned", "driver_cleanup_complete", "fixture_cleanup_complete",
         )), "Stock browser scope or cleanup did not pass")
    observed = report["ownership_observed"]
    need(type(observed["desktop_jobs"]) is int and observed["desktop_jobs"] == 1
         and observed["browser_download_events"] == ["browser.zip"]
         and set(observed["bytes"]) == {"browser /browser.zip", "desktop /eligible.zip"}
         and observed["bytes"]["browser /browser.zip"] == 10485760
         and 10485760 <= observed["bytes"]["desktop /eligible.zip"] <= 10485761
         and observed["sha256"] == "aecf3c2ab8aca74852bca07b54136cecb3fdafdc35540068ed952c0b89538e0d",
         "Stock ownership/fallback data or byte accounting did not pass")
    entries = [e for e in manifest["screenshots"] if e["file"] == "ownership-real-native-review.png"]
    need(len(entries) == 1 and digest(stock / entries[0]["file"]) == entries[0]["file_sha256"], "Stock screenshot hash mismatch")
    video = stock / "stock-chrome-one-click-and-fallback.mp4"
    need(video.name in report["recordings"] and video.stat().st_size >= 4096
         and digest(video) == report["stock_recording_sha256"] == receipt["recording_sha256"],
         "Stock recording hash mismatch")


if __name__ == "__main__":
    try:
        command, *args = sys.argv[1:]
        if command == "supplemental-run" and len(args) == 2:
            print(supplement_id(*args))
        elif command == "metadata" and len(args) == 4:
            verify_metadata(*(json_read(Path(p)) for p in args))
            print("Original exact run and independently green same-byte supplement verified.")
        elif command == "receipts" and len(args) == 4:
            verify_receipts(*(Path(p) for p in args))
            print("Both exact candidate native acceptance receipts and distributed bytes verified.")
        else:
            raise ValueError("Invalid verifier invocation")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Exact supplementary verification failed: {error}") from None
