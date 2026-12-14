#!/usr/bin/env -S uv run --quiet
"""Write analysis/INDEX.md from analysis/index.yaml: one row per analysis folder, the reading order first.

usage: analysis_index.py [--check]

index.yaml holds, per folder: number, title, status (current / superseded by NN / reference / fallback),
directive, the one-line question and the report file. --check writes nothing and exits 1 when INDEX.md is not
what the file gives, or when a folder under analysis/ is missing from index.yaml (tests/test_analysis_index.py).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
ANALYSIS = REPO / "analysis"
YAML = ANALYSIS / "index.yaml"
INDEX = ANALYSIS / "INDEX.md"
STATUSES = ("current", "superseded", "reference", "fallback")
NOT_ANALYSES = {"targets"}          # folders under analysis/ that hold data, not an analysis
_NUM = re.compile(r"^(\d{2})_")


def load(path: Path = YAML) -> dict:
    return yaml.safe_load(path.read_text())


def folders(root: Path = ANALYSIS) -> list[str]:
    return sorted(d.name for d in root.iterdir() if d.is_dir() and d.name not in NOT_ANALYSES and not d.name.startswith((".", "_")))


def problems(data: dict, root: Path = ANALYSIS) -> list[str]:
    errs = []
    rows = data.get("analyses") or []
    names = [r.get("folder") for r in rows]
    for r in rows:
        for k in ("folder", "title", "status", "directive", "question"):
            if not r.get(k):
                errs.append(f"{r.get('folder', '?')}: missing {k}")
        if str(r.get("status", "")).split(" ")[0] not in STATUSES:
            errs.append(f"{r.get('folder')}: status {r.get('status')!r} does not start with one of {', '.join(STATUSES)}")
        if "report" not in r:
            errs.append(f"{r.get('folder')}: missing report (use an empty string when there is none)")
    errs += [f"duplicate row {n}" for n in set(names) if names.count(n) > 1]
    errs += [f"analysis/{f} is not in analysis/index.yaml" for f in folders(root) if f not in names]
    errs += [f"reading_order names {n}, which has no row" for n in data.get("reading_order", []) if n not in names]
    return errs


def _cell(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _report(stem: str) -> str:
    return f"`{stem}.pdf`, `{stem}_ppt.pdf`" if stem else "none"


def render(data: dict) -> str:
    rows = {r["folder"]: r for r in data["analyses"]}
    out = ["# Index of the analyses", "",
           "Generated from [`index.yaml`](index.yaml) by `tools/analysis_index.py`; edit that file, never this one. "
           "`tests/test_analysis_index.py` fails when a folder is missing from the file or this page is out of date.", "",
           "Status: **current** (read and rebuilt), **superseded by NN** (kept because later analyses still read it), "
           "**reference** (an early record, archived), **fallback** (a record of a design that is not the board).",
           "Built reports are gitignored; rebuild one with `./run tools/build_report.py analysis/NN_name`.", "",
           "## Reading order of the current analyses", ""]
    for i, n in enumerate(data["reading_order"], 1):
        r = rows[n]
        out.append(f"{i}. [`{n}`]({n}/README.md): {r['title']}")
    out += ["", "## Every folder", "",
            "| Folder | Title | Status | Directive | Question | Report |", "|---|---|---|---|---|---|"]
    for n in sorted(rows):
        r = rows[n]
        out.append(f"| [`{n}`]({n}/README.md) | {_cell(r['title'])} | {_cell(r['status'])} | {_cell(r['directive'])} | "
                   f"{_cell(r['question'])} | {_report(r['report'])} |")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; fail when index.yaml or INDEX.md is out of date")
    a = ap.parse_args(argv)
    data = load()
    errs = problems(data)
    if errs:
        print("analysis/index.yaml:\n  " + "\n  ".join(errs), file=sys.stderr)
        return 1
    text = render(data)
    if a.check:
        if not INDEX.is_file() or INDEX.read_text() != text:
            print("analysis/INDEX.md is behind analysis/index.yaml: run `./run python3 tools/analysis_index.py`", file=sys.stderr)
            return 1
        print(f"analysis/INDEX.md is current ({len(data['analyses'])} folders)")
        return 0
    INDEX.write_text(text)
    print(f"wrote {INDEX.relative_to(REPO)} ({len(data['analyses'])} folders)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
