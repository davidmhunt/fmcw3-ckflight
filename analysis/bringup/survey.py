#!/usr/bin/env python3
"""Breadth assembler for `analysis/bringup/` (`brd-12`: BRU-01 to BRU-04).

Runs the pure models under `models/` on `inputs.py`, hands their results to `views.py`, and writes `sim/survey.json`.
No physics here and no hand-typed result. Publishes no hand-over.

    ./run uv run python analysis/bringup/survey.py             # write sim/survey.json
    ./run uv run python analysis/bringup/survey.py --check     # recompute in memory, compare, write nothing
    ./run uv run python analysis/bringup/survey.py --show      # print the committed survey, write nothing
    ./run uv run python analysis/bringup/survey.py --coverage  # rewrite coverage.yaml from views.py
    ./run uv run python analysis/bringup/survey.py --set ground_reach_mm=3   # what-if (a distance, or a part value R110=1k): print the rows, write nothing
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
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import whatif  # noqa: E402

from analysis.bringup import inputs as IN  # noqa: E402
from analysis.bringup import views  # noqa: E402
from analysis.bringup.models import access as AC  # noqa: E402
from analysis.bringup.models import bench as BN  # noqa: E402
from analysis.bringup.models import isolation as ISO  # noqa: E402
from analysis.bringup.models import stages as STG  # noqa: E402
from analysis.bringup.models import states as ST  # noqa: E402

SURVEY_JSON = HERE / "sim" / "survey.json"
COVERAGE_YAML = HERE / "coverage.yaml"
PROCEDURE_MD = ROOT / views.PROCEDURE_PATH
FPGA_REF, FLASH_REF, ADF_REF = "U30", "U40", "U1"
CLOCK_PARTS = ("Y1", "Y2", "U6")


def analyses() -> dict[str, Any]:
    """Run the pure models using only `inputs.py`."""
    nl = IN.netlist()
    fps, pads = IN.board_footprints(), IN.board_pads()
    rails = {k: v["net"] for k, v in IN.rail_setpoints().items()}
    selected, excluded = AC.select_nets(nl, pins=IN.netlist_pins(), rail_nets=rails, polarity=IN.polarity_table(), jtag=IN.configuration_and_jtag()["jtag"], flash_ref=FLASH_REF,
                                        clock_part_refs=CLOCK_PARTS, adf_ref=ADF_REF, fpga_ref=FPGA_REF)
    forbidden = AC.forbidden_nets(nl, set(IN.rf_net_names()), vco_ref="U10", vco_tune_pin="22", pll_ref="U1", pll_cp_pin="24", amp_ref="U7",
                                  if_mixer_ref="U29", if_mixer_pins=(), adc_ref="U8", selected_rails=set(rails.values()))
    reach = IN.ground_reach_mm()
    access = AC.access(nl, pads, fps, selected, forbidden, IN.rf_chain_parts(), reach)
    gaps = AC.board_gaps(nl, fps, pads)
    rs = IN.rail_setpoints()
    iso = ISO.analyse(nl, rails={k: v["net"] for k, v in rs.items()}, sources={k: v["source"] for k, v in rs.items()}, regs=IN.regulator_inputs(),
                      rail_loads=IN.rail_loads(), load_items=IN.load_items(), seq=IN.safe_powered_states(), fpga_ref=FPGA_REF)
    rowf = IN.sequencing_row_findings()
    iso = ST.judge_options(iso, IN.safe_powered_states(), rowf)
    clocks = STG.clock_entries(nl, IN.clock_frequencies(), IN.probe_levels(), rails, source_ref="U6", tcxo_ref="Y2")
    stg = STG.analyse(nl, seq=IN.safe_powered_states(), setpoints=rs, regs=IN.regulator_inputs(), load_items=IN.load_items(), input_12v=IN.input_12v(), probes=access,
                      clocks=clocks, polarity=IN.polarity_table(), option_states={k: o["states"] for k, o in iso["options"].items()}, fpga_ref=FPGA_REF,
                      fpga_rails=iso["fpga_rails"], regulator_nets=[n for n, x in access.items() if x["cls"] in ("enable", "power_good")], row_findings=rowf, down_rows=IN.removal_cross_rail_rows(),
                      flash=IN.configuration_and_jtag()["flash"])
    bench = BN.analyse(nl, rf_nets=IN.rf_net_names(), pads=pads, access=access, rails=rails, findings=IN.findings(), reach=reach)
    return {"selected": selected, "excluded": excluded, "forbidden": forbidden, "access": access, "gaps": gaps, "reach": reach, "isolation": iso, "stages": stg, "bench": bench}


def subject_of(a: dict[str, Any]) -> dict[str, Any]:
    opt_parts = {p for ps in views.OPTION_MEMBERS.values() for p in ps}
    bn, stg = a["bench"], a["stages"]
    extra_nets = ({p["net"] for p in bn["rf_points"]} | {e["net"] for e in bn["rf_excluded"]} | {t["net"] for m in bn["measurements"] for t in m["targets"] if t["kind"] == "other"}) - set(a["access"])
    stage_parts = {t["source"] for st in stg["stages"] for t in st["test_points"]} | {st["supply"]["source"] for st in stg["stages"]}
    bench_parts = {x for m in bn["measurements"] for x in m["parts"]}
    return {"nets": sorted(set(a["access"]) | extra_nets), "excluded": a["excluded"],
            "parts": sorted(set(a["gaps"]["no_geometry"]) | opt_parts | stage_parts | bench_parts)}


def _severities(a: dict[str, Any]) -> dict[str, str]:
    """Severity letter of each finding the stage verdicts name (sequencing rows behind a phase, removal checks, the findings of the options and stages)."""
    sev = IN.finding_severities()
    ids = {r["finding"] for st in a["stages"]["stages"] for ph in st["seq_phase_rows"].values() for r in ph["rows"] if r["finding"]}
    ids |= {c["finding"] for st in a["stages"]["stages"] for c in st["removal_checks"] if c["finding"]}
    ids |= {f"BU{i}" for i in range(1, 11)}
    return {i: sev[i] for i in sorted(ids) if i in sev}


def build_survey(a: dict[str, Any] | None = None) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    a = a or analyses()
    r = views.Rows()
    views.bru01(r, a["access"], a["gaps"], a["forbidden"], a["reach"])
    views.bru02(r, a["isolation"])
    sev = _severities(a)
    views.bru03(r, a["stages"], sev)
    views.bru04(r, a["bench"])
    doc = {
        "domain": "bringup", "directive": "brd-12", "rows": r.rows,
        "counts": views.counts(a["access"], a["gaps"], r.rows, a["excluded"], a["reach"], len(subject_of(a)["nets"]) - len(a["access"])),
        "excluded": a["excluded"], "board_gaps": a["gaps"],
        "forbidden_nets": sorted(a["forbidden"].items()),
        "handover_placeholders": {n: IN.handover_placeholder(n) for n in IN.CONSUMED}, "finding_severities": _severities(a), "isolation": a["isolation"], "stages": a["stages"], "bench": a["bench"],
    }
    return doc, r.meta, subject_of(a)


def _show(doc: dict[str, Any]) -> None:
    print(f"bringup breadth survey ({len(doc['rows'])} rows)")
    for rid, r in doc["rows"].items():
        print(f"  {rid:44s} | typ={r['typ']} | lim={r['limit']} | {r['status']} | {r['finding']}")
    print("counts:", json.dumps(doc["counts"], sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Assemble or check analysis/bringup/sim/survey.json.")
    ap.add_argument("--check", action="store_true", help="Recompute and compare against committed survey.json and coverage.yaml")
    ap.add_argument("--show", action="store_true", help="Print committed survey rows")
    ap.add_argument("--coverage", action="store_true", help="Write coverage.yaml from views")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="what-if override (ground_reach_mm=3, R110=1k); print the rows, write nothing")
    args = ap.parse_args(argv)

    if args.set:
        prev = os.environ.get(whatif.ENV)
        try:
            os.environ[whatif.ENV] = whatif.env_for(HERE, whatif.sets_from(args.set), direct=True)[whatif.ENV]
            doc, _, _ = build_survey()
            _show(doc)
        finally:
            if prev is None:
                os.environ.pop(whatif.ENV, None)
            else:
                os.environ[whatif.ENV] = prev
        return 0

    if args.show:
        _show(json.loads(SURVEY_JSON.read_text()))
        return 0

    doc, meta, subject = build_survey()
    text = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    cov_text = views.coverage_yaml(meta, subject)
    md_text = views.render_procedure(doc)
    if args.check:
        if not SURVEY_JSON.is_file():
            print(f"missing {SURVEY_JSON}", file=sys.stderr)
            return 1
        if SURVEY_JSON.read_text() != text:
            print("survey.json differs from recomputed output", file=sys.stderr)
            return 1
        if not COVERAGE_YAML.is_file() or COVERAGE_YAML.read_text() != cov_text:
            print("coverage.yaml differs from views.coverage_yaml()", file=sys.stderr)
            return 1
        if not PROCEDURE_MD.is_file() or PROCEDURE_MD.read_text() != md_text:
            print(f"{views.PROCEDURE_PATH} differs from views.render_procedure()", file=sys.stderr)
            return 1
        return 0

    if args.coverage:
        COVERAGE_YAML.write_text(cov_text)
        return 0

    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    SURVEY_JSON.write_text(text)
    PROCEDURE_MD.write_text(md_text)
    if not COVERAGE_YAML.is_file():
        COVERAGE_YAML.write_text(cov_text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
