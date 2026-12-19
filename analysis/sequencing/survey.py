#!/usr/bin/env python3
"""Breadth assembler for `analysis/sequencing/` (`brd-03`: SEQ-01 to SEQ-07).

Runs the pure models under `models/`, hands their results to `views.py` and writes `sim/survey.json`, the file `coverage.yaml` reads.
No physics here and no hand-typed result. ngspice results are read from the cache `sim/tran/` (the decks run in the tools image).

    ./run uv run python analysis/sequencing/survey.py             # write sim/survey.json
    ./run uv run python analysis/sequencing/survey.py --check     # recompute in memory, compare, write nothing
    ./run uv run python analysis/sequencing/survey.py --show      # print the committed survey, write nothing
    ./run uv run python analysis/sequencing/survey.py --coverage  # rewrite coverage.yaml from views.META
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import whatif  # noqa: E402

from analysis._shared import netlist as NL  # noqa: E402
from analysis.sequencing import inputs as IN  # noqa: E402
from analysis.sequencing import views  # noqa: E402

SURVEY_JSON = HERE / "sim" / "survey.json"


def analyses() -> dict[str, Any]:
    out: dict[str, Any] = {}
    try:
        from analysis.sequencing.models import powerup
        out["powerup"] = powerup.analyse()
    except ImportError:
        pass
    try:
        from analysis.sequencing.models import removal
        out["removal"] = removal.analyse()
    except ImportError:
        pass
    try:
        from analysis.sequencing.models import cross_rail
        out["cross_rail"] = cross_rail.analyse()
    except ImportError:
        pass
    try:
        from analysis.sequencing.models import supervisors
        out["supervisors"] = supervisors.analyse()
    except ImportError:
        pass
    try:
        from analysis.sequencing.models import dip
        out["dip"] = dip.analyse()
    except ImportError:
        pass
    try:
        from analysis.sequencing.models import usb_backpower
        out["usb_backpower"] = usb_backpower.analyse()
    except ImportError:
        pass
    return out


def subject() -> tuple[list[str], list[str]]:
    """The parts and nets of the domain from the netlist: every regulator, supervisor, the resistors and capacitors on their ADJ, FB, EN and PG pins, and the rails and control nets."""
    n = NL.read()
    parts = set(IN.REGS) | set(IN.SUPERVISORS)
    nets = set(IN.rail_nets().values())
    for ref in list(IN.REGS) + list(IN.SUPERVISORS):
        for pin, net in n.byref[ref].items():
            if net == "GND" or net.startswith("unconnected") or net.endswith(("-SW)", "-CB)")):
                continue
            nets.add(net)
            if net.startswith("Net-("):
                parts.update(r for r, _ in n.nets[net] if r[0] in "RC")
    from analysis.sequencing.models import cross_rail as CR
    for g in IN.cross_rail_nets():
        nets.update(g["nets"])
        parts.update(p.split(".")[0] for p in g["pins"])
    for c in CR.CHECKS:
        nets.update(c["nets"])
        parts.update(c["parts"])
    from analysis.sequencing.models import usb_backpower as UB
    up = UB.paths()
    nets.update(up["nets"])
    parts.update(up["series"] + ["J1", "U33", "R80", "R81"])
    key = lambda s: (s[0], int("".join(c for c in s if c.isdigit()) or 0))  # noqa: E731
    return sorted(parts, key=key), sorted(nets)


def excluded() -> dict[str, Any]:
    """Parts and nets of the subject with no row of their own: the parts only for the nets they touch, the cross-rail groups that `models/cross_rail.py` classifies (same rail, USB, RF, detector) with the class's reason."""
    from analysis.sequencing.models import cross_rail as CR
    nets = []
    for cls, why in CR.CLASS_REASON.items():
        ns = sorted({n for g in CR.groups() if g.get("class") == cls for n in g["nets"]})
        if ns:
            nets.append(("(" + "|".join(re.escape(n) for n in ns) + ")", why))
    return {"parts": views.EXCLUDED["parts"], "nets": views.EXCLUDED["nets"] + nets}


def compute() -> dict[str, Any]:
    a = analyses()
    rows, _ = views.build_rows(a)
    return {"domain": "sequencing", "stage": "breadth", "schematic_hash": NL.schematic_hash(),
            "headline_case": "typical case: typical parts at 12.0 V and a 1 ms plug-in; the worst corner and the slow plug-in are stated in each row",
            "consumed_handovers": ["power", "thermal", "supply_noise"], "summary": views.build_summary(rows),
            "detail": {k: v["summary"] for k, v in a.items() if isinstance(v, dict) and "summary" in v}, "states": a.get("states", {}).get("states", []), "rows": rows}


def render(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, default=float) + "\n"


def _show(data: dict[str, Any]) -> None:
    s = data["summary"]
    print(f"=== sequencing breadth survey ({data['headline_case']}; {s['total_rows']} rows, {s['flagged_rows']} flagged) ===")
    for rid, r in data["rows"].items():
        lim = "-" if r["limit"] is None else f"{r['limit_type']} {r['limit']}"
        print(f"  {rid:24s} typ={r['typ']!s:>10.10} worst={r['worst']!s:>10.10} {r['unit']:6s} lim={lim:>12s} {r['status']:22s} {r['finding']:4s} {r['method']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="sequencing breadth survey.")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--coverage", action="store_true", help="rewrite coverage.yaml from views")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="what-if netlist override (R45=60k); print the rows, write nothing (a deck that changes needs its ngspice run first)")
    args = ap.parse_args(argv)
    if args.set:
        prev = os.environ.get(whatif.ENV)
        try:
            os.environ[whatif.ENV] = whatif.env_for(HERE, whatif.sets_from(args.set), direct=True)[whatif.ENV]
            NL.read.cache_clear()
            IN._nl.cache_clear()
            _show(compute())
        finally:
            if prev is None:
                os.environ.pop(whatif.ENV, None)
            else:
                os.environ[whatif.ENV] = prev
            NL.read.cache_clear()
            IN._nl.cache_clear()
        return 0
    if args.show:
        _show(json.loads(SURVEY_JSON.read_text()))
        return 0
    if args.coverage:
        _, meta = views.build_rows(analyses())
        parts, nets = subject()
        (HERE / "coverage.yaml").write_text(views.coverage_yaml(meta, parts, nets, excluded(), mode="normal"))
        print("wrote coverage.yaml")
        return 0
    text = render(compute())
    if args.check:
        if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
            print("[sequencing/survey] sim/survey.json is missing or differs from the live recomputation; re-run survey.py", file=sys.stderr)
            return 1
        print("[sequencing/survey] check OK")
        return 0
    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
        SURVEY_JSON.write_text(text)
    d = json.loads(text)
    print(f"wrote {SURVEY_JSON.relative_to(ROOT)} ({d['summary']['total_rows']} rows, {d['summary']['flagged_rows']} flagged)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
