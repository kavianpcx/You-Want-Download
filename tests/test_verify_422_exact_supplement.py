"""Negative-path checks for the single exact-run alternate gate (no publishing)."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

spec = importlib.util.spec_from_file_location(
    "gate", Path(__file__).resolve().parents[1] / "scripts" / "verify-422-exact-supplement.py"
)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def run(run_id, sha, branch, path, conclusion):
    return dict(id=int(run_id), head_sha=sha, head_branch=branch,
                head_repository={"full_name": gate.REPOSITORY},
                repository={"full_name": gate.REPOSITORY}, event="push",
                path=path, status="completed", run_attempt=1, conclusion=conclusion)


def step(name, conclusion="success"):
    return dict(name=name, status="completed", conclusion=conclusion)


def job(name, run_id, steps, result="success", id=1):
    return dict(id=id, name=name, run_id=int(run_id), steps=steps,
                status="completed", conclusion=result)


def metadata():
    original = run(gate.ORIGINAL_RUN, gate.CANDIDATE, gate.ORIGINAL_BRANCH,
                   ".github/workflows/release.yml", "failure")
    supplemental = run(gate.SUPPLEMENTAL_RUN, gate.SUPPLEMENTAL_SHA,
                       gate.SUPPLEMENTAL_BRANCH, gate.SUPPLEMENTAL_PATH, "success")
    ojobs = [job(n, gate.ORIGINAL_RUN, [step(s) for s in steps])
             for n, steps in gate.REQUIRED.items()]
    ojobs.extend(job(n, gate.ORIGINAL_RUN, [], "skipped") for n in gate.SKIPPED_JOBS)
    ojobs.append(job(gate.WINDOWS_JOB, gate.ORIGINAL_RUN, [
        step(n, "failure" if n == gate.FAILED_STEP else "skipped" if n in gate.SKIP_FRAMEWORK else "success")
        for n in gate.WINDOWS_STEPS
    ], "failure", gate.WINDOWS_JOB_ID))
    sjobs = [job(n, gate.SUPPLEMENTAL_RUN, [step(s) for s in steps]) for n, steps in gate.SUPPLEMENTAL.items()]
    return [original, {"total_count": len(ojobs), "jobs": ojobs},
            supplemental, {"total_count": len(sjobs), "jobs": sjobs}]


def write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


class MetadataTests(unittest.TestCase):
    def test_positive_and_exact_job_count(self):
        args = metadata()
        self.assertEqual(args[1]["total_count"], 24)
        gate.verify_metadata(*args)

    def test_fail_closed_variants(self):
        def first_required(args): return args[1]["jobs"][0]
        def windows(args): return args[1]["jobs"][-1]
        variants = {
            "wrong original run": lambda x: x[0].update(id=10),
            "wrong candidate": lambda x: x[0].update(head_sha="0"*40),
            "wrong original repository": lambda x: x[0]["head_repository"].update(full_name="wrong/repo"),
            "rerun or rebuild": lambda x: x[0].update(run_attempt=2),
            "uncompleted original run": lambda x: x[0].update(status="in_progress"),
            "another failed job": lambda x: first_required(x).update(conclusion="failure"),
            "skipped required job": lambda x: first_required(x).update(conclusion="skipped"),
            "skipped required step": lambda x: first_required(x)["steps"][0].update(conclusion="skipped"),
            "missing required step": lambda x: first_required(x)["steps"].pop(),
            "wrong job count": lambda x: x[1]["jobs"].pop(0),
            "renamed job": lambda x: first_required(x).update(name="Unexpected test"),
            "wrong Windows job id": lambda x: windows(x).update(id=42),
            "extra Windows failure": lambda x: windows(x)["steps"][0].update(conclusion="failure"),
            "skip another Windows test": lambda x: windows(x)["steps"][3].update(conclusion="skipped"),
            "wrong original failed step": lambda x: windows(x)["steps"][25].update(name="Different test"),
            "wrong supplemental SHA": lambda x: x[2].update(head_sha="0"*40),
            "wrong supplemental run": lambda x: x[2].update(id=11),
            "wrong supplemental workflow": lambda x: x[2].update(path=".github/workflows/other.yml"),
            "wrong supplemental branch": lambda x: x[2].update(head_branch="different"),
            "failed supplemental run": lambda x: x[2].update(conclusion="failure"),
            "supplemental skipped job": lambda x: x[3]["jobs"][0].update(conclusion="skipped"),
            "supplemental omitted consent job": lambda x: x[3]["jobs"].pop(),
            "supplemental skipped test": lambda x: x[3]["jobs"][0]["steps"][0].update(conclusion="skipped"),
        }
        for name, mutate in variants.items():
            with self.subTest(name=name):
                args = metadata()
                mutate(args)
                with self.assertRaises(ValueError):
                    gate.verify_metadata(*args)

    def test_no_general_failed_run_override(self):
        with self.assertRaises(ValueError):
            gate.supplement_id("0"*40, gate.ORIGINAL_RUN)
        with self.assertRaises(ValueError):
            gate.supplement_id(gate.CANDIDATE, "1")
        with patch.object(gate, "SUPPLEMENTAL_SHA", "PIN_REQUIRED"):
            with self.assertRaises(ValueError):
                gate.supplement_id(gate.CANDIDATE, gate.ORIGINAL_RUN)


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.release = self.root / "release"
        self.stock = self.root / "stock"
        self.consent = self.root / "consent"
        for folder in (self.release, self.stock, self.consent):
            folder.mkdir()
        self.license = self.root / "LICENSE"
        self.license.write_bytes(b"fixture license")
        helper = b"fixture helper"
        import hashlib
        for name in gate.FILES:
            if name.endswith(".zip"):
                with ZipFile(self.release / name, "w") as z:
                    z.writestr("ywd-browser-host.exe", helper)
            else:
                (self.release / name).write_bytes(name.encode())
        files = {name: gate.digest(self.release / name) for name in gate.FILES}
        self.patcher = patch.multiple(gate,
            FILES=files, PORTABLE=files["You-Want-Download-0.5.39-Portable.exe"],
            BROWSER=files["You-Want-Download-0.5.39-browser-windows-x64.zip"],
            HELPER=hashlib.sha256(helper).hexdigest())
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        self.args = (self.release, self.stock, self.consent, self.license)
        self.common = dict(candidate_commit=gate.CANDIDATE, portable_sha256=gate.PORTABLE,
                           browser_zip_sha256=gate.BROWSER, helper_sha256=gate.HELPER,
                           original_run=gate.ORIGINAL_RUN, supplemental_run=gate.SUPPLEMENTAL_RUN,
                           run_attempt="1", acceptance_verified=True)
        self.consent_scope = dict(
            commit=gate.CANDIDATE, exact_exe_sha256=gate.PORTABLE, native_helper_sha256=gate.HELPER,
            app_prepared_exact_embedded_bundle=True, app_registered_native_helper=True,
            optional_download_permission=True, native_refusal_no_offer=True,
            genuine_desktop_confirmation=True, matched_original_browser_item=True,
            original_browser_bytes=self.license.stat().st_size,
            original_browser_sha256=gate.digest(self.license), desktop_downloads=0,
            scope="browser observation only; no cancellation or desktop transfer",
        )
        (self.consent / "desktop-approval.png").write_bytes(b"fixture PNG")
        (self.stock / "ownership-real-native-review.png").write_bytes(b"fixture PNG")
        (self.stock / "stock-chrome-one-click-and-fallback.mp4").write_bytes(b"x"*4096)
        self.stock_report = dict(
            commit=gate.CANDIDATE, exe_sha256=gate.PORTABLE, native_helper_sha256=gate.HELPER,
            extension_source_commit=gate.CANDIDATE, failures=[], stock_context_close_returned=True,
            driver_cleanup_complete=True, fixture_cleanup_complete=True,
            checks={k:"pass" for k in (
                "exact-v2-isolated-profile","registered-unverified-standalone-host-echo",
                "stock-chrome-documented-developer-install",
                "eligible-one-click-one-native-job-and-no-browser-payload",
                "opaque-query-stays-browser-owned-with-no-desktop-job",
                "stock-chrome-native-process-attribution")},
            ownership_observed={"desktop_jobs":1,"browser_download_events":["browser.zip"],
                "bytes":{"browser /browser.zip":10485760,"desktop /eligible.zip":10485761},
                "sha256":"aecf3c2ab8aca74852bca07b54136cecb3fdafdc35540068ed952c0b89538e0d"},
            recordings=["stock-chrome-one-click-and-fallback.mp4"],
            stock_recording_sha256=gate.digest(self.stock / "stock-chrome-one-click-and-fallback.mp4"),
        )
        write_json(self.stock/"CAPTURE-MANIFEST.json",dict(candidate_commit=gate.CANDIDATE,
            portable_sha256=gate.PORTABLE,screenshots=[{"file":"ownership-real-native-review.png",
                "file_sha256":gate.digest(self.stock/"ownership-real-native-review.png")}]))
        self.rewrite()

    def rewrite(self):
        write_json(self.consent/"scope.json", self.consent_scope)
        write_json(self.consent/"exact-candidate-receipt.json", dict(self.common,
            original_failed_step=gate.FAILED_STEP, chrome_for_testing_version="159.0.8154.59",
            chrome_archive_sha256="111c3b64dde36b711af2b676d7a36ed224f7de9cce7f59690b272e5809b7716d",
            consent_scope_sha256=gate.digest(self.consent/"scope.json"),
            screenshot={"file":"desktop-approval.png","sha256":gate.digest(self.consent/"desktop-approval.png"),"image_px":[1,1]}))
        write_json(self.stock/"run-notes.json", self.stock_report)
        write_json(self.stock/"exact-candidate-receipt.json", dict(self.common,
            ownership_report_sha256=gate.digest(self.stock/"run-notes.json"),
            screenshot_manifest_sha256=gate.digest(self.stock/"CAPTURE-MANIFEST.json"),
            recording_sha256=gate.digest(self.stock/"stock-chrome-one-click-and-fallback.mp4")))

    def verify(self): gate.verify_receipts(*self.args)

    def test_positive(self): self.verify()

    def test_wrong_candidate_release_byte(self):
        (self.release / "You-Want-Download-0.5.39-linux-amd64.deb").write_bytes(b"tampered")
        with self.assertRaises(ValueError): self.verify()

    def test_wrong_original_run_even_with_valid_receipt_digest(self):
        self.common["original_run"]="99"; self.rewrite()
        with self.assertRaises(ValueError): self.verify()

    def test_wrong_supplemental_run(self):
        self.common["supplemental_run"]="99"; self.rewrite()
        with self.assertRaises(ValueError): self.verify()

    def test_wrong_helper(self):
        self.common["helper_sha256"]="0"*64; self.rewrite()
        with self.assertRaises(ValueError): self.verify()

    def test_tampered_report(self):
        (self.stock / "run-notes.json").write_bytes(b"tampered")
        with self.assertRaises(ValueError): self.verify()

    def test_tampered_recording(self):
        (self.stock / "stock-chrome-one-click-and-fallback.mp4").write_bytes(b"a"*4096)
        with self.assertRaises(ValueError): self.verify()

    def test_missing_consent(self):
        self.consent_scope["genuine_desktop_confirmation"]=False; self.rewrite()
        with self.assertRaises(ValueError): self.verify()

    def test_wrong_browser_item(self):
        self.consent_scope["matched_original_browser_item"]=False; self.rewrite()
        with self.assertRaises(ValueError): self.verify()

    def test_ownership_double_transfer_even_if_receipted(self):
        self.stock_report["ownership_observed"]["desktop_jobs"]=2; self.rewrite()
        with self.assertRaises(ValueError): self.verify()

    def test_stock_fallback_wrong_body_even_if_receipted(self):
        self.stock_report["ownership_observed"]["bytes"]["browser /browser.zip"]=10000000
        self.rewrite()
        with self.assertRaises(ValueError): self.verify()

    def test_stock_cleanup_failed(self):
        self.stock_report["fixture_cleanup_complete"]=False; self.rewrite()
        with self.assertRaises(ValueError): self.verify()

    def test_stock_missing_receipt(self):
        (self.stock/"exact-candidate-receipt.json").unlink()
        with self.assertRaises(ValueError): self.verify()


if __name__ == "__main__":
    unittest.main()
