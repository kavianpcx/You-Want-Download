"""Inject the isolated native update transport for a *separate* v0.5.38 Portable fixture."""
import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    args = parser.parse_args()
    baseline = args.baseline.resolve(strict=True)
    subprocess.run([sys.executable, str(Path(__file__).with_name("prepare_nova_update_baseline.py")),
                    str(baseline)], check=True)
    stub = baseline / "internal" / "updater" / "nova_fixture_windows.go"
    old = "You-Want-Download-0.5.39-x64-Setup.exe"
    new = "You-Want-Download-0.5.39-Portable.exe"
    payload = stub.read_text(encoding="utf-8")
    if payload.count(old) != 1:
        raise ValueError("Pinned fixture does not have the expected single exact Setup endpoint")
    stub.write_text(payload.replace(old, new), encoding="utf-8")


if __name__ == "__main__":
    main()
