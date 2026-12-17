#!/usr/bin/env python3
"""Publish `analysis/_shared/handover/thermal.yaml` (the one file `analysis/thermal/` owns, PLAN.md Rule 2).

Every quantity is read from this domain's own models (`models/`); dissipation is power.yaml's (read by `inputs.py`,
never recomputed here) and nothing is taken from another domain. The board file and `kicad/` are read only.

    ./run uv run python analysis/thermal/publish.py            # write the hand-over
    ./run uv run python analysis/thermal/publish.py --check    # recompute, compare, write nothing
    ./run uv run python analysis/thermal/publish.py --show     # print a one-screen summary

Every temperature is given for still air (10 W/m2K) and vented (20 W/m2K) side by side, typical and worst-case
dissipation, and the five ambients, as one table keyed `cooling/dissipation/ambient/radiation` (`plate.case_key`).
The headline radiation key is `none` (emissivity 0: convection only, fully sourced, pessimistic; the user's decision of
2026-12-16); `black` (emissivity 1) is published beside it as the bracket, never folded into it.

Quantities:
  local_temperature_per_part  T_local of every part on the board file, every case (THM-01)
  board_heat_balance          heat in, convection and radiation out, mean and maximum rise per case (THM-01)
  cooling_needed              film coefficient each part's limit needs, 70 C and 85 C ambient (THM-01)
  junction_temperature        Tj of every heat-making part against its sheet's limit(s), every case (THM-02)
  fpga_junction               U30 against the 100 C bound of Rule 5, the grade limit and the ambient it holds to (THM-02)
  bom_rating_checks           every BOM line against the local temperature of its hottest instance, every case (THM-03)
  flagged_rows                every part or line that is a flagged row and why
  assumptions                 the assumptions of the plate model, the emissivity decision, the cases and their ranges
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import handover as HO  # noqa: E402
from analysis._shared import board_geometry as G  # noqa: E402
from analysis.thermal.models import inputs as I  # noqa: E402
from analysis.thermal.models import junction as J  # noqa: E402
from analysis.thermal.models import packages as PK  # noqa: E402
from analysis.thermal.models import plate as PL  # noqa: E402
from analysis.thermal.models import ratings as R  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
PRODUCER = "analysis/thermal/publish.py"
VALIDITY = ("kicad/fmcw3.kicad_pcb as it is today (2-RX); ambient 0 to 70 C required (REQ-05) and -40 to 85 C goal; still air "
            "h = 10 and vented h = 20 W/m2K per face, convection only (emissivity 0 headline, emissivity 1 bracket); "
            "dissipation of power.yaml dissipation_per_part, typical and worst case")
HEADLINE = PL.case_key  # alias for readers: the case key is built by plate.case_key


def r(x, n: int = 2):
    return None if x is None else round(float(x), n)


def _producer_files() -> list[pathlib.Path]:
    out = [ROOT / "kicad" / "fmcw3.kicad_pcb", ROOT / "analysis" / "_shared" / "stackup.yaml",
           ROOT / "analysis" / "_shared" / "corners.yaml", ROOT / "analysis" / "_shared" / "board_geometry.py",
           ROOT / "analysis" / "_shared" / "board.py", ROOT / "analysis" / "_shared" / "handover" / "power.yaml"]
    out += sorted((HERE / "models").glob("*.py")) + [pathlib.Path(__file__)]
    return out


def world() -> dict:
    inp = I.load()
    geom = G.read()
    stackup = yaml.safe_load((ROOT / "analysis" / "_shared" / "stackup.yaml").read_text())
    plate = PL.from_inputs(inp, geom, stackup)
    res = PL.run(inp, plate, geom.pads)
    pk = PK.build(inp)
    jr = J.build(inp, pk, res)
    rr = R.build(inp, res, jr)
    return {"inp": inp, "geom": geom, "plate": plate, "res": res, "pk": pk, "jr": jr, "rr": rr}


# ---- the quantities --------------------------------------------------------------------------------------------------

def _keys() -> list[str]:
    return [PL.case_key(c, d, a, rad) for c, d, a, rad in J.case_keys()]


def _local(w: dict) -> dict:
    out = {}
    for ref, cases in sorted(w["res"]["local"].items()):
        out[ref] = {k: r(cases[k]) for k in _keys()}
    return {
        "case_keys": "cooling (still | vented) / dissipation (typ | max) / ambient (req_min 0 C | typ 25 C | req_max 70 C | "
                     "goal_min -40 C | goal_max 85 C) / radiation (none = emissivity 0, the headline | black = emissivity 1, "
                     "the bracket)",
        "ambient_c": {k: v["t_c"] for k, v in w["inp"]["ambient"].items()},
        "film_w_m2k": {k: v["h_w_m2k"] for k, v in w["inp"]["film"].items() if isinstance(v, dict)},
        "t_local_c": out,
        "excluded": dict(sorted(w["res"]["excluded"].items())),
    }


def _balance(w: dict) -> dict:
    rows = {}
    for c in w["res"]["cases"]:
        rows[c["key"]] = {"h_w_m2k": c["h_w_m2k"], "emissivity": c["emissivity"], "t_amb_c": c["t_amb_c"],
                          "q_in_w": r(c["q_in_w"], 3), "conv_out_w": r(c["conv_out_w"], 3), "rad_out_w": r(c["rad_out_w"], 3),
                          "mean_rise_k": r(c["mean_rise_k"]), "max_rise_k": r(c["max_rise_k"]),
                          "hottest_part": c["hottest_part"], "hottest_local_c": r(c["hottest_local_c"])}
    return {"area_mm2": r(w["res"]["area_m2"] * 1e6, 1), "cases": rows,
            "closed_form_mean_rise_k_emissivity_0": {
                f"{c}/{d}": r(PL.closed_form_mean_rise(
                    sum(p[f"{d}_w"] for p in w["inp"]["parts"].values() if p[f"{d}_w"] is not None),
                    w["res"]["area_m2"], w["inp"]["film"][c]["h_w_m2k"]))
                for c in ("still", "vented") for d in ("typ", "max")}}


def _cooling(w: dict) -> dict:
    if "_cool" in w:                      # the survey reads the same table for its rows: solved once
        return w["_cool"]
    w["_cool"] = _cooling_solve(w)
    return w["_cool"]


def _cooling_solve(w: dict) -> dict:
    limits = PL.limits_for_h(w["inp"], w["pk"], PK.TABLE)
    out = {}
    for amb in ("req_max", "goal_max"):
        t = w["inp"]["ambient"][amb]["t_c"]
        for diss in ("typ", "max"):
            res = PL.h_needed(w["inp"], w["plate"], w["geom"].pads, limits, t, diss)
            out[f"{amb}/{diss}"] = {ref: {"limit_c": x["limit_c"], "kind": x["kind"], "p_w": r(x["p_w"], 4), "room_k": r(x["room_k"]),
                                          "h_needed_w_m2k": r(x["h_w_m2k"], 1), "reason": x["reason"]} for ref, x in sorted(res.items())}
    return {"meaning": "smallest film coefficient per face, convection only (emissivity 0), at which the part's limit holds at that "
                       "ambient and dissipation; null with a reason when air cannot do it",
            "t_amb_c": {a: w["inp"]["ambient"][a]["t_c"] for a in ("req_max", "goal_max")}, "cases": out}


def _junction(w: dict) -> dict:
    out = {}
    for ref, row in w["jr"].items():
        cs = {}
        for k, c in row["cases"].items():
            cs[k] = {"t_local_c": r(c["t_local_c"]), "p_w": r(c["p_w"], 4), "tj_c": r(c["tj_c"]), "tj_lower_c": r(c["tj_lower_c"]),
                     "verdict": c["verdict"],
                     "tests": [{"limit": t["limit"], "limit_c": t["limit_c"], "margin_k": r(t["margin_k"]), "verdict": t["verdict"]}
                               for t in c["tests"]]}
        out[ref] = {"mpn": row["mpn"], "value": row["value"], "placed": row["placed"], "typ_w": r(row["typ_w"], 4),
                    "max_w": r(row["max_w"], 4), "term_c_per_w": r(row["term_c_per_w"], 3), "term_basis": row["term_basis"],
                    "bracketed": row["bracketed"],
                    "limits": [{"name": x["name"], "kind": x["kind"], "limit_c": x["limit_c"], "sheet": x["sheet"], "page": x["page"],
                                "what": x["what"], "primary": x["primary"]} for x in row["limits"]],
                    "flags": row["flags"], "cases": cs}
    return {"verdict_rule": "fail when Tj (upper bound where only theta JA is known) or, for a local limit, T_local is above the "
                            "limit; flagged when no junction can be computed; the PA's operating point is not fed back (U14)",
            "rows": out}


def _fpga(w: dict) -> dict:
    bound = w["inp"]["film"]["fpga_tj_max_c"]
    cases = J.fpga(w["jr"], bound)
    held = {}
    for cooling in ("still", "vented"):
        for diss in ("typ", "max"):
            held[f"{cooling}/{diss}"] = r(J.max_ambient_for_limits(w["jr"], cooling, diss).get("U30"))
    row = w["jr"]["U30"]
    return {"ref": "U30", "mpn": row["mpn"], "bound_c": bound, "bound_source": w["inp"]["film"]["source"],
            "grade": row["grade"], "package_term_c_per_w": r(row["term_c_per_w"], 3), "term_basis": row["term_basis"],
            "limits": [{"name": x["name"], "limit_c": x["limit_c"], "sheet": x["sheet"], "page": x["page"]} for x in row["limits"]],
            "tj_c": {k: {"tj_c": r(c["tj_c"]), "t_local_c": r(c["t_local_c"]), "margin_to_bound_k": r(c["margin_to_bound_k"]),
                         "verdict": c["verdict"]} for k, c in cases.items()},
            "highest_ambient_that_holds_the_bound_c": held,
            "highest_ambient_note": "headline radiation (emissivity 0): the rise does not move with the ambient; negative means "
                                    "the bound is exceeded even at that ambient minus the rise, null where no junction is known",
            "dissipation_w": {"typ": r(row["typ_w"], 4), "max": r(row["max_w"], 4)}}


def _worst_test(c: dict) -> dict | None:
    ts = [t for t in c["tests"] if t["verdict"] in ("fail", "pass")]
    if not ts:
        return None
    pool = [t for t in ts if t["verdict"] == "fail"] or ts

    def key(t):
        return t["margin_k"] if t.get("margin_k") is not None else (t.get("margin_w") or 0.0) * 1e3
    t = min(pool, key=key)
    out = {"id": t["id"], "label": t["label"], "ref": t.get("ref"), "verdict": t["verdict"]}
    if t.get("margin_k") is not None or "limit_c" in t:
        out.update(limit_c=t.get("limit_c"), value_c=r(t.get("value_c")), margin_k=r(t.get("margin_k")))
    else:
        out.update(limit_w=r(t.get("limit_w"), 5), p_w=r(t.get("p_w"), 5), margin_w=r(t.get("margin_w"), 5))
    return out


def _bom(w: dict) -> dict:
    lines = {}
    for key, row in w["rr"].items():
        base = {"mpn": row["mpn"], "values": row["values"], "footprints": row["footprints"], "refs": row["refs"],
                "n": row["n"], "family": row["family"], "excluded": row["excluded"], "flags": row["flags"]}
        if row["excluded"]:
            lines[key] = base
            continue
        base["limits"] = [{k: x.get(k) for k in ("id", "kind", "basis", "tmin_c", "tmax_c", "sheet", "page", "what", "primary")}
                          for x in row["limits"]]
        base["power_model"] = row["power_model"]
        base["notes"] = row["notes"]
        base["n_with_dissipation"] = row["n_with_dissipation"]
        cases = {}
        for k, c in row["cases"].items():
            cases[k] = {"verdict": c["verdict"], "hottest_ref": c["hottest_ref"], "hottest_local_c": r(c["hottest_local_c"]),
                        "failing_tests": sorted(t["id"] for t in c["tests"] if t["verdict"] == "fail"),
                        "worst_test": _worst_test(c)}
        base["cases"] = cases
        lines[key] = base
    return {"meaning": "the rated range, and where the sheet gives a power or current derating, the power, of every BOM line at the "
                       "hottest instance's local temperature (junction basis uses Tj); resistor and bead ratings derated at that "
                       "temperature with power.yaml's dissipation",
            "summary": R.summary(w["rr"]), "coverage": R.coverage(w["inp"], w["rr"]), "lines": lines}


def _flagged(w: dict) -> dict:
    parts = {x["ref"]: {"heat": x["heat"], "value": x["value"], "placed": x["placed"],
                        "flag": x["position_flag"] or "no row in power.yaml: dissipation not published, never taken as zero"}
             for x in I.flagged(w["inp"])}
    nothe = {ref: row["flags"] for ref, row in w["jr"].items() if row["flags"]}
    lines = {k: row["flags"] for k, row in w["rr"].items() if row["flags"] and not row["excluded"]}
    return {"parts_without_dissipation_or_position": parts, "junction_rows": nothe, "bom_lines": lines,
            "power_rows_without_part": list(w["inp"]["power_rows_without_part"])}


def _assumptions(w: dict) -> dict:
    return {
        "emissivity_decision": dict(PL.EMISSIVITY_DECISION),
        "plate": ["A1 FR-4 conducts nothing in the plane; only zone fills spread heat", "A2 one temperature through the thickness",
                  "A3 edges, part bodies and cables lose nothing", "A4 air at ambient on both faces",
                  "A5 heat uniform over the pad bounding box; flagged parts add nothing", "A6 no pad-to-plate drop"],
        "theta_ja_split": "package term from theta JC (soldered pad) else theta JB; a part with only theta JA is bracketed between "
                          "T_local and T_local + P theta_JA and the upper bound is the verdict (plate.split)",
        "dissipation": "power.yaml dissipation_per_part, typical and worst case; a heat-making part with no row is a flagged row",
        "power_validity_range": w["inp"]["power_validity_range"],
        "ambient_ranges": {"required_c": [w["inp"]["ambient"]["req_min"]["t_c"], w["inp"]["ambient"]["req_max"]["t_c"]],
                           "goal_c": [w["inp"]["ambient"]["goal_min"]["t_c"], w["inp"]["ambient"]["goal_max"]["t_c"]]},
        "not_fed_back": "the PA's operating point (U14) and U45's self-dissipation are not folded into local temperature "
                        "(PLAN.md Appendix A)",
        "stackup_id": w["inp"]["stackup_id"],
        "plate_cells_mm": PL.DX_MM,
    }


def quantities(w: dict | None = None) -> dict[str, dict]:
    w = w or world()
    v = VALIDITY

    def q(value, unit, case, deps=None):
        return {"value": value, "unit": unit, "case": case, "validity_range": v, "placeholder": False,
                "depends_on": deps or []}

    dep = ["power.dissipation_per_part"]
    return {
        "local_temperature_per_part": q(_local(w), "degC", "still | vented x typ | max x 5 ambients x emissivity 0 (headline) | 1", dep),
        "board_heat_balance": q(_balance(w), "W, K", "plate model, every case", dep),
        "cooling_needed": q(_cooling(w), "W/m2K", "70 C and 85 C ambient, typ and max, emissivity 0", dep),
        "junction_temperature": q(_junction(w), "degC", "T_local + P x package term, every heat-making part, every case", dep),
        "fpga_junction": q(_fpga(w), "degC", "U30 XC7A100T-1FTG256I against 100 C (Rule 5), every case", dep),
        "bom_rating_checks": q(_bom(w), "degC, W", "every BOM line against its sheet's range, still and vented", dep),
        "flagged_rows": q(_flagged(w), "-", "parts and lines with a gap", dep),
        "assumptions": q(_assumptions(w), "-", "plate model assumptions and the emissivity decision of 2026-12-16", dep),
    }


def build(w: dict | None = None) -> tuple[dict, str]:
    return quantities(w), HO.producer_hash(_producer_files())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Publish analysis/_shared/handover/thermal.yaml")
    ap.add_argument("--check", action="store_true", help="recompute and compare with the committed file")
    ap.add_argument("--show", action="store_true", help="print a summary, write nothing")
    args = ap.parse_args(argv)
    qs, phash = build()
    if args.show:
        print(json.dumps({k: (list(v["value"]) if isinstance(v["value"], dict) else len(v["value"])) for k, v in qs.items()},
                         indent=1, default=str)[:3000])
        return 0
    hp = HO.handover_path("thermal")
    if args.check:
        if not hp.is_file():
            print(f"[thermal/publish] missing {hp.relative_to(ROOT)}", file=sys.stderr)
            return 1
        doc = yaml.safe_load(hp.read_text()) or {}
        if doc.get("quantities") != json.loads(json.dumps(qs)):
            print(f"[thermal/publish] {hp.relative_to(ROOT)} differs from live recomputation; re-run publish.py", file=sys.stderr)
            return 1
        print(f"[thermal/publish] check OK ({len(qs)} quantities)")
        return 0
    out = HO.write_handover("thermal", producer=PRODUCER, producer_hash_val=phash, quantities=qs, consumes=["power"])
    print(f"wrote {out.relative_to(ROOT)} ({len(qs)} quantities)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
