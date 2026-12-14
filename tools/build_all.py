#!/usr/bin/env -S uv run --quiet
"""Rebuild every analysis/NN_*/ that has a deck.yaml into reports/.

usage: build_all.py [--targets NAME] [--check] [--out DIR] [--analysis-root DIR]

An analysis whose deck.yaml has `archive: true` is built into <out>/archive/ (build_report.py).
An analysis whose deck.yaml has `fallback: true` (a record of a design that is not the board) is not built here.

Built files (report PDF, deck .pptx and deck PDF NN_name_ppt.pdf) are never committed
(reports/*.pdf and *.pptx are gitignored); run this to recreate them. --check validates every analysis and builds nothing, and lists
any built report older than the last commit of its analysis (from reports/NN_name.build.json; a note, not a failure). Exit 1 if any fails.
Run through ./run so pandoc and LaTeX are available.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_report as br  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
_NAME = re.compile(r"^\d{2}_")


def is_fallback(adir: Path) -> bool:
    """True when deck.yaml has `fallback: true`: a record of a design that is not the board
    (par-20, the AD9238 apply report). build_all.py leaves it out; build_report.py still builds it."""
    data = yaml.safe_load((adir / "deck.yaml").read_text())
    return bool(isinstance(data, dict) and data.get("fallback") is True)


def find_analyses(root: Path) -> list[Path]:
    """analysis/NN_*/ directories that contain a deck.yaml (not `fallback: true`), sorted by name."""
    return sorted(d for d in root.iterdir()
                  if d.is_dir() and _NAME.match(d.name) and (d / "deck.yaml").is_file()
                  and not is_fallback(d))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--targets", default="default", help="target set name (default: default)")
    ap.add_argument("--check", action="store_true", help="validate only, build nothing")
    ap.add_argument("--out", default=str(REPO / "reports"), help="output directory")
    ap.add_argument("--analysis-root", default=str(REPO / "analysis"), help="folder holding NN_* analyses")
    a = ap.parse_args(argv)

    dirs = find_analyses(Path(a.analysis_root))
    if not dirs:
        print(f"error: no analysis/NN_*/ with deck.yaml under {a.analysis_root}", file=sys.stderr)
        return 1
    failed = []
    for d in dirs:
        args = [str(d), "--targets", a.targets, "--out", a.out] + (["--check"] if a.check else [])
        try:
            rc = br.main(args)
        except SystemExit as e:
            rc = 1
            if e.code not in (None, 0, 1):
                print(e.code, file=sys.stderr)
        if rc:
            failed.append(d.name)
    if a.check:
        old = [(d.name, br.stamp_problem(d, br.output_dir(d, Path(a.out)))) for d in dirs]
        old = [(n, why) for n, why in old if why]
        if old:
            print("built reports older than their analysis (a note, not a failure):", file=sys.stderr)
            for n, why in old:
                print(f"  {n}: {why}", file=sys.stderr)
    if failed:
        print(f"failed: {', '.join(failed)}", file=sys.stderr)
        return 1
    print(f"{'checked' if a.check else 'built'} {len(dirs)} analyses: {', '.join(d.name for d in dirs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
