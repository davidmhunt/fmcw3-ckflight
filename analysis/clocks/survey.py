#!/usr/bin/env python3
"""Breadth assembler for `analysis/clocks/` (`brd-08`: CLK-01 to CLK-09).

Runs the pure models under `models/`, hands their rows to `views.py` and writes `sim/survey.json`, the file `coverage.yaml` reads.
No physics here and no hand-typed result. The hand-over `analysis/_shared/handover/clocks.yaml` is written by `publish.py`
(`run.py` runs both).

    ./run uv run python analysis/clocks/survey.py            # write sim/survey.json
    ./run uv run python analysis/clocks/survey.py --check    # recompute in memory, compare, write nothing (about a minute)
    ./run uv run python analysis/clocks/survey.py --show     # print the committed survey, write nothing
    ./run uv run python analysis/clocks/survey.py --set R4=1k  # what-if on the netlist, writes nothing
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import whatif  # noqa: E402

from analysis._shared import netlist as NL  # noqa: E402
from analysis.clocks import views  # noqa: E402
from analysis.clocks.models import chirp, loop, phase_noise, pll_spurs, reference, registers, tree  # noqa: E402

SURVEY_JSON = HERE / "sim" / "survey.json"


def compute() -> dict[str, Any]:
    a = {"registers": registers.analyse(), "loop": loop.analyse(), "chirp": chirp.analyse(), "phase_noise": phase_noise.analyse(),
         "pll_spurs": pll_spurs.analyse(), "tree": tree.analyse(), "reference": reference.analyse()}
    rows, _ = views.build_rows(a)
    return {"domain": "clocks", "stage": "breadth", "schematic_hash": NL.schematic_hash(), "headline_case": "40 MHz PFD as built (main); 20 MHz special",
            "consumed_handovers": ["power"], "summary": views.build_summary(rows), "rows": rows}


def render(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, sort_keys=False) + "\n"


def _show(data: dict[str, Any]) -> None:
    s = data["summary"]
    print(f"=== Clocks breadth survey ({data['headline_case']}; {s['total_rows']} rows, {s['flagged_rows']} flagged) ===")
    for rid, r in data["rows"].items():
        lim = "-" if r["limit"] is None else f"{r['limit_type']} {r['limit']}"
        print(f"  {rid:22s} typ={r['typ']!s:>10} worst={r['worst']!s:>10} {r['unit']:8s} lim={lim:>14s} {r['status']:22s} {r['finding']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Clocks breadth survey (CLK-01 to CLK-09).")
    ap.add_argument("--check", action="store_true", help="recompute in memory and compare with the committed file; write nothing")
    ap.add_argument("--show", action="store_true", help="print the committed survey; write nothing")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="what-if netlist override (R4=1k); print the rows, write nothing")
    args = ap.parse_args(argv)
    if args.set:
        prev = os.environ.get(whatif.ENV)
        try:
            os.environ[whatif.ENV] = whatif.env_for(HERE, whatif.sets_from(args.set), direct=True)[whatif.ENV]
            NL.read.cache_clear()
            _show(compute())
        finally:
            if prev is None:
                os.environ.pop(whatif.ENV, None)
            else:
                os.environ[whatif.ENV] = prev
            NL.read.cache_clear()
        return 0
    if args.show:
        if not SURVEY_JSON.is_file():
            print(f"[clocks/survey] missing {SURVEY_JSON.relative_to(ROOT)}", file=sys.stderr)
            return 1
        _show(json.loads(SURVEY_JSON.read_text()))
        return 0
    text = render(compute())
    if args.check:
        if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
            print(f"[clocks/survey] {SURVEY_JSON.relative_to(ROOT)} is missing or differs from the live recomputation; re-run survey.py", file=sys.stderr)
            return 1
        print("[clocks/survey] check OK")
        return 0
    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
        SURVEY_JSON.write_text(text)
    d = json.loads(text)
    print(f"wrote {SURVEY_JSON.relative_to(ROOT)} ({d['summary']['total_rows']} rows, {d['summary']['flagged_rows']} flagged)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
