#!/usr/bin/env python3
"""Build a reproducible Firefox AMO input ZIP. This never signs or submits it."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

GECKO_ID = "browser-extension@you-want-download.kavianpcx.github.io"
GECKO_MIN = "140.0"  # Firefox's built-in data transmission consent
# Explicit allowlist prevents unrelated source, keys, or prior outputs from shipping.
FILES = (
    "appicon-128.png", "appicon-16.png", "appicon-32.png", "appicon-48.png",
    "appicon.png", "links.js", "review.css", "review.html", "review.js",
    "selection-button.js", "worker.js",
)


def firefox_manifest(original, update_url=None):
    if original["manifest_version"] != 3 or original["background"].get("service_worker") != "worker.js":
        raise ValueError("review the Gecko transform after changing the shared background")
    manifest = dict(original)
    manifest.pop("key", None)  # Chromium's public key does not identify a Gecko add-on.
    # The scoped experimental Windows Chromium review page is not in the
    # Firefox allowlist or signed-review workflow.
    optional = [permission for permission in manifest.get("optional_permissions", []) if permission not in {"downloads", "webRequest"}]
    if optional:
        manifest["optional_permissions"] = optional
    else:
        manifest.pop("optional_permissions", None)
    manifest.pop("optional_host_permissions", None)
    manifest["background"] = {"scripts": ["worker.js"], "type": "module"}
    manifest["browser_specific_settings"] = {
        "gecko": {
            "id": GECKO_ID,
            "strict_min_version": GECKO_MIN,
            # User-invoked transfers send selected site URLs to the local YWD executable.
            "data_collection_permissions": {"required": ["websiteActivity"]},
        },
    }
    if update_url is not None:
        url = urlsplit(update_url)
        if (re.search(r"[\x00-\x20\x7f\\]", update_url) or url.scheme != "https"
                or not url.hostname or url.username is not None or url.password is not None
                or url.fragment):
            raise ValueError("update feed must be a plain HTTPS URL")
        manifest["browser_specific_settings"]["gecko"]["update_url"] = update_url
    return manifest


def build(source, destination, update_url=None):
    original = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    manifest = firefox_manifest(original, update_url)
    version = manifest["version"]
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}", version):
        raise ValueError("unexpected extension version")
    references = (set(manifest["icons"].values()) |
                  set(manifest["action"]["default_icon"].values()) |
                  {script for rule in manifest["content_scripts"] for script in rule["js"]})
    if not references <= set(FILES):
        raise ValueError("manifest references files missing from allowlist")
    entries = {name: (source / name).read_bytes() for name in FILES}
    entries["manifest.json"] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()
    destination.mkdir(parents=True, exist_ok=True)
    package = destination / f"You-Want-Download-{version}-Firefox-UNSIGNED.zip"
    with ZipFile(package, "w", compression=ZIP_DEFLATED, compresslevel=9) as output:
        for name, payload in sorted(entries.items()):
            info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            output.writestr(info, payload, compress_type=ZIP_DEFLATED, compresslevel=9)
    return package


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path,
                        default=Path(__file__).resolve().parents[1] / "browser-extension")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--update-url", help="approved project-controlled HTTPS feed; no default")
    args = parser.parse_args()
    print(build(args.source, args.output, args.update_url))
