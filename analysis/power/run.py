#!/usr/bin/env python3
"""Thin CLI driver for `analysis/power/` (`--check`, `--show`, `--survey`, `--deep`, `--set`)."""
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


def _deep_scripts() -> list[pathlib.Path]:
    ddir = HERE / "deep"
    if not ddir.is_dir():
        return []
    return sorted(p for p in ddir.glob("*/*.py") if p.name != "__init__.py" and not p.name.startswith("test_"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run or check analysis/power/ breadth, diagrams, and deep-dive models.")
    ap.add_argument("--check", action="store_true", help="Check committed outputs without writing files")
    ap.add_argument("--show", action="store_true", help="Print aligned tables without writing files")
    ap.add_argument("--survey", action="store_true", help="Run breadth survey (+ diagrams) only")
    ap.add_argument("--deep", action="store_true", help="Run deep-dive models only")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="What-if component override")
    args = ap.parse_args(argv)

    run_survey = args.survey or not args.deep
    run_deep = args.deep or not args.survey

    flags: list[str] = []
    if args.check:
        flags.append("--check")
    if args.show:
        flags.append("--show")
    for kv in args.set:
        flags.extend(["--set", kv])

    if run_survey:
        r = subprocess.run([sys.executable, str(HERE / "survey.py"), *flags], cwd=ROOT)
        if r.returncode != 0:
            return r.returncode

    if run_deep:
        for script in _deep_scripts():
            r = subprocess.run([sys.executable, str(script), *flags], cwd=ROOT)
            if r.returncode != 0:
                return r.returncode

    if run_survey and not args.check and not args.show and not args.set and (HERE / "diagrams.py").is_file():
        rd = subprocess.run([sys.executable, str(HERE / "diagrams.py")], cwd=ROOT)
        if rd.returncode != 0:
            return rd.returncode

    if not args.check and not args.show and not args.set and (HERE / "freshness.yaml").is_file():
        AK.freshness_record(HERE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
