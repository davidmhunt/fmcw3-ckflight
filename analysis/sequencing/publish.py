#!/usr/bin/env python3
"""Publish `analysis/_shared/handover/sequencing.yaml`, the one file `analysis/sequencing/` owns (PLAN.md Rule 2, Appendix A; `brd-03` step 9).

Every number is read from the committed `sim/survey.json` (rows and the `states` table the models of this domain wrote), never typed. Quantities:
  power_up_ramps          SEQ-01: ramp time, order, overshoot, release and settled error of each rail on the 12 V plug-in, typical and worst corner
  supervisor_margins      SEQ-02 and SEQ-06: release margin of U50 and U51 against the lowest final 1V0 and 1V8, and the delay the supervisors count again after a dip
  power_down              SEQ-03: fall time of each rail, rail order, OUT above IN on each regulator and ADJ below ground on 12 V removal
  cross_rail_compliance   SEQ-04 and SEQ-05: level difference of every pin driven from another rail against its absolute maximum, and the USB back-power path
  dip_and_restart         SEQ-06: a short 12 V dip and off-on into charged rails (restart ramps, overshoot, POR)
  safe_powered_states     SEQ-07: each partial state, its verdict (safe, unsafe, not screened), the rows behind it and how it is reached

Consumers: `bringup` (brd-12: "stage order and safe_powered_states"; a state not listed here is "not judged" there), `system`.
A row with a flag (`flagged`) has a finding or a model outside its validity range, and `validity` says which.
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import handover as HO  # noqa: E402

PRODUCER = "analysis/sequencing/publish.py"
SURVEY_JSON = HERE / "sim" / "survey.json"

VALID_COMMON = ("12 V from its power.yaml minimum to maximum (11.4 to 12.6 V), plug-in rise time 0.1 ms to 100 ms (A-PLUG, a stated range, not on file), the adapter's bulk capacitance 100 to 2200 uF (A-ADAPTER, not on file), "
                "regulators as behavioural blocks of regulators_seq.lib built from their datasheets (no vendor model; no TI PSpice model, none for the ST LD39200); the run starts from all rails at 0 V, which is the phenomenon of power-up")
VALID = {
    "power_up_ramps": VALID_COMMON + "; the rail ramps are measured from 1 % to 90 % of the rail's own final value (the sheets give no start point other than GND); overshoot has no mechanism in the model (every rail rises monotonically), so it is a flagged row",
    "supervisor_margins": "release levels at the sheets' threshold and hysteresis tolerance against the lowest final 1V0 and 1V8 of power.yaml less a stated ripple bound at the sense pin (supply_noise publishes none for U50 and U51; the bound is the largest entry of the same regulator family and tree, flagged); tagged placeholder because supply_noise.yaml is a placeholder file (Rule 3); "
                          "re-trigger from the dip runs of SEQ-06 (dip lengths 10 us to 1 s)",
    "power_down": VALID_COMMON + "; 12 V removal from the settled running state, adapter unplugged or switched off at the wall; OUT-to-IN paths and ADJ clamps that the sheets do not show are assumed paths (SEQ-03 rows flag them); loads follow their lockout from the sheets",
    "cross_rail_compliance": "level difference between the driver's rail and the receiving pin's rail over time from the SEQ-01 and SEQ-03 runs (the validity of those runs), against the receiving pin's absolute maximum; a pin with no clamp-current rating is flagged not screened; "
                             "USB VBUS 4.75 to 5.25 V from the USB 2.0 specification section 7.2.1 (a standard value, not a board measurement), the FT2232H clamp to VCCIO assumed (the sheet shows none)",
    "dip_and_restart": VALID_COMMON + "; dip length (switch open time) 10 us to 1 s in 57 runs of five families and two double dips, 12 V returning as a step through 0.1 ohm (A-RETURN: no cable inductance, hot-plug ringing is brd-01's); the FPGA power-on reset has no threshold voltage on file, "
                                      "the data-retention levels stand in (A-POR)",
    "safe_powered_states": "the {n} states of models/states.py: 10 regulator outputs in four group depths of the digital side and on or off for the analogue, RF and PA/mixer groups, plus nothing connected and USB only; a state is judged from the rows of SEQ-01 to SEQ-06 "
                           "(static cross-rail levels at the typical and at the worst (rated-bound) rails by the rule of the rows, settled rails, the entry, leave, dip and USB rows); a state at 0 % margin is not safe, a state with no evidence row is not screened; only three states are reached by 12 V alone, "
                           "the others by bench supply on the group's rails; the cross-rail rows it depends on carry the supervisor ripple bound (supply_noise publishes none for U50 and U51), so it is tagged placeholder like supervisor_margins (Rule 3)",
}


def _r(x, n: int = 4):
    return None if x is None else round(float(x), n)


def _load() -> dict:
    return json.loads(SURVEY_JSON.read_text())


def _row(r: dict) -> dict:
    return {"typ": _r(r["typ"]), "worst": _r(r["worst"]), "unit": r["unit"], "worst_corner": r["corner"], "limit": _r(r["limit"]), "limit_type": r["limit_type"], "limit_role": r["limit_role"], "limit_source": r["limit_kind"],
            "margin": _r(r["margin"]), "status": r["status"], "finding": r["finding"] or None, "flagged": bool(r["needs_depth"]), "validity": r["out_of_range"] or None, "method": r["method"], "note": r["note"] or None}


def _pick(rows: dict, prefixes: tuple[str, ...], skip: tuple[str, ...] = ()) -> dict:
    return {k: _row(v) for k, v in rows.items() if k.startswith(prefixes) and not k.startswith(skip)}


def _group(rows: dict, unit_note: str, prefixes: tuple[str, ...], skip: tuple[str, ...] = ()) -> dict:
    ent = _pick(rows, prefixes, skip)
    return {"rows": ent, "note": unit_note, "n_rows": len(ent), "n_flagged": sum(1 for e in ent.values() if e["flagged"]), "n_outside_limit": sum(1 for e in ent.values() if e["margin"] is not None and e["margin"] < 0)}


def states(data: dict) -> dict:
    out = {}
    for s in data["states"]:
        cols = {}
        for col in ("sit", "enter", "leave", "dip", "usb_plugged"):
            c = s.get(col) or {}
            cols[col] = {"verdict": c.get("verdict"), "rows": [{"row": x["row"], "verdict": x["verdict"], "why": x["why"]} for x in c.get("rows", [])]}
            if col == "sit":
                cols[col]["checks"] = [{"id": x["id"], "row": x["row"], "driver_rail": x["drv"], "receiver_rail": x["rcv"], "level_difference_v": _r(x["diff_v"]), "level_difference_typ_v": _r(x.get("diff_typ_v", x["diff_v"])), "limit_v": x["limit_v"],
                                        "verdict": x["verdict"], "verdict_typ": x.get("typ", {}).get("verdict", x["verdict"]), "verdict_worst": x.get("worst", {}).get("verdict", x["verdict"]), "why": x["why"]} for x in c.get("checks", [])]
                cols[col]["why"] = c.get("why")
                cols[col]["verdict_typ"] = c.get("verdict_typ", c.get("verdict"))
                cols[col]["verdict_worst"] = c.get("verdict_worst", c.get("verdict"))
        out[s["id"]] = {"name": s["name"], "verdict": s["verdict"], "verdict_why": s["verdict_why"], "reached_by": s["reach"], "built_by_12v_alone": bool(s["built"]), "depth": s["depth"], "groups": s["groups"],
                        "rails_on": s["rails_on"], "rails_off": s["rails_off"], "evidence_rows": s["evidence"], "judged_from": cols}
    n = {v: sum(1 for x in out.values() if x["verdict"] == v) for v in ("safe", "unsafe", "not screened")}
    n_typ = {v: sum(1 for x in out.values() if x["judged_from"]["sit"]["verdict_typ"] == v) for v in ("safe", "unsafe", "not screened")}
    n_worst = {v: sum(1 for x in out.values() if x["judged_from"]["sit"]["verdict_worst"] == v) for v in ("safe", "unsafe", "not screened")}
    det = data["detail"]["states"]
    return {"states": out, "counts": n, "counts_typical_rails": n_typ, "counts_worst_rails": n_worst, "built_by_12v_alone_unsafe": det["n_built_unsafe"], "groups": det["groups"], "n_states": len(out),
            "note": "verdict is the state's settled condition (`sit`: every cross-rail check against the receiving pin's rating, every settled rail); `judged_from` also gives the entry (regulator start), leave (12 V removal), dip and USB verdicts, each from the rows named; "
                    "`built_by_12v_alone` states are the as-built ones, the others need a bench supply on the group's rails with the other regulators absent or unfitted; a state not in this table is not judged"}


def quantities(data: dict) -> dict:
    rows = data["rows"]
    seq06_super = ("seq06_cfg_len", "seq06_sup_", "seq06_release_")
    q = {
        "power_up_ramps": {"value": _group(rows, "ramp times in ms (1 % to 90 % of the rail's final value), order as the lead of the later rail in ms or a ratio, overshoot in mV, settled error in mV; typ = typical parts at 12.0 V and a 1 ms plug-in, worst = the corner named in worst_corner",
                                           ("seq01_",)), "unit": "ms, V, mV (per row)", "case": "typical parts at 12.0 V, 1 ms plug-in; worst corner per row (12 V min or max, 0.1 to 100 ms plug-in, every timing at its slow or fast side)", "placeholder": False,
                           "depends_on": ["power.rail_setpoints", "power.rail_load_current", "power.input_capacitance", "power.output_capacitance"]},
        "supervisor_margins": {"value": {**_group(rows, "U50 (senses 1V0, drives U23 EN) and U51 (senses 1V8, drives the U25 enable net): release level at the tolerance against the lowest final rail less the ripple bound (V), and the delays after a dip (ms)",
                                                 ("seq02_",)),
                                         "after_dip": _group(rows, "supervisor delay counted again after a 12 V dip, from SEQ-06", ("seq06_cfg_len", "seq06_sup_", "seq06_release_"))},
                               "unit": "V, ms (per row)", "case": "typical thresholds; worst = threshold and hysteresis at tolerance against the power.yaml minimum rail less the sense-pin ripple bound", "placeholder": True,
                               "depends_on": ["power.rail_setpoints", "supply_noise.pin_ripple"]},
        "power_down": {"value": _group(rows, "fall time of each rail to 20 mV (ms), fall order as the lead (ms) of the rail that should fall last, OUT above IN on each regulator (V and mA), ADJ below ground on U22 to U24 (V), the node left charged after the run",
                                       ("seq03_",)), "unit": "ms, V, mA (per row)", "case": "typical: adapter unplugged, typical parts at 12.0 V; worst corner per row (wall switch-off 100 to 2200 uF, loads and assumed paths at their bounds)", "placeholder": False,
                       "depends_on": ["power.rail_setpoints", "power.rail_load_current", "power.input_capacitance", "power.output_capacitance"]},
        "cross_rail_compliance": {"value": {**_group(rows, "level difference (V) between the driving rail and the receiving pin's rail, maximum over the run, against the receiving pin's rating beyond its own rail; `_up` is the power-up, `_down` the 12 V removal", ("seq04_",)),
                                            "usb_back_power": _group(rows, "USB plugged in with 12 V off: the path through R82 and R83 to U33 BCBUS7, the pin level, the current into 3V3D through an assumed clamp, DP and DM", ("seq05_",))},
                                  "unit": "V, mA (per row)", "case": "typical rails; worst = the corner of the run that gives the largest level difference", "placeholder": False,
                                  "depends_on": ["power.rail_setpoints", "thermal.fpga_junction"]},
        "dip_and_restart": {"value": _group(rows, "a short 12 V dip and off-on into charged rails: ramps and overshoot after the restart, the FPGA power-on reset, the final state against the state before the dip", ("seq06_",), skip=seq06_super), "unit": "ms, V, mV (per row)",
                            "case": "typical parts at 12.0 V; worst corner per row (dip length 10 us to 1 s, cable switch or adapter dropout)", "placeholder": False,
                            "depends_on": ["power.rail_setpoints", "power.input_capacitance", "power.output_capacitance"]},
        "safe_powered_states": {"value": states(data), "unit": "verdict per state", "case": "static state as built or on a bench supply, at the typical and at the worst (rated-bound) rails; entry, leave, dip and USB verdicts in judged_from", "placeholder": True,
                                "depends_on": ["power.rail_setpoints", "power.rail_load_current", "thermal.fpga_junction", "supply_noise.pin_ripple"]},
    }
    for k, v in q.items():
        v["validity_range"] = VALID[k].format(n=q["safe_powered_states"]["value"]["n_states"]) if k == "safe_powered_states" else VALID[k]
    return q


def main() -> int:
    data = _load()
    qs = quantities(data)
    files = sorted((HERE / "models").glob("*.py")) + [HERE / "publish.py", HERE / "survey.py", HERE / "views.py", HERE / "inputs.py", SURVEY_JSON]
    out = HO.write_handover("sequencing", producer=PRODUCER, producer_hash_val=HO.producer_hash(files), quantities=qs, consumes=["power", "thermal", "supply_noise"])
    print(f"wrote {out.relative_to(ROOT)} ({len(qs)} quantities)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
