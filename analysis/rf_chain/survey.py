#!/usr/bin/env python3
"""Breadth assembler for `analysis/rf_chain/` (`brd-04`: RFC-01 to RFC-12).

Runs the pure models under `models/`, hands their results to `views.py` and writes `sim/survey.json`, the file `coverage.yaml` reads.
No physics here and no hand-typed result. The Z1 coupler EM results are read from the cache `sim/em/` (never run here).

    ./run uv run python analysis/rf_chain/survey.py             # write sim/survey.json
    ./run uv run python analysis/rf_chain/survey.py --check     # recompute in memory, compare, write nothing
    ./run uv run python analysis/rf_chain/survey.py --show      # print the committed survey, write nothing
    ./run uv run python analysis/rf_chain/survey.py --coverage  # rewrite coverage.yaml from views.META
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
from analysis.rf_chain import inputs as IN  # noqa: E402
from analysis.rf_chain import views  # noqa: E402
from analysis.rf_chain.models import bias, cascade, harmonics, levels, ports, receive, stability  # noqa: E402

SURVEY_JSON = HERE / "sim" / "survey.json"
BIAS_PARTS = ["R302", "FB4", "R304", "C305", "R18", "C306", "C307", "R305", "R49", "R50"]


def analyses() -> dict[str, Any]:
    c, r = cascade.analyse(), receive.analyse()
    return {"cascade": c, "bias": bias.analyse(), "receive": r, "levels": levels.analyse(c, r), "ports": ports.analyse(), "stability": stability.analyse(), "harmonics": harmonics.analyse(c)}


def compute() -> dict[str, Any]:
    a = analyses()
    rows, _ = views.build_rows(a)
    k = a["cascade"]
    return {"domain": "rf_chain", "stage": "breadth", "schematic_hash": NL.schematic_hash(), "headline_case": "typical vented case, 5.8 GHz; thermal beyond-range handled by edge reading",
            "consumed_handovers": ["power", "layout", "thermal"], "em": k["em"], "lo": k["lo"], "summary": views.build_summary(rows), "rows": rows}


def render(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, default=float) + "\n"


def _show(data: dict[str, Any]) -> None:
    s = data["summary"]
    print(f"=== rf_chain breadth survey ({data['headline_case']}; {s['total_rows']} rows, {s['flagged_rows']} flagged; EM {data['em']}) ===")
    for rid, r in data["rows"].items():
        lim = "-" if r["limit"] is None else f"{r['limit_type']} {r['limit']}"
        print(f"  {rid:22s} typ={r['typ']!s:>10.10} worst={r['worst']!s:>10.10} {r['unit']:4s} lim={lim:>12s} {r['status']:20s} {r['finding']:4s} {r['method']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="rf_chain breadth survey.")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="what-if netlist override (R302=47); print the rows, write nothing")
    ap.add_argument("--coverage", action="store_true", help="rewrite coverage.yaml from views")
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
        _show(json.loads(SURVEY_JSON.read_text()))
        return 0
    if args.coverage:
        a = analyses()
        _, meta = views.build_rows(a)
        nets = IN.rf_nets()
        text = views.coverage_yaml(meta, list(nets["parts"]) + BIAS_PARTS, list(nets["nets"]), em_cached=a["cascade"]["lo"] is not None)
        (HERE / "coverage.yaml").write_text(text)
        print("wrote coverage.yaml")
        return 0
    text = render(compute())
    if args.check:
        if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
            print("[rf_chain/survey] sim/survey.json is missing or differs from the live recomputation; re-run survey.py", file=sys.stderr)
            return 1
        print("[rf_chain/survey] check OK")
        return 0
    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
        SURVEY_JSON.write_text(text)
    d = json.loads(text)
    print(f"wrote {SURVEY_JSON.relative_to(ROOT)} ({d['summary']['total_rows']} rows, {d['summary']['flagged_rows']} flagged)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
