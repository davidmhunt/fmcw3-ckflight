#!/usr/bin/env python3
"""Thin CLI driver for `analysis/bringup/` (`--check`, `--show`): survey, cards (`gen_cards.py`), figures (`diagrams.py`), freshness record (publishes no hand-over)."""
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
    ap = argparse.ArgumentParser(description="Run or check analysis/bringup/ (survey.py).")
    ap.add_argument("--check", action="store_true", help="Check committed outputs without writing files")
    ap.add_argument("--show", action="store_true", help="Print the committed survey without writing files")
    args = ap.parse_args(argv)
    flags = [f for f, on in (("--check", args.check), ("--show", args.show)) if on]
    rc = subprocess.run([sys.executable, str(HERE / "survey.py"), *flags], cwd=ROOT).returncode
    if args.check and not rc:
        rc = subprocess.run([sys.executable, str(HERE / "gen_cards.py"), "--check"], cwd=ROOT).returncode   # cards.yaml is current and no coverage row is on no card
    if rc or args.show or args.check:
        return rc
    for script in ("gen_cards.py", "diagrams.py"):
        if (HERE / script).is_file():
            rc = subprocess.run([sys.executable, str(HERE / script)], cwd=ROOT).returncode
            if rc:
                return rc
    AK.freshness_record(HERE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
