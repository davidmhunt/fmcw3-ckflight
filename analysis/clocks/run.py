#!/usr/bin/env python3
"""Thin CLI driver for `analysis/clocks/` (`--check`, `--show`, `--survey`): survey, hand-over, freshness record."""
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


def _run(script: str, *flags: str) -> int:
    return subprocess.run([sys.executable, str(HERE / script), *flags], cwd=ROOT).returncode


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run or check analysis/clocks/ (survey.py then publish.py).")
    ap.add_argument("--check", action="store_true", help="Check committed outputs without writing files")
    ap.add_argument("--show", action="store_true", help="Print the committed survey without writing files")
    ap.add_argument("--survey", action="store_true", help="Run the survey and the hand-over (the default)")
    args = ap.parse_args(argv)
    flags = [f for f, on in (("--check", args.check), ("--show", args.show)) if on]
    rc = _run("survey.py", *flags)
    if rc or args.show:
        return rc
    rc = _run("publish.py", *flags)
    if rc or args.check:
        return rc
    rc = _run("diagrams.py")
    if rc:
        return rc
    AK.freshness_record(HERE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
