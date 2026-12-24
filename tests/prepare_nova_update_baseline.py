"""Inject loopback transport in a separate pinned public baseline checkout only."""
import argparse
import json
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("baseline", type=Path)
parser.add_argument("--version", choices=("0.5.38", "0.5.39", "0.6.0", "0.6.1", "0.6.2", "0.6.3"), default="0.5.38")
parser.add_argument("--portable-too", action="store_true", help="For a joint isolated Setup/Portable test, permit the pinned Portable route too.")
args = parser.parse_args()
here = Path(__file__).resolve().parents[1]
baseline = args.baseline.resolve(strict=True)
versions = {
    "0.6.3": ("baseline-v0603", "7636a0962eae8b156ea5f71afe007d487644e412", "0.6.4"),
    "0.5.38": ("baseline-v0538", "eb8c3aac401c8ded91a359368723e00c83376916", "0.5.39"),
    "0.5.39": ("baseline-v0539", "422fd2a076e204f836ab6eabafbd08e0b33a446c", "0.6.0"),
    "0.6.0": ("baseline-v0600", "0e85d5968081468ac5999aeb90ee93e4a2c08cba", "0.6.1"),
    "0.6.1": ("baseline-v0601", "b5ea2cac20e5731a88029c86d476680851a58bc3", "0.6.2"),
    "0.6.2": ("baseline-v0602", "3eaf8967d0d3d2784e953257373af91c6c6c97d9", "0.6.3"),
}
folder, expected, candidate = versions[args.version]
if baseline == here or baseline.name != folder:
    raise ValueError(f"The baseline must be a dedicated {args.version} checkout named {folder}")
if json.loads((baseline / "wails.json").read_text())["info"]["productVersion"] != args.version:
    raise ValueError("The candidate repository must never contain the baseline fixture")
actual = subprocess.check_output(["git", "-C", str(baseline), "rev-parse", "HEAD"], text=True).strip()
if actual != expected:
    raise ValueError(f"Unexpected {args.version} public tag commit: {actual}")
source = baseline / "internal" / "updater" / "release.go"
text = source.read_text(encoding="utf-8")
for minutes in ("15 * time.Second", "3 * time.Minute"):
    old = "return &http.Client{Timeout: " + minutes + ", CheckRedirect:"
    if text.count(old) != 1:
        raise ValueError("Expected updater client entry point missing: " + minutes)
    text = text.replace(old, "return &http.Client{Transport: isolatedNovaTestTransport(), Timeout: " + minutes + ", CheckRedirect:")
fixture = (here / "tests" / "fixtures" / "nova_update_transport_windows.go.txt").read_text()
# Keep the fixture narrowly restricted to exact candidate manifest and Setup
# routes, while preserving all stock redirect and SHA-256 verification code.
fixture = fixture.replace('v0.5.39', 'v'+candidate).replace('You-Want-Download-0.5.39-x64-Setup.exe', 'You-Want-Download-'+candidate+'-x64-Setup.exe').replace('v0.5.38', 'v'+args.version)
if args.portable_too:
    # The same exact baseline fixture can exercise both updater modes, but
    # only these two exact candidate routes are allowed. Each localhost feed
    # independently returns one manifest/asset; the actual updater still
    # selects the package based on the executable's mode.
    setup = f'req.URL.String() != releaseURL+"/download/v{candidate}/You-Want-Download-{candidate}-x64-Setup.exe"'
    portable = f'req.URL.String() != releaseURL+"/download/v{candidate}/You-Want-Download-{candidate}-Portable.exe"'
    if fixture.count(setup) != 1:
        raise ValueError("Pinned fixture does not contain one exact Setup route")
    fixture = fixture.replace(setup, setup + " &&\n\t\t" + portable)
with (source.parent / "nova_fixture_windows.go").open("x", encoding="utf-8") as stub:
    stub.write(fixture)
source.write_text(text, encoding="utf-8")
