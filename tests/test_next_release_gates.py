"""Release preparation unit tests; do not call GitHub or publish anything."""
import copy
import importlib.util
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
