#!/usr/bin/env python3
"""Thin CLI driver for `analysis/rf_chain/` (`--check`, `--show`): survey, hand-over (`publish.py`), figures (`diagrams.py`), freshness record."""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run or check analysis/rf_chain/ (survey.py).")
    ap.add_argument("--check", action="store_true", help="Check committed outputs without writing files")
    ap.add_argument("--show", action="store_true", help="Print the committed survey without writing files")
    args = ap.parse_args(argv)
    flags = [f for f, on in (("--check", args.check), ("--show", args.show)) if on]
    rc = subprocess.run([sys.executable, str(HERE / "survey.py"), *flags], cwd=ROOT).returncode
    if rc or args.show or args.check:
        return rc
    rc = subprocess.run([sys.executable, str(HERE / "publish.py")], cwd=ROOT).returncode
    if rc:
        return rc
    rc = subprocess.run([sys.executable, str(HERE / "diagrams.py")], cwd=ROOT).returncode
    if rc:
        return rc
    AK.freshness_record(HERE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
