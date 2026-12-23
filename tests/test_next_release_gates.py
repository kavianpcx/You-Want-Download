"""Release preparation unit tests; do not call GitHub or publish anything."""
import copy
import importlib.util
import hashlib
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


jobs = load("candidate_jobs", "verify-next-candidate-jobs.py")
linux = load("linux_receipt", "verify-next-linux-receipt.py")
windows = load("windows_receipt", "verify-candidate-receipt.py")


class ReleaseGateTests(unittest.TestCase):
    def test_all_required_jobs_must_be_present_and_successful(self):
        rows = [{"name": name, "status": "completed", "conclusion": "success"}
                for name in sorted(jobs.REQUIRED)]
        data = {"total_count": len(rows), "jobs": rows}
        jobs.verify(data)
        for conclusion in ("skipped", "failure", "cancelled", None):
            bad = copy.deepcopy(data)
            bad["jobs"][0]["conclusion"] = conclusion
            with self.assertRaises(ValueError):
                jobs.verify(bad)
        bad = copy.deepcopy(data)
        bad["jobs"].pop()
        with self.assertRaises(ValueError):
            jobs.verify(bad)
        bad["total_count"] -= 1
        with self.assertRaises(ValueError):
            jobs.verify(bad)
        bad = copy.deepcopy(data)
        bad["jobs"].append(bad["jobs"][0])
        bad["total_count"] += 1
        with self.assertRaises(ValueError):
            jobs.verify(bad)

    def test_patch_requires_new_exact_native_jobs(self):
        patch_jobs = {name.replace("v0.5.39", "v0.6.0") for name in jobs.REQUIRED} | {
            "Exact packaged native UI evidence (mixed-review)",
            "Exact installed Linux candidate — real direct transfer in both interfaces",
        }
        rows = [{"name": name, "status": "completed", "conclusion": "success"} for name in sorted(patch_jobs)]
        data = {"total_count": len(rows), "jobs": rows}
        self.assertEqual(len(rows), 17)
        jobs.verify(data, "0.6.1")
        with self.assertRaises(ValueError):
            jobs.verify(data, "0.6.0")
        for missing in ("Exact packaged native UI evidence (mixed-review)", "Exact installed Linux candidate — real direct transfer in both interfaces"):
            partial = [row for row in rows if row["name"] != missing]
            with self.assertRaises(ValueError):
                jobs.verify({"total_count": len(partial), "jobs": partial}, "0.6.1")
        unexpected = rows + [{"name":"Unexpected","status":"completed","conclusion":"success"}]
        with self.assertRaises(ValueError):
            jobs.verify({"total_count": len(unexpected), "jobs": unexpected}, "0.6.1")

    def test_v3_requires_direct_timing_and_prior_guards(self):
        names = {name.replace("v0.5.39", "v0.6.1") for name in jobs.REQUIRED} | {
            "Exact packaged native UI evidence (mixed-review)",
            "Exact packaged native UI evidence (direct-timing)",
            "Exact packaged native UI evidence (textbox)",
            "Exact packaged native UI evidence (spotify-metadata)",
            "Exact installed Linux candidate — real direct transfer in both interfaces",
        }
        rows = [{"name":name,"status":"completed","conclusion":"success"} for name in sorted(names)]
        self.assertEqual(len(rows),20)
        jobs.verify({"total_count":len(rows),"jobs":rows},"0.6.2")
        for missing in names:
            partial = [row for row in rows if row["name"] != missing]
            with self.assertRaises(ValueError):
                jobs.verify({"total_count":len(partial),"jobs":partial},"0.6.2")

    def test_patch_windows_receipt_requires_actual_version_info(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp)
            digest = hashlib.sha256(b"owned fixture").hexdigest()
            rows = []
            for kind in ("x64-Setup.exe", "Portable.exe", "browser-windows-x64.zip"):
                name = "You-Want-Download-0.6.1-" + kind
                (folder / name).write_bytes(b"owned fixture")
                info = {"productName":"You Want Download","fileDescription":"You Want Download","productVersion":"0.6.1","fileVersion":"0.6.1.0"} if kind.endswith(".exe") else None
                rows.append({"name":name,"bytes":13,"sha256":digest,"versionInfo":info})
            data = {"assets":rows,"commit":"1"*40,"runId":"123"}
            receipt = folder / "nova-windows-receipt.json"
            receipt.write_text(json.dumps(data))
            windows.verify(folder,"0.6.1","1"*40,"123")
            data["assets"][0]["versionInfo"]["productVersion"] = ""
            receipt.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                windows.verify(folder,"0.6.1","1"*40,"123")

    def test_linux_receipt_binds_exact_bytes_commit_and_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = pathlib.Path(tmp)
            package = directory / "You-Want-Download-0.6.0-linux-amd64.deb"
            package.write_bytes(b"synthetic release-gate unit fixture")
            sha, run_id = "1" * 40, "1234"
            linux.run("record", directory, "0.6.0", sha, run_id)
            linux.run("verify", directory, "0.6.0", sha, run_id)
            for identity in (("2" * 40, run_id), (sha, "1235")):
                with self.assertRaises(ValueError):
                    linux.run("verify", directory, "0.6.0", *identity)
            package.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                linux.run("verify", directory, "0.6.0", sha, run_id)
            with self.assertRaises(ValueError):
                linux.run("record", directory, "0.6.0", sha, run_id)


if __name__ == "__main__":
    unittest.main()
