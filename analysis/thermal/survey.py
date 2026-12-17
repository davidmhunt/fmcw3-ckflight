#!/usr/bin/env python3
"""The breadth survey of `analysis/thermal/`: the numbers behind every row of `coverage.yaml`.

Runs the plate model, the junction model and the rating audit (`models/`; dissipation is power.yaml's, read by
`models/inputs.py`), assembles the numbers each coverage row reads (`views.py`), lets `tools/coverage.py` judge them
(status, margin, flag) so `sim/survey.json` and the cards agree, draws the pictures (`diagrams.py`) and writes the
hand-over `analysis/_shared/handover/thermal.yaml` through `publish.py`. The board file is opened read-only.

Usage:
  ./run uv run python analysis/thermal/survey.py                  # write sim/survey.json, build/fig/*.png, handover/thermal.yaml
  ./run uv run python analysis/thermal/survey.py --check          # recompute in memory and compare; writes nothing
  ./run uv run python analysis/thermal/survey.py --show           # print the rows; writes nothing
  ./run uv run python analysis/thermal/survey.py --set U17=...    # what-if on the netlist, writes nothing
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
from analysis.thermal import publish, views as V  # noqa: E402

SURVEY_JSON = HERE / "sim" / "survey.json"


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
        lim = rs.get("limit") or {}
        if lim:
            d["limit_role"] = lim.get("role", "limit")
        if rs.get("finding"):
            d["finding"] = rs["finding"]
        out[row.id] = d
    return out, sv


def compute() -> dict:
    w = publish.world()
    hneed = publish._cooling(w)["cases"]
    rows = V.build_rows(w, hneed)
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
        "domain": "thermal", "stage": "breadth", "board_file": "kicad/fmcw3.kicad_pcb", "validity": publish.VALIDITY,
        "summary": {"total_rows": len(rows), "flagged_rows": sum(1 for v in rows.values() if v["needs_depth"]),
                    "by_status": dict(sorted(counts.items())), **V.summary(rows),
                    "coverage_errors": list(sv.errors), "coverage_warnings": list(sv.warnings)},
        "rows": rows,
        "tables": V.build_tables(w, rows),
    }
    return {"data": data, "world": w}


def _print_show(data: dict) -> None:
    s = data["summary"]
    print(f"=== thermal breadth survey: {s['total_rows']} rows, {s['flagged_rows']} flagged; {s['by_status']} ===")
    for k, v in data["rows"].items():
        print(f"{k:34s} {v['status']:18s} typ {v.get('typ')} worst {v.get('worst')} limit {v.get('limit_c')} {v.get('finding', '')}")
    print(f"tables: {', '.join(f'{k}({len(t)})' for k, t in data['tables'].items())}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Thermal breadth survey: the numbers of coverage.yaml, the pictures, the hand-over.")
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
    qs, phash = publish.build(res["world"])
    if args.check:
        errs: list[str] = []
        if not SURVEY_JSON.is_file():
            errs.append(f"missing {SURVEY_JSON.relative_to(ROOT)}")
        elif SURVEY_JSON.read_text() != rendered:
            errs.append(f"{SURVEY_JSON.relative_to(ROOT)} differs from live recomputation; re-run survey.py")
        errs += [f"coverage: {e}" for e in data["summary"]["coverage_errors"]]
        hp = HO.handover_path("thermal")
        if not hp.is_file():
            errs.append(f"missing {hp.relative_to(ROOT)}")
        elif (yaml.safe_load(hp.read_text()) or {}).get("quantities") != json.loads(json.dumps(qs)):
            errs.append(f"{hp.relative_to(ROOT)} quantities differ from live recomputation; re-run survey.py")
        if errs:
            for e in errs:
                print(f"[thermal/survey] {e}", file=sys.stderr)
            return 1
        print(f"[thermal/survey] check OK ({data['summary']['total_rows']} rows, {data['summary']['flagged_rows']} flagged)")
        return 0

    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != rendered:
        SURVEY_JSON.write_text(rendered)
    from analysis.thermal import diagrams  # late: matplotlib

    n = diagrams.draw_all(res["world"], data["rows"])
    out = HO.write_handover("thermal", producer=publish.PRODUCER, producer_hash_val=phash, quantities=qs, consumes=["power"])
    print(f"wrote {SURVEY_JSON.relative_to(ROOT)} ({data['summary']['total_rows']} rows, {data['summary']['flagged_rows']} flagged), "
          f"{n} pictures, {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
