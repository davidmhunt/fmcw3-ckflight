#!/usr/bin/env python3
"""The breadth survey of `analysis/layout/`: the numbers behind every row of `coverage.yaml`.

Reads this domain's models (`models/*.py`, the stored EM runs in `sim/em/`), assembles the numbers each coverage row
reads (`views.py`), lets `tools/coverage.py` judge them (status, margin, flag) so `sim/survey.json` and the cards agree,
draws the board pictures (`diagrams.py`) and writes the hand-over `analysis/_shared/handover/layout.yaml` through
`publish.py`. The board file is opened read-only.

Usage:
  ./run uv run python analysis/layout/survey.py                  # write sim/survey.json, build/fig/*.png, handover/layout.yaml
  ./run uv run python analysis/layout/survey.py --check          # recompute in memory and compare; writes nothing
  ./run uv run python analysis/layout/survey.py --show           # print the rows; writes nothing
  ./run uv run python analysis/layout/survey.py --set U17=...    # what-if on the netlist, writes nothing
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import shutil
import sys
import tempfile

import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import coverage as COV  # noqa: E402
import handover as HO  # noqa: E402
import whatif  # noqa: E402

from analysis._shared import netlist as NL  # noqa: E402
from analysis.layout import publish, views as V  # noqa: E402
from analysis.layout.models import decoupling, extract as EX, geometry, inductance, lines, pads, placement, rules  # noqa: E402
from analysis.layout.sim import rf_via, sma_launch  # noqa: E402

SURVEY_JSON = HERE / "sim" / "survey.json"


def gather() -> dict:
    """Every model result the rows and the pictures read (each model caches its own run)."""
    board = EX.read_board()
    checks = EX.compare(board, NL.read())
    launches, _ = publish._structs(sma_launch, "sma_launch")
    vias, _ = publish._structs(rf_via, "rf_via")
    return {
        "board": board, "checks": checks, "no_geometry": EX.no_geometry(checks), "no_geometry_affects": publish.NO_GEOMETRY_USERS,
        "lines": lines.analyse(), "inductance": inductance.analyse(), "geometry": geometry.analyse(),
        "placement": placement.analyse(), "decoupling": decoupling.analyse(), "pads": pads.analyse(), "rules": rules.analyse(),
        "launches": launches, "vias": vias,
    }


def build_rows(m: dict) -> dict[str, dict]:
    rows: dict[str, dict] = {"geom_parts": V.geometry_row(m["checks"], m["no_geometry"])}
    rows.update(V.rf_rows(m["lines"]))
    rows["rf_stackup"] = V.stackup_row(m["lines"])
    rows.update(V.em_rows(m["launches"], m["vias"]))
    rows["v12_inductance"] = V.v12_row(m["inductance"])
    rows.update(V.rules_rows(m["rules"]))
    rows.update(V.dec_rows(m["decoupling"]))
    rows.update(V.pad_rows(m["pads"]))
    rows.update(V.switch_rows(m["placement"]))
    rows.update(V.rx_rows(m["geometry"]))
    return rows


def judge(rows: dict[str, dict]) -> tuple[dict[str, dict], COV.Survey]:
    """Let tools/coverage.py judge the numbers (so survey.json and the cards cannot disagree) in a scratch folder."""
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        (t / "sim").mkdir()
        (t / "sim" / "survey.json").write_text(json.dumps({"rows": rows}))
        shutil.copy(HERE / "coverage.yaml", t / "coverage.yaml")
        (t / "survey.py").write_text("")
        sv = COV.evaluate(t)
    out: dict[str, dict] = {}
    for row in sv.rows:
        rs = row.spec
        d: dict = {"status": row.status, "unit": rs.get("unit", ""), "answers": list(rs.get("answers") or []),
                   "method": rs.get("method"), "needs_depth": bool(row.flagged), "flags": list(row.flags)}
        if row.margin is not None:
            d["margin"] = round(row.margin, 6)
        if row.margin_rel is not None:
            d["margin_rel_pct"] = round(row.margin_rel, 3)
        if row.uncertainty is not None:
            d["uncertainty"] = row.uncertainty.value
        lim = rs.get("limit") or {}
        if lim:
            d["limit_role"] = lim.get("role", "limit")
        if rs.get("finding"):
            d["finding"] = rs["finding"]
        out[row.id] = d
    return out, sv


def compute() -> dict:
    m = gather()
    rows = build_rows(m)
    judged, sv = judge(rows)
    missing = sorted(set(judged) - set(rows))
    extra = sorted(set(rows) - set(judged))
    if missing:
        raise RuntimeError(f"coverage rows with no numbers in survey.json: {missing}")
    if extra:
        raise RuntimeError(f"numbers with no coverage row: {extra}")
    for k, d in judged.items():
        rows[k] = {"id": k, **rows[k], **d}
    status = {k: v["status"] for k, v in judged.items()}
    counts: dict[str, int] = {}
    for s in status.values():
        counts[s] = counts.get(s, 0) + 1
    data = {
        "domain": "layout", "stage": "breadth", "board_file": "kicad/fmcw3.kicad_pcb", "validity": publish.VALIDITY,
        "summary": {"total_rows": len(rows), "flagged_rows": sum(1 for v in rows.values() if v["needs_depth"]),
                    "by_status": dict(sorted(counts.items())), "coverage_errors": list(sv.errors), "coverage_warnings": list(sv.warnings)},
        "rows": rows,
        "tables": V.build_tables(m, rows, status),
    }
    return {"data": data, "models": m}


def _print_show(data: dict) -> None:
    s = data["summary"]
    print(f"=== layout breadth survey: {s['total_rows']} rows, {s['flagged_rows']} flagged; {s['by_status']} ===")
    for k, v in data["rows"].items():
        nums = {a: v[a] for a in ("typ", "typ_ohm", "worst", "worst_ohm", "typ_db", "typ_nh") if a in v}
        print(f"{k:24s} {v['status']:18s} {v.get('unit', ''):6s} {nums} {v.get('finding', '')}")
    print(f"tables: {', '.join(f'{k}({len(t)})' for k, t in data['tables'].items())}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Layout breadth survey: the numbers of coverage.yaml, the pictures, the hand-over.")
    ap.add_argument("--check", action="store_true", help="recompute in memory and compare with committed outputs; write nothing")
    ap.add_argument("--show", action="store_true", help="print the rows; write nothing")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="what-if netlist override; write nothing")
    args = ap.parse_args(argv)

    if args.set:
        sets_ = whatif.sets_from(args.set)
        prev = os.environ.get(whatif.ENV)
        try:
            os.environ[whatif.ENV] = whatif.env_for(HERE, sets_, direct=True)[whatif.ENV]
            NL.read.cache_clear()
            _print_show(compute()["data"])
        finally:
            if prev is None:
                os.environ.pop(whatif.ENV, None)
            else:
                os.environ[whatif.ENV] = prev
            NL.read.cache_clear()
        return 0

    res = compute()
    data = res["data"]
    if args.show:
        _print_show(data)
        return 0

    rendered = json.dumps(data, indent=1) + "\n"
    qs, phash = publish.build()
    if args.check:
        errs: list[str] = []
        if not SURVEY_JSON.is_file():
            errs.append(f"missing {SURVEY_JSON.relative_to(ROOT)}")
        elif SURVEY_JSON.read_text() != rendered:
            errs.append(f"{SURVEY_JSON.relative_to(ROOT)} differs from live recomputation; re-run survey.py")
        if data["summary"]["coverage_errors"]:
            errs += [f"coverage: {e}" for e in data["summary"]["coverage_errors"]]
        hp = HO.handover_path("layout")
        if not hp.is_file():
            errs.append(f"missing {hp.relative_to(ROOT)}")
        elif (yaml.safe_load(hp.read_text()) or {}).get("quantities") != json.loads(json.dumps(qs)):
            errs.append(f"{hp.relative_to(ROOT)} quantities differ from live recomputation; re-run survey.py")
        if errs:
            for e in errs:
                print(f"[layout/survey] {e}", file=sys.stderr)
            return 1
        print(f"[layout/survey] check OK ({data['summary']['total_rows']} rows, {data['summary']['flagged_rows']} flagged)")
        return 0

    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != rendered:
        SURVEY_JSON.write_text(rendered)
    from analysis.layout import diagrams  # late: matplotlib

    n = diagrams.draw_all(res["models"], data)
    out = HO.write_handover("layout", producer=publish.PRODUCER, producer_hash_val=phash, quantities=qs, consumes=[])
    print(f"wrote {SURVEY_JSON.relative_to(ROOT)} ({data['summary']['total_rows']} rows, {data['summary']['flagged_rows']} flagged), "
          f"{n} pictures, {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
