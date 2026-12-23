"""Require every named v0.6.0 acceptance job to finish successfully (not skipped)."""
import json
from pathlib import Path
import sys

REQUIRED = {
    "Focused UI and product logic regressions",
    "Build exact isolated Windows UI review candidate",
    "Build Debian/Ubuntu Linux release asset",
    "Exact candidate installer, rollback, v0.5.39 upgrade, protected cleanup",
    "Actual v0.5.39 in-app update, partial resume and stock silent removal",
    *{f"Exact packaged native UI evidence ({lane})" for lane in (
        "next", "themes", "queue", "progress", "browser-import",
        "browser-management", "resize", "media-jobs")},
    *{f"Native paired settled idle — {interface} (10k)" for interface in ("original", "v2")},
}


def verify(data, version="0.6.0"):
    required = REQUIRED
    if version == "0.6.1":
        required = {name.replace("v0.5.39", "v0.6.0") for name in REQUIRED} | {
            "Exact packaged native UI evidence (mixed-review)",
            "Exact installed Linux candidate — real direct transfer in both interfaces",
        }
    elif version == "0.6.2":
        required = {name.replace("v0.5.39", "v0.6.1") for name in REQUIRED} | {
            "Exact packaged native UI evidence (mixed-review)",
            "Exact packaged native UI evidence (direct-timing)",
            "Exact packaged native UI evidence (textbox)",
            "Exact packaged native UI evidence (spotify-metadata)",
            "Exact installed Linux candidate — real direct transfer in both interfaces",
        }
    elif version != "0.6.0":
        raise ValueError("Unsupported strict acceptance version")
    jobs = data["jobs"]
    if data["total_count"] != len(jobs):
        raise ValueError("Incomplete acceptance job list")
    names = [entry["name"] for entry in jobs]
    if len(set(names)) != len(names):
        raise ValueError("Ambiguous duplicate jobs in acceptance run")
    missing = required - set(names)
    if version in ("0.6.1", "0.6.2") and set(names) - required:
        raise ValueError("Unexpected jobs in exact patch acceptance run: " + ", ".join(sorted(set(names) - required)))
    if missing:
        raise ValueError("Missing required acceptance jobs: " + ", ".join(sorted(missing)))
    failed = [entry["name"] for entry in jobs if entry["status"] != "completed" or entry["conclusion"] != "success"]
    if failed:
        raise ValueError("Acceptance jobs not successful: " + ", ".join(sorted(failed)))


if __name__ == "__main__":
    try:
        verify(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), sys.argv[2] if len(sys.argv)>2 else "0.6.0")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Candidate acceptance verification failed: {error}") from None
