"""Owner-evidence lane: exercise and capture only the exact clean Windows portable."""

import argparse
from pathlib import Path

from windows_design_v2_qa import main

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--native-helper', type=Path, help='Exact source native messaging helper for Chromium QA')
    args = parser.parse_args()
    main(exe_path=args.exe, out_path=args.out, clean=True, helper_path=args.native_helper)
