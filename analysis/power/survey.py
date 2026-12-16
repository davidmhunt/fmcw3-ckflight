#!/usr/bin/env python3
"""Thin breadth assembler for `analysis/power/` (Step 2 prototype: rail voltage & LDO headroom).

Loads live inputs (`netlist.py`, `corners.yaml`, `spec/`), calls pure
physics modules under `models/`, delegates presentation tables & hand-over formatting to
`views.py`, and writes `sim/survey.json` + `analysis/_shared/handover/power.yaml` (Rule 5 Option A:
evaluates over `ambient` 0..70 C and `rated_bound` 0..155 C without consuming `thermal.yaml`).

Usage:
  ./run uv run python analysis/power/survey.py                  # build sim/survey.json + handover/power.yaml
  ./run uv run python analysis/power/survey.py --check          # recompute in memory & compare; writes nothing
  ./run uv run python analysis/power/survey.py --show           # print aligned tables; writes nothing
  ./run uv run python analysis/power/survey.py --set R47=17.5k  # what-if run without mutating committed files
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from typing import Any

import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import handover as HO  # noqa: E402
import limits as LIM  # noqa: E402
import targets as TGT  # noqa: E402
import whatif  # noqa: E402

from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.sim.spice import REGULATORS_DC_LIB  # noqa: E402
from analysis.power import views  # noqa: E402
from analysis.power.models import bucks, buck_loop, dissipation, faults, input_rail, ldo_step, ldos, loads, output_caps, ratings, spice_tree, supply_pins  # noqa: E402
from analysis.power.models.common import HEADLINE_CASE  # noqa: E402

CORNERS_PATH = ROOT / "analysis" / "_shared" / "corners.yaml"
SURVEY_JSON = HERE / "sim" / "survey.json"


def compute(nl: NL.Netlist | None = None, *, write_spice_files: bool = False) -> dict[str, Any]:
    """Assemble the full breadth dataset by calling each pure physics module, SPICE check, and `views.py`."""
    nl = nl or NL.read()
    corners_cfg = yaml.safe_load(CORNERS_PATH.read_text())
    tgt = TGT.load()
    lim = LIM.load()

    vin_nom = float(tgt["design"]["supply_nominal_v"]["value"])
    vin_min = float(lim["supply_min_v"]["value"])
    vin_max = float(lim["supply_max_v"]["value"])
    amb_min_c = float(lim["ambient_cold_c"]["value"])
    amb_max_c = float(lim["ambient_hot_c"]["value"])
    i12_max_a = float(next(p["value"] for p in corners_cfg["placeholders"] if p["name"] == "input_12v_i_max_a"))

    rails: dict[str, dict[str, Any]] = {}
    rails["12V"] = input_rail.evaluate(nl, vin_nom_v=vin_nom, vin_min_v=vin_min, vin_max_v=vin_max, i12_max_a=i12_max_a)
    rails.update(bucks.evaluate(nl, vin_max_v=vin_max, amb_min_c=amb_min_c, amb_max_c=amb_max_c))
    ldo_rails, headroom_list = ldos.evaluate(nl, rails, amb_min_c=amb_min_c, amb_max_c=amb_max_c)
    rails.update(ldo_rails)
    pin_rows = supply_pins.evaluate(nl, rails, amb_min_c=amb_min_c)
    spice_data = spice_tree.evaluate(
        nl, rails, headroom_list, pin_rows,
        vin_nom_v=vin_nom, vin_min_v=vin_min, vin_max_v=vin_max, i12_max_a=i12_max_a,
        amb_min_c=amb_min_c, amb_max_c=amb_max_c,
        write_files=write_spice_files,
    )

    goal_a = float(tgt["design"]["supply_current_goal_a"]["value"])
    report_a = float(tgt["design"]["supply_current_report_a"]["value"])
    load_res = loads.evaluate(nl, rails, vin_min_v=vin_min, vin_nom_v=vin_nom, vin_max_v=vin_max, goal_a=goal_a, report_a=report_a)
    gaps = loads.unaccounted(nl, load_res["rows"])
    if gaps:
        raise RuntimeError(f"consumers on a rail with no load row: {gaps}")
    diss = dissipation.evaluate(nl, rails, load_res)
    buck_ops = bucks.operating_points(nl, rails, load_res, vin_min_v=vin_min, vin_max_v=vin_max, vin_nom_v=vin_nom, case=HEADLINE_CASE)
    loop = buck_loop.evaluate(nl, rails, load_res, pin_rows, vin_min_v=vin_min, vin_nom_v=vin_nom, vin_max_v=vin_max,
                              write_files=write_spice_files)
    ldo_dyn = ldo_step.evaluate(nl, rails, load_res, write_files=write_spice_files)
    outcaps = output_caps.evaluate(nl, rails)
    inp = input_rail.evaluate_input(nl, load_res, buck_ops, pin_rows, vin_min_v=vin_min, vin_nom_v=vin_nom, vin_max_v=vin_max,
                                    amb_max_c=amb_max_c, write_files=write_spice_files)

    rat = ratings.evaluate(nl, rails, load_res, diss, amb_c=amb_max_c)
    flt = faults.evaluate(nl, rails, load_res, buck_ops, vin_min_v=vin_min, vin_nom_v=vin_nom, vin_max_v=vin_max)

    rows_by_id = views.build_rule9_rows(rails, headroom_list, pin_rows, spice_data=spice_data, loadres=load_res, diss=diss, buck_ops=buck_ops,
                                        loop=loop, ldo_dyn=ldo_dyn, outcaps=outcaps, inp=inp, rat=rat, flt=flt)
    return {
        "domain": "power",
        "stage": "prototype",
        "schematic_hash": NL.schematic_hash(),
        "headline_case": HEADLINE_CASE,
        "consumed_handovers": [],
        "corners": corners_cfg["cases"],
        "summary": views.build_summary(rails, headroom_list, pin_rows, rows_by_id),
        "rails": rails,
        "headroom": {h["ref"]: h for h in headroom_list},
        "headroom_list": headroom_list,
        "pins": {p["id"]: p for p in pin_rows},
        "pin_list": pin_rows,
        "spice": spice_data,
        "loads": load_res,
        "dissipation": diss,
        "buck_ops": buck_ops,
        "buck_loop": loop,
        "ldo_step": ldo_dyn,
        "output_caps": outcaps,
        "input_12v": inp,
        "ratings": rat,
        "faults": flt,
        "tables": views.build_tables(rails, headroom_list, pin_rows, spice_data=spice_data, loadres=load_res, diss=diss, buck_ops=buck_ops,
                                     loop=loop, ldo_dyn=ldo_dyn, outcaps=outcaps, inp=inp, rat=rat, flt=flt),
        "rows": rows_by_id,
    }


def _producer_input_files() -> list[pathlib.Path]:
    return [
        HERE / "survey.py",
        HERE / "views.py",
        *sorted((HERE / "models").glob("*.py")),
        REGULATORS_DC_LIB,
        buck_loop.AC_LIB,
        ROOT / "analysis" / "_shared" / "sim" / "cache.py",
        ROOT / "analysis" / "_shared" / "sim" / "spice" / "runner.py",
        CORNERS_PATH,
        ROOT / "spec" / "targets.yaml",
        ROOT / "spec" / "limits.yaml",
        ROOT / "spec" / "firmware" / "power_routed_excerpt.rpt",
        # Named, not globbed: another domain's new part file must not change this hand-over (Rule 4).
        *(ROOT / "analysis" / "_shared" / "parts" / f"{n}.py"
          for n in ("consumers", "ld39200", "lmr51420", "lp5907", "passives", "tps7a49")),
        *sorted((ROOT / "kicad").glob("*.kicad_sch")),
    ]


def _print_show(data: dict[str, Any]) -> None:
    print(f"=== Power Rail-Voltage Breadth Prototype ({data['headline_case']}; non-placeholder Option A) ===")
    print("\n-- 11 Rails --")
    print(f"{'Rail':8s} {'Src':5s} {'Typ (V)':>8s} {'Ambient (V)':>17s} {'RatedBnd (V)':>17s}")
    for r in data["tables"]["rails"]:
        print(f"{r['rail']:8s} {r['source']:5s} {r['typ_v']:>8s} {r['ambient_v']:>17s} {r['rated_bound_v']:>17s}")
    print("\n-- 7 LDO Headroom Rows --")
    print(f"{'Reg':14s} {'Up':5s} {'VinMin':>7s} {'VoutMax':>7s} {'Vdo':>5s} {'Margin':>8s} {'125C':>7s} {'Status':10s}")
    for h in data["tables"]["headroom"]:
        print(f"{h['reg']:14s} {h['upstream']:5s} {h['vin_min_v']:>7s} {h['vout_max_v']:>7s} {h['vdo_max_mv']:>5s} {h['margin_mv']:>7s}mV {h['curve_mv']:>6s} {h['status']:10s}")
    print("\n-- Flagged Supply Pins --")
    for p in data["pin_list"]:
        if p["needs_depth"]:
            print(f"  {p['id']:26s} {p['pin_min_v']:.3f}..{p['pin_max_v']:.3f} V vs {p['rec_min_v']:.3g}..{p['rec_max_v']:.3g} V  margin={p['margin_mv']:+.0f} mV ({p['margin_rel_pct']:+.1f}%)  {p['status']:8s} [{p['finding']}]")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Power rail-voltage & LDO headroom breadth survey.")
    ap.add_argument("--check", action="store_true", help="Recompute in memory and compare with committed outputs; write nothing")
    ap.add_argument("--show", action="store_true", help="Print aligned tables; write nothing")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="What-if component override")
    args = ap.parse_args(argv)

    if args.set:
        sets_ = whatif.sets_from(args.set)
        prev = os.environ.get(whatif.ENV)
        try:
            os.environ[whatif.ENV] = whatif.env_for(HERE, sets_, direct=True)[whatif.ENV]
            NL.read.cache_clear()
            _print_show(compute(write_spice_files=False))
        finally:
            if prev is None:
                os.environ.pop(whatif.ENV, None)
            else:
                os.environ[whatif.ENV] = prev
            NL.read.cache_clear()
        return 0

    data = compute(write_spice_files=not (args.check or args.show))
    if args.show:
        _print_show(data)
        return 0

    rendered_json = json.dumps(data, indent=2, sort_keys=False) + "\n"
    phash = HO.producer_hash(_producer_input_files())
    ho_qtys = views.build_handover_quantities(data)

    if args.check:
        errs: list[str] = []
        if not SURVEY_JSON.is_file():
            errs.append(f"missing {SURVEY_JSON.relative_to(ROOT)}")
        elif SURVEY_JSON.read_text() != rendered_json:
            errs.append(f"{SURVEY_JSON.relative_to(ROOT)} differs from live recomputation; re-run survey.py")
        hp = HO.handover_path("power")
        if not hp.is_file():
            errs.append(f"missing {hp.relative_to(ROOT)}")
        elif (yaml.safe_load(hp.read_text()) or {}).get("quantities") != ho_qtys:
            errs.append(f"{hp.relative_to(ROOT)} quantities differ from live recomputation; re-run survey.py")
        if errs:
            for e in errs:
                print(f"[power/survey] {e}", file=sys.stderr)
            return 1
        print(f"[power/survey] check OK ({data['summary']['total_rows']} rows, {data['summary']['flagged_rows']} flagged)")
        return 0

    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != rendered_json:
        SURVEY_JSON.write_text(rendered_json)
    hp = HO.write_handover(
        "power",
        producer="analysis/power/survey.py",
        producer_hash_val=phash,
        quantities=ho_qtys,
        consumes=[],
    )
    print(f"wrote {SURVEY_JSON.relative_to(ROOT)} ({data['summary']['total_rows']} rows, {data['summary']['flagged_rows']} flagged)")
    print(f"wrote {hp.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
