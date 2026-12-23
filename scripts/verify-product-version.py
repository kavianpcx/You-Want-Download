"""Reject mismatched public product version and resource template before packaging."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def verify(expected):
    if not re.fullmatch(r"\d+\.\d+\.\d+", expected):
        raise ValueError(f"Invalid product version: {expected!r}")
    def read(name):
        return (ROOT / name).read_text(encoding="utf-8-sig")
    info = json.loads(read("wails.json"))["info"]
    versions = {
        "Wails": info["productVersion"],
        "frontend": json.loads(read("frontend/package.json"))["version"],
        "browser extension": json.loads(read("browser-extension/manifest.json"))["version"],
        "Go application": re.search(r'^var Version = "(\d+\.\d+\.\d+)"$', read("app.go"), re.M)[1],
        "HTML startup badge": re.search(r'id="app-version">v(\d+\.\d+\.\d+)<', read("frontend/dist/index.html"))[1],
    }
    if set(versions.values()) != {expected}:
        raise ValueError(f"Inconsistent product version metadata: {versions!r}")
    # Model Wails' Go template substitutions independently of the packaging
    # command. The actual Windows version resource is also queried in CI.
    raw = read("build/windows/info.json")
    for key, value in info.items():
        raw = raw.replace("{{.Info." + key[0].upper() + key[1:] + "}}", value)
    resource = json.loads(raw)
    if resource["fixed"] != {"file_version": expected + ".0", "product_version": expected + ".0"}:
        raise ValueError("Fixed PE versions do not match product version")
    strings = resource["info"]["0409"]
    if any(strings[key] != expected for key in ("FileVersion", "ProductVersion")):
        raise ValueError("Missing or inconsistent Windows version strings")
    if any(strings[key] != "You Want Download" for key in ("ProductName", "FileDescription")):
        raise ValueError("Incorrect public Windows product name")
    print("Product version and resource configuration verified:", expected)


if __name__ == "__main__":
    verify(sys.argv[1])
