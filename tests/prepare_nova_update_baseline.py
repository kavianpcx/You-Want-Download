"""Inject the loopback transport in the separate 0.5.38 QA checkout only."""
import argparse
import json
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("baseline", type=Path)
args = parser.parse_args()
here = Path(__file__).resolve().parents[1]
baseline = args.baseline.resolve(strict=True)
if baseline == here or here in baseline.parents and baseline.name != "baseline-v0538":
    raise ValueError("The baseline must be a dedicated v0.5.38 checkout")
if json.loads((baseline / "wails.json").read_text())["info"]["productVersion"] != "0.5.38":
    raise ValueError("The candidate repository must never contain the baseline fixture")
expected = "eb8c3aac401c8ded91a359368723e00c83376916"
actual = subprocess.check_output(["git", "-C", str(baseline), "rev-parse", "HEAD"], text=True).strip()
if actual != expected:
    raise ValueError(f"Unexpected v0.5.38 public tag commit: {actual}")
source = baseline / "internal" / "updater" / "release.go"
text = source.read_text(encoding="utf-8")
for minutes in ("15 * time.Second", "3 * time.Minute"):
    old = "return &http.Client{Timeout: " + minutes + ", CheckRedirect:"
    if text.count(old) != 1:
        raise ValueError("Expected updater client entry point missing: " + minutes)
    text = text.replace(old, "return &http.Client{Transport: isolatedNovaTestTransport(), Timeout: " + minutes + ", CheckRedirect:")
with (source.parent / "nova_fixture_windows.go").open("x", encoding="utf-8") as stub:
    stub.write((here / "tests" / "fixtures" / "nova_update_transport_windows.go.txt").read_text())
source.write_text(text, encoding="utf-8")
