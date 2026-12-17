#!/usr/bin/env python3
"""Thin CLI driver for `analysis/thermal/` (`--check`, `--show`, `--set`): the survey, its pictures and the hand-over."""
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
    ap = argparse.ArgumentParser(description="Run or check analysis/thermal/: survey rows, board pictures and the hand-over.")
    ap.add_argument("--check", action="store_true", help="check committed outputs without writing files")
    ap.add_argument("--show", action="store_true", help="print the rows without writing files")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="what-if netlist override")
    args = ap.parse_args(argv)

    flags: list[str] = []
    if args.check:
        flags.append("--check")
    if args.show:
        flags.append("--show")
    for kv in args.set:
        flags.extend(["--set", kv])
    r = subprocess.run([sys.executable, str(HERE / "survey.py"), *flags], cwd=ROOT)
    if r.returncode != 0:
        return r.returncode
    if not (args.check or args.show or args.set) and (HERE / "freshness.yaml").is_file():
        AK.freshness_record(HERE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
