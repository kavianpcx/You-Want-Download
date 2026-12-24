"""Match same-run Windows artifacts to the candidate build receipt before publication."""
import hashlib
import json
from pathlib import Path
import re
import sys


def verify(folder, version, commit, run):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) or not re.fullmatch(r"[0-9a-f]{40}", commit) or not run.isdecimal():
        raise ValueError("Invalid candidate identity")
    receipt = folder / "nova-windows-receipt.json"
    if receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size > 8192:
        raise ValueError("Missing or invalid Windows build receipt")
    data = json.loads(receipt.read_text(encoding="utf-8-sig"))
    if data["commit"] != commit or str(data["runId"]) != run:
        raise ValueError("Receipt does not identify this exact candidate run")
    expected = {f"You-Want-Download-{version}-{kind}" for kind in
                ("x64-Setup.exe", "Portable.exe", "browser-windows-x64.zip")}
    names = [entry["name"] for entry in data["assets"]]
    if set(names) != expected or len(names) != len(expected):
        raise ValueError("Receipt package list does not match the candidate version")
    for entry in data["assets"]:
        if version in ("0.6.1", "0.6.2", "0.6.3", "0.6.4") and entry["name"].endswith(".exe"):
            info = entry.get("versionInfo") or {}
            allowed = {version, version + ".0"}
            if (info.get("productName") != "You Want Download" or
                not str(info.get("fileDescription", "")).startswith("You Want Download") or
                info.get("productVersion") not in allowed or info.get("fileVersion") not in allowed):
                raise ValueError("Missing or mismatched Windows version metadata receipt: " + entry["name"])
        file = folder / entry["name"]
        if file.is_symlink() or not file.is_file() or not 0 < file.stat().st_size == entry["bytes"]:
            raise ValueError(f"Wrong artifact size or type: {file.name}")
        with file.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != entry["sha256"]:
                raise ValueError(f"Wrong artifact checksum: {file.name}")


if __name__ == "__main__":
    folder, *identity = sys.argv[1:]
    try:
        verify(Path(folder), *identity)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Candidate verification failed: {error}") from None
