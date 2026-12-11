"""Generate the desktop updater's static feed from the exact release files."""
import hashlib
import json
from pathlib import Path
import re
import sys

version, destination = sys.argv[1:]
if not re.fullmatch(r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}", version):
    raise SystemExit("Expected a stable version X.Y.Z")
tag = f"v{version}"
folder = Path(destination)
base = "https://github.com/kavianpcx/You-Want-Download/releases/download"
assets = []
for kind in ("x64-Setup.exe", "Portable.exe"):
    name = f"You-Want-Download-{version}-{kind}"
    path = folder / name
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 128 << 20:
        raise SystemExit(f"Missing or invalid package: {name}")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    assets.append({"name": name, "size": path.stat().st_size, "digest": f"sha256:{digest}",
                   "state": "uploaded", "browser_download_url": f"{base}/{tag}/{name}"})
(folder / "update-manifest.json").write_text(json.dumps({"tag_name": tag, "assets": assets}) + "\n",
                                          encoding="utf-8")
