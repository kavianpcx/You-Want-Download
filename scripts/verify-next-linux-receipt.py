"""Record and verify the exact same-run Linux candidate, never rebuild for publishing."""
import hashlib
import json
from pathlib import Path
import re
import sys


def package_record(folder, version, commit, run):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) or not re.fullmatch(r"[0-9a-f]{40}", commit) or not run.isdecimal():
        raise ValueError("Invalid candidate identity")
    name = f"You-Want-Download-{version}-linux-amd64.deb"
    path = folder / name
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 128 << 20:
        raise ValueError("Missing or invalid candidate package")
    # Ubuntu 22.04 packages use Python 3.10; file_digest arrived in 3.11.
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return dict(commit=commit, runId=run, name=name, bytes=path.stat().st_size, sha256=digest.hexdigest())


def run(mode, folder, version, commit, run_id):
    expected = package_record(folder, version, commit, run_id)
    receipt = folder / "ywd-linux-receipt.json"
    if mode == "record":
        if receipt.exists() or receipt.is_symlink():
            raise ValueError("Refusing to overwrite an existing receipt")
        receipt.write_text(json.dumps(expected, sort_keys=True) + "\n", encoding="utf-8")
    elif mode == "verify":
        if receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size > 8192:
            raise ValueError("Missing or invalid Linux build receipt")
        if json.loads(receipt.read_text(encoding="utf-8")) != expected:
            raise ValueError("Linux receipt does not identify this exact candidate artifact")
    else:
        raise ValueError("Invalid receipt operation")


if __name__ == "__main__":
    try:
        mode, folder, *identity = sys.argv[1:]
        run(mode, Path(folder), *identity)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Linux candidate verification failed: {error}") from None
