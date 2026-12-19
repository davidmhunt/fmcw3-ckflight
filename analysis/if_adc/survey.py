#!/usr/bin/env python3
"""Breadth assembler for `analysis/if_adc/` (`brd-05`: IFA-01 to IFA-09).

Runs the pure models under `models/`, hands their results to `views.py` and writes `sim/survey.json`, the file `coverage.yaml` reads.
No physics here and no hand-typed result. LTspice results are read from the cache `sim/ltspice/` (never run here: LTspice runs in the
`fmcw3-sim` image, `./run --sim-batch python3 analysis/if_adc/sim/<script>.py --run`).

    ./run uv run python analysis/if_adc/survey.py             # write sim/survey.json
    ./run uv run python analysis/if_adc/survey.py --check     # recompute in memory, compare, write nothing
    ./run uv run python analysis/if_adc/survey.py --show      # print the committed survey, write nothing
    ./run uv run python analysis/if_adc/survey.py --coverage  # rewrite coverage.yaml from views.META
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
from analysis.if_adc import inputs as IN  # noqa: E402
from analysis.if_adc import views  # noqa: E402

SURVEY_JSON = HERE / "sim" / "survey.json"


def analyses() -> dict[str, Any]:
    from analysis.if_adc.models import if_network
    return {"if_network": if_network.analyse()}


def compute() -> dict[str, Any]:
    a = analyses()
    rows, _ = views.build_rows(a)
    return {"domain": "if_adc", "stage": "breadth", "schematic_hash": NL.schematic_hash(),
            "headline_case": "vented typical case (25 C ambient), 40 MHz ADC clock, as-built decimator (firmware cb7f097); parts beyond their sheet's range read at its edge and flagged",
            "consumed_handovers": ["power", "thermal", "clocks", "rf_chain"], "summary": views.build_summary(rows), "rows": rows}


def render(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, default=float) + "\n"


def _show(data: dict[str, Any]) -> None:
    s = data["summary"]
    print(f"=== if_adc breadth survey ({data['headline_case']}; {s['total_rows']} rows, {s['flagged_rows']} flagged) ===")
    for rid, r in data["rows"].items():
        lim = "-" if r["limit"] is None else f"{r['limit_type']} {r['limit']}"
        print(f"  {rid:24s} typ={r['typ']!s:>10.10} worst={r['worst']!s:>10.10} {r['unit']:6s} lim={lim:>12s} {r['status']:22s} {r['finding']:4s} {r['method']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="if_adc breadth survey.")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="what-if netlist override (R29=12k); print the rows, write nothing")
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
        print("coverage.yaml is written once the rows of every evaluation exist (step 11)")
        return 0
    text = render(compute())
    if args.check:
        if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
            print("[if_adc/survey] sim/survey.json is missing or differs from the live recomputation; re-run survey.py", file=sys.stderr)
            return 1
        print("[if_adc/survey] check OK")
        return 0
    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
        SURVEY_JSON.write_text(text)
    d = json.loads(text)
    print(f"wrote {SURVEY_JSON.relative_to(ROOT)} ({d['summary']['total_rows']} rows, {d['summary']['flagged_rows']} flagged)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
