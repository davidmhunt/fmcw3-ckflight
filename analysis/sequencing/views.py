"""Rows of `analysis/sequencing/` (`brd-03`: SEQ-01 to SEQ-07): model output turned into survey rows and the `coverage.yaml` text.

Every number comes from a model's own output (`models/*.py`); nothing is typed here except limits that no model owns, each with its sheet page or requirement in `limit_kind`. `META` is the
human-facing text of each row; `coverage_yaml()` writes `coverage.yaml` from it (`survey.py --coverage`) and a test keeps the committed file equal to it.

A row is flagged (`needs_depth`) when its margin is under 10 % of the limit (or 3 dB), when it is out of range, or when no model backs it; a flagged row carries a finding from `spec/findings.yaml`.
"""
from __future__ import annotations

import re
from typing import Any

from analysis.sequencing import parts_seq as P


def _r(x, n: int = 9):
    return None if x is None else float(f"{float(x):.{n}g}")


def _judge(unit: str, margin: float, limit: float, role: str, ltype: str):
    """`limit` is the value the margin is a share of: the limit itself, or the width of a band."""
    db = unit.startswith("dB")
    rel = None if db or not limit else 100.0 * margin / abs(limit)
    if role == "reference":
        if ltype == "min":
            return ("Below reference minimum" if margin < 0 else "Above reference minimum"), margin < 0, rel
        return ("Above reference floor" if margin < 0 else "Below reference floor"), margin < 0, rel
    if margin < 0:
        return "Gap", True, rel
    tight = margin < 3.0 if db else (rel is not None and rel < 10.0)
    if not db and not limit:                      # a limit of zero (a count that must be 0): no percentage, so tools/coverage.py flags the row and it names its deep dive
        return "Meets", True, rel
    return ("Marginal" if tight else "Meets"), tight, rel


class Rows:
    """Collects the survey rows and the coverage META of one build."""

    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.meta: list[dict[str, Any]] = []
        self.claimed: set = set()

    def add(self, rid, ev, what, unit, typ, worst, corner, *, parts=(), nets=(), also=None, limit=None, ltype="max", kind="", role="limit", finding="", digits=2, method="simulated",
            reason="", ood="", info="", note="", uses=(), placeholder=False, answers=None, limit_note="", deep_dive=""):
        worst = typ if worst is None else worst
        dup = [x for x in parts if x in self.claimed]            # a part or net is the primary subject of one row; later rows name it under `also`
        parts = [x for x in parts if x not in self.claimed]
        self.claimed.update(parts)
        dupn = [x for x in nets if ("net", x) in self.claimed]
        nets = [x for x in nets if ("net", x) not in self.claimed]
        self.claimed.update(("net", x) for x in nets)
        if dup:
            also = {**(also or {}), "parts": sorted(set((also or {}).get("parts", [])) | set(dup))}
        if dupn:
            also = {**(also or {}), "nets": sorted(set((also or {}).get("nets", [])) | set(dupn))}
        if not parts and not nets and not also:
            also = {"parts": ["U30"]}
        lim_hi = None
        if ltype == "band":
            limit, lim_hi = limit
        row = {"id": rid, "typ": _r(typ), "worst": _r(worst), "corner": corner, "unit": unit, "limit": _r(limit), "limit_hi": _r(lim_hi), "limit_type": ltype if limit is not None else "",
               "limit_role": role, "limit_kind": kind, "margin": None, "status": info or "Information", "needs_depth": False, "finding": finding, "note": note,
               "out_of_range": ood, "reason": reason, "method": method, "uses_handover": list(uses), "placeholder": placeholder}
        if limit is not None and typ is not None:
            if ltype == "band":
                margin = min(float(worst) - float(limit), float(lim_hi) - float(worst))
            else:
                margin = (float(worst) - float(limit)) if ltype == "min" else (float(limit) - float(worst))
            status, flagged, _ = _judge(unit, margin, float(lim_hi) - float(limit) if ltype == "band" else float(limit), role, ltype)
            row.update(margin=_r(margin), status=status, needs_depth=flagged or bool(ood))
        elif ood:
            row["needs_depth"] = True
        if (row["needs_depth"] or method == "not evaluated") and not finding and not deep_dive:
            raise ValueError(f"{rid}: flagged with no finding")
        self.rows[rid] = row
        self.meta.append({"id": rid, "answers": answers or ev, "what": what, "parts": list(parts), "nets": list(nets), "also": also or {}, "unit": unit, "digits": digits,
                          "limit_type": ltype if limit is not None else "", "limit_role": role, "limit_kind": kind, "finding": finding, "method": method,
                          "info": info, "out_of_range": ood, "reason": reason, "has_result": typ is not None, "limit_note": limit_note, **({"deep_dive": deep_dive} if deep_dive else {})})


def build_summary(rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {"total_rows": len(rows), "flagged_rows": sum(1 for r in rows.values() if r["needs_depth"]),
            "by_status": {s: sum(1 for r in rows.values() if r["status"] == s) for s in sorted({r["status"] for r in rows.values()})}}


def build_rows(a: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """The rows of every analysis present in `a` (an analysis that is not built yet adds none)."""
    R = Rows()
    if "powerup" in a:
        _powerup(R, a["powerup"])
    if "supervisors" in a:
        _supervisors(R, a["supervisors"])
    if "removal" in a:
        _removal(R, a["removal"])
    if "cross_rail" in a:
        _cross_rail(R, a["cross_rail"])
    if "usb_backpower" in a:
        _usb(R, a["usb_backpower"])
    if "dip" in a:
        _dip(R, a["dip"])
    if all(k in a for k in ("powerup", "supervisors", "removal", "cross_rail", "usb_backpower", "dip")):
        from analysis.sequencing.models import states as ST
        a["states"] = ST.analyse(R.rows, a["removal"]["summary"])
        _states(R, a["states"])
    return R.rows, R.meta


P_FP_VCCO2AUX, P_VCCINT_ABS, P_VCCAUX_ABS, P_VCCO_ABS = P.FP_VCCO2AUX_V, P.FP_VCCINT_ABS_V, P.FP_VCCAUX_ABS_V, P.FP_VCCO_ABS_V
P_ADC_VDD_ABS, P_LP_OS, P_LD_EN_HIGH = P.ADC_VDD_ABS_V, P.LP_OS_START, P.LD_EN_HIGH_MIN_V

EXCLUDED: dict[str, Any] = {"parts": "listed in the subject only for the nets they touch; no sequencing result of its own", "nets": []}


SEQ01_MODEL = ("a behavioural model built from the datasheet curves and timing (analysis/_shared/sim/spice/regulators_seq.lib), the board's own dividers, bypass capacitors, loads and capacitance around it; "
               "no vendor model (none for the ST LD39200 is on file, P36; no TI PSpice model is used, not approved)")
FP_RAMP = ("amd-ds181-artix7-datasheet p9 Table 7, ramp time from GND to 90 % of the rail: 0.2 ms minimum, 50 ms maximum. Read here as 1 % to 90 % of the rail's own final value (the sheet gives no start point other than GND)")
OVERSHOOT_NOTE = ("the model has no overshoot mechanism (every rail rises monotonically by construction) and the sheets of U17 to U19 and the LD39200 give no start-up overshoot figure (the LP5907's 5 % is on ti-lp5907-datasheet p6, "
                  "stated for VIN = VOUT + 1 V and COUT 0.7 to 10 uF, the board runs 3.8 V in for 3.0 V out and 7.3 uF at the minimum), so the simulated value is the model's, not the part's")


def _ms(x):
    return None if x is None else x * 1e3


def _powerup(R: Rows, p: dict[str, Any]) -> None:
    """SEQ-01: ramps, overshoot, order and settling of the rails over the corners of `models/powerup.py`."""
    from analysis.sequencing.models import powerup as PU
    S = p["summary"]
    cname = lambda k: f"{k}: {p['corners'][k]['note']}"      # noqa: E731
    base = "ngspice transient from zero volts (every node 0 V at t = 0), " + SEQ01_MODEL
    nets = {"1V0": "/1V0", "1V8": "/1V8", "3V3D": "/3V3D", "3V8": "/3V8", "5V6": "/power/5V6", "10V": "/10V", "5V": "/5V", "3V3A": "/3V3A", "3V0": "/3V0", "ADC_3V0": "/fpga/adc/3V0"}
    divr = {"1V0": ["R32", "R33"], "3V8": ["R34", "R35"], "5V6": ["R36", "R37"], "10V": ["R306", "R307"], "5V": ["R43", "R44"], "1V8": ["R45", "R46"], "3V3A": ["R47", "R48"]}
    fbnet = {"1V0": "Net-(U17-FB)", "3V8": "Net-(U18-FB)", "5V6": "Net-(U19-FB)", "10V": "Net-(U21-FB)"}
    regs = {"1V0": "U17", "3V8": "U18", "5V6": "U19", "10V": "U21", "5V": "U22", "1V8": "U23", "3V3A": "U24", "3V3D": "U25", "3V0": "U20", "ADC_3V0": "U39"}
    for rail in PU.FPGA_RAILS:
        r = S["rails"][rail]
        who = f"{PU.FPGA_RAILS[rail]} on {nets[rail]} from {regs[rail]}"
        mx = {"1V8": "P3", "1V0": "", "3V3D": ""}[rail]
        R.add(f"seq01_ramp_max_{rail.lower()}", "SEQ-01", f"{who}: slowest ramp from 1 % to 90 % of the final value over the corners; {base}", "ms", _ms(r["ramp_typ"]), _ms(r["ramp_max"]), cname(r["ramp_max_corner"]),
              parts=[regs[rail]], nets=[nets[rail]], limit=_ms(P.FP_RAMP_MAX_S), ltype="max", kind=FP_RAMP + " (REQ-06, spec/limits.yaml: no entry for the ramp; the sheet is the limit)", finding=mx, digits=1, uses=["power"],
              note=f"10 % to 90 % scaled to 0 to 100 %: typical {_ms(r['ramp10_typ']):.1f} ms, worst {_ms(r['ramp10_max']):.1f} ms")
        mn = {"3V3D": "P23"}.get(rail, "")
        R.add(f"seq01_ramp_min_{rail.lower()}", "SEQ-01", f"{who}: fastest ramp from 1 % to 90 % of the final value over the corners; {base}", "ms", _ms(r["ramp_typ"]), _ms(r["ramp_min"]), cname(r["ramp_min_corner"]),
              parts=[], nets=[], also={"parts": [regs[rail]], "nets": [nets[rail]]}, limit=_ms(P.FP_RAMP_MIN_S), ltype="min", kind=FP_RAMP, finding=mn, digits=3, uses=["power"])
    o = S["order"]
    R.add("seq01_order_aux", "SEQ-01", f"FPGA power-on order, VCCAUX (1V8) after VCCINT and VCCBRAM (1V0): the ratio of the two rails' 90 % times (above 1 is the recommended order; the smallest gap over the corners is {_ms(o['aux_after_int']['min']):.1f} ms, typical {_ms(o['aux_after_int']['typ']):.1f} ms); " + base, "x", o["aux_after_int"]["ratio_typ"],
          o["aux_after_int"]["ratio_min"], cname(o["aux_after_int"]["ratio_min_corner"]), also={"parts": ["U17", "U23", "U50"]}, limit=1.0, ltype="min", role="reference",
          kind="amd-ds181-artix7-datasheet p8 Power-On/Off Sequencing: recommended order VCCINT, VCCBRAM, VCCAUX, VCCO for the lowest current and 3-stated I/O; a recommendation, no failure is stated for another order", digits=2, uses=["power"])
    R.add("seq01_order_vcco", "SEQ-01", f"FPGA power-on order, VCCO (3V3D) after VCCAUX (1V8): the ratio of the two rails' 90 % times (above 1 is the recommended order; the smallest gap over the corners is {_ms(o['vcco_after_aux']['min']):.1f} ms, typical {_ms(o['vcco_after_aux']['typ']):.1f} ms); " + base, "x", o["vcco_after_aux"]["ratio_typ"],
          o["vcco_after_aux"]["ratio_min"], cname(o["vcco_after_aux"]["ratio_min_corner"]), also={"parts": ["U25", "U51"]}, limit=1.0, ltype="min", role="reference",
          kind="amd-ds181-artix7-datasheet p8 Power-On/Off Sequencing: recommended order VCCINT, VCCBRAM, VCCAUX, VCCO; a recommendation, no failure is stated for another order", digits=2, uses=["power"])
    v = S["vcco_minus_vccaux"]
    R.add("seq01_vcco_aux", "SEQ-01", f"FPGA VCCO (3V3D) above VCCAUX (1V8) during power-up: the largest difference over the corners (time above 2.625 V: {v['time_over_s'] * 1e3:.1f} ms); " + base, "V", v["typ"], v["worst"], cname(v["corner"]),
          also={"nets": ["/3V3D", "/1V8"]}, limit=P_FP_VCCO2AUX, ltype="max", kind="amd-ds181-artix7-datasheet p8: VCCO - VCCAUX must not exceed 2.625 V for longer than TVCCO2VCCAUX (p9 Table 7: 800 ms at 85 C, 500 ms at 100 C, 300 ms at 125 C per power cycle)",
          digits=3, uses=["power", "thermal"])
    for rail, lab in (("1V0", "VCCINT and VCCBRAM"), ("1V8", "VCCAUX"), ("3V3D", "VCCO"), ("ADC_3V0", "LTC2292 U8 VDD")):
        r = S["rails"][rail]
        absmax = {"1V0": P_VCCINT_ABS, "1V8": P_VCCAUX_ABS, "3V3D": P_VCCO_ABS, "ADC_3V0": P_ADC_VDD_ABS}[rail]
        sheet = rail == "ADC_3V0"
        worst = max(r["overshoot_max_v"], P_LP_OS * r["final_hi"]) if sheet else r["overshoot_max_v"]
        sheet_txt = (f"; the worst value is the LP5907's stated start-up overshoot, {P_LP_OS * 100:.0f} % of the highest final value, not the model's" if sheet else "")
        src = {"1V0": "amd-ds181-artix7-datasheet p1 Table 1 VCCINT", "1V8": "amd-ds181-artix7-datasheet p1 Table 1 VCCAUX", "3V3D": "amd-ds181-artix7-datasheet p1 Table 1 VCCO (HR banks)",
               "ADC_3V0": "adi-ltc2293-2292-2291-datasheet p2 Absolute Maximum Ratings, VDD 4 V"}[rail]
        R.add(f"seq01_os_{rail.lower()}", "SEQ-01", f"{lab} on {nets[rail]} from {regs[rail]}: start-up overshoot above the final value, worst over the corners{sheet_txt}; {base}", "mV", r["overshoot_typ_v"] * 1e3, worst * 1e3,
              cname(r["overshoot_max_corner"]), parts=[], nets=[], also={"parts": [regs[rail]], "nets": [nets[rail]]}, limit=(absmax - r["final_hi"]) * 1e3, ltype="max",
              kind=f"headroom from the highest final value of the tolerance corners ({r['final_hi']:.3f} V) to the absolute maximum {absmax} V ({src})", finding="SQ1", digits=1, ood=OVERSHOOT_NOTE, uses=["power"])
    for rail, lab in (("3V3A", "U45 and PLL U1 AVDD"), ("3V8", "the 3V8 rail"), ("5V6", "the 5V6 rail"), ("10V", "the 10V tune rail"), ("5V", "the 5V rail"), ("3V0", "the 3V0 rail"), ("ADC_3V0", "LTC2292 U8 VDD")):
        r = S["rails"][rail]
        R.add(f"seq01_ramp_{rail.lower()}", "SEQ-01", f"{lab} on {nets[rail]} from {regs[rail]}: ramp from 1 % to 90 % of the final value, slowest over the corners; {base}", "ms", _ms(r["ramp_typ"]), _ms(r["ramp_max"]), cname(r["ramp_max_corner"]),
              parts=([regs[rail]] if rail not in ("ADC_3V0",) else []) + (["C95"] if rail == "10V" else []), nets=[nets[rail]] + (["Net-(U21-NR{slash}SS)"] if rail == "10V" else []),
              also={"parts": [regs[rail]]} if rail == "ADC_3V0" else None, info="Information", digits=2, uses=["power"],
              limit_note="limit: none on file for this rail (no sequencing or ramp requirement in the sheet of the parts it feeds); the order against the other rails is the next rows")
    od = S["order"]["ovdd_after_vdd"]
    R.add("seq01_order_adc", "SEQ-01", "ADC supplies: the time OVDD (3V3D, shared with the FPGA VCCO) reaches 90 % after VDD (ADC_3V0), largest over the corners; " + base, "ms", _ms(od["typ"]), _ms(od["max"]), cname(od["max_corner"]),
          parts=["U39"], also={"parts": ["U25"], "nets": ["/3V3D"]}, info="Information", digits=1, uses=["power"],
          limit_note="limit: none on file (the LTC2292 sheet states no supply order; its absolute maximum table is headed OVDD = VDD, adi-ltc2293-2292-2291-datasheet p2); what the lead does to the converter pins is SEQ-04 (P24, P29)")
    ld = S["lead_3v3a"]
    lead_ood = (f"the lead is the difference of the two rails' 10 % crossings, and those occur with 3V8 at {ld['v3v8_3v3a_min']:.2f} to {ld['v3v8_3v3a_max']:.2f} V (3V3A, U24 LD39200) and {ld['v3v8_adc_min']:.2f} to {ld['v3v8_adc_max']:.2f} V (ADC_3V0, U39 LP5907) over the {ld['n']} corners: "
                f"{ld['n_adc_in_range']} corners have U39 at or above the LP5907's minimum input {ld['gate_lp_v']:g} V (ti-lp5907-datasheet p4 5.3) and {ld['n_3v3a_in_range']} have U24 at or above the LD39200's {ld['gate_ld_v']:g} V (st-ld39200-datasheet p7: enable thresholds specified for 1.25 V < VIN); "
                f"{ld['n_in_range']} corners have both in range. Below its minimum input a regulator's enable threshold and start are not specified, so the lead (including the {_ms(ld['max']):.2f} ms worst, with 3V8 at {ld['v3v8_at_max_corner']['3V3A']:.2f} V for U24 and {ld['v3v8_at_max_corner']['ADC_3V0']:.2f} V for U39) is the behavioural model's, not a specified value; "
                "what the lead does to the converter's pins in the specified range is row seq04_adc_analog_up (its value is the running state at the rated-bound rails, the states table's worst set; the largest power-up run value in the specified range is stated on that row beside it, and the raw value over the whole run, below the regulators' minimum input, is flagged and not used)")
    R.add("seq01_lead_3v3a", "SEQ-01", "As built, U24 (3V3A) against U39 (ADC_3V0): the time 3V3A passes 10 % ahead of ADC_3V0 (positive: 3V3A first), largest over the corners; both LDOs are enabled from 3V8 and only the enable thresholds differ (LD39200 0.5 to 1.2 V, LP5907 0.4 to 1.2 V); " + base,
          "ms", _ms(ld["typ"]), _ms(ld["max"]), cname(ld["max_corner"]), parts=["U24"], nets=["/3V3A"], info="Information", finding="N6", digits=2, uses=["power"], ood=lead_ood,
          limit_note="limit: none on file; N6 is judged on the board as built (U24 and U23 enable from 3V8, not from 3V0): the lead is the cause of the analog pin level difference of SEQ-04, whose in-range value is the one to read")
    e = S["enable"]
    R.add("seq01_u23_release", "SEQ-01", "U50 releases RESET (U23 EN) after 1V0 passes its release level and the 20 ms reset delay; latest over the corners; " + base, "ms", _ms(e["t_en_typ"]), _ms(e["t_en_max"]), cname(e["t_en_max_corner"]),
          parts=["U50", "R308"], nets=["Net-(U23-EN)"], info="Information", digits=1, uses=["power"], limit_note="limit: none (an event time); the 1V8 ramp that follows it is seq01_ramp_max_1v8")
    R.add("seq01_u25_enable", "SEQ-01", "U51 releases RESET after 1V8 passes its release level and the 20 ms delay, with the U23 power-good (0.92 x VOUT) already high: U25 EN (the shared net) rises; latest over the corners; " + base, "ms", _ms(e["t_pg_typ"]),
          _ms(e["t_pg_max"]), cname(e["t_pg_max_corner"]), parts=["U51", "R104"], nets=["Net-(U23-PG)"], info="Information", digits=1, uses=["power"], limit_note="limit: none (an event time); the 3V3D ramp that follows it is seq01_ramp_max_3v3d")
    R.add("seq01_en_por", "SEQ-01", "U23 EN while U50 cannot yet hold RESET low (3V8 below VPOR, 0.8 V maximum, RESET undefined and R308 pulls EN up with 3V8): highest EN voltage before the release; " + base, "V", e["en_early_typ"], e["en_early_max"],
          cname(e["en_early_corner"]), also={"parts": ["U23", "U50", "R308"], "nets": ["Net-(U23-EN)"]}, limit=P_LD_EN_HIGH, ltype="max",
          kind="st-ld39200-datasheet p7 Table 5: enable high 1.2 V minimum (an EN below it may or may not enable; low is 0.5 V maximum, p7)", finding="SQ2", digits=3, uses=["power"],
          ood="EN reaches 0.80 V, above the 0.5 V that guarantees a disabled output, so U23 may start before U50 asserts RESET: a false start of 1V8 (see seq01_false_start_1v8); the sheet gives no VPOR typical and no EN threshold between 0.5 and 1.2 V")
    f = S["rails"]["1V8"]
    R.add("seq01_false_start_1v8", "SEQ-01", "1V8 (VCCAUX) false start before the real ramp: the highest 1V8 voltage reached before its final monotonic ramp, over the corners (the EN window of seq01_en_por at the LD39200's lowest enable threshold); " + base, "mV",
          f["false_typ_v"] * 1e3, f["false_max_v"] * 1e3, cname(f["false_max_corner"]), also={"parts": ["U23"], "nets": ["/1V8"]}, info="Information", finding="SQ2", digits=0, uses=["power"],
          limit_note="limit: none on file (DS181 states no limit on a rail that rises and falls back below its first volt); the bypass capacitor C97 keeps part of its charge, so the real ramp that follows starts faster than from zero (the 1V8 minimum ramp row)")
    st = S["start"]
    R.add("seq01_start_12v", "SEQ-01", "U17 to U19 start when the 12 V rail passes their VIN UVLO (3.89 V typical, 4.5 V maximum, ti-lmr51420-datasheet p5): the time 1V0 passes 1 %, latest over the corners (the plug-in time of the corner sets it: A-PLUG); " + base, "ms",
          _ms(st["typ"]), _ms(st["max"]), cname(st["max_corner"]), parts=["U17", "U18", "U19"], nets=["/power/12V"], info="Information", digits=2, uses=["power"], limit_note="limit: none (an event time); " + p["plug"])
    for ref, t in p["adj_tau"].items():
        rail = {"U21": "10V", "U22": "5V", "U23": "1V8", "U24": "3V3A"}[ref]
        net = {"U21": "Net-(U21-FB)", "U22": "Net-(U22-ADJ)", "U23": "Net-(U23-ADJ)", "U24": "Net-(U24-ADJ)"}[ref]
        what = (f"{ref} ({rail}): time constant of {t['top']} x {t['cap']} (the capacitor across the top resistor of the divider), which sets the slow rise of the output after the enable: "
                f"typical nominal parts, worst the slow side (resistor +1 %, capacitor +10 %); the 90 % time of the rail is about 2.2 to 2.4 times it") if ref != "U21" else \
               (f"U21 (10V): the divider's bypass capacitor C309 across R306 gives a time constant {t['top']} x {t['cap']}; the output's own soft start is the NR/SS capacitor C95 (seq01_ramp_10v)")
        R.add(f"seq01_tau_{ref.lower()}", "SEQ-01", what, "ms", _ms(t["typ_s"]), _ms(t["slow_s"]), "slow side: resistor +1 % (UNI-ROYAL 0402WGF, F = 1 %), capacitor +10 % (CL05A474KP5NNNC X5R, +-10 %), no bias loss" if ref != "U21" else
              "slow side: resistor +1 %, capacitor +10 %", parts=[t["top"], t["cap"]], nets=[net], info="Information", digits=2, uses=[],
              limit_note="limit: none (an input of the ramp rows); the sheet does not state the resistor behind Figure 24 (st-ld39200-datasheet p13: 470 nF, 3.3 V out, 56.4 ms to 90 %), so the figure checks the form, not the value: 56 kohm would reproduce it")
    for rail in PU.RAILS:
        r = S["rails"][rail]
        R.add(f"seq01_final_{rail.lower()}", "SEQ-01", f"{rail} on {nets[rail]}: settles to its set point; the smallest distance of the final value from the edges of the power hand-over's rated-bound band over the typical and the two tolerance corners "
              f"(typical final {r['final_typ']:.4f} V against the hand-over's {r['nominal']:.4f} V); every run's last 5 % stays within 0.1 % of its final value: {'yes' if r['settled'] else 'NO'}; " + base, "mV", r["inside_typ"] * 1e3, r["inside_worst"] * 1e3,
              cname(r["inside_corner"]), parts=divr.get(rail, []), nets=[fbnet[rail]] if rail in fbnet else [], also={"parts": [regs[rail]], "nets": [nets[rail]]}, limit=-0.2, ltype="min",
              kind="power.yaml rail_setpoints rated_bound band edge (the distance is negative outside); -0.2 mV allows the regulator model's own loop error (GM 1e4: load current / GM, 0.05 mV at 0.5 A)", digits=1, uses=["power"])




def _supervisors(R: Rows, s: dict[str, Any]) -> None:
    """SEQ-02: the lowest final rail less the sense-pin ripple bound against the highest release level of each supervisor, for the two cases of the power hand-over (each at the sheet's accuracy for its own temperature condition)."""
    for ref, u in s["units"].items():
        rip = u["ripple"]
        rail = u["rail"]
        d = rip["detail"]
        for case, tag in (("rated_bound", ""), ("ambient", "_ambient")):
            c = u["cases"][case]
            lv = c["levels"]
            finding = "P26" if ref == "U51" else ""
            what = (f"{ref} ({'TPS3808G18' if ref == 'U51' else 'TPS3808G09'}, VIT {u['vit']:g} V), SENSE on {u['net']} ({rail}), drives {u['drives']}: the lowest final {rail} ({case.replace('_', '-')} case of the power hand-over, "
                    f"{c['rail_min_v']:.6f} V) less the stated sense-pin ripple bound ({rip['worst_uv']:.2f} uV: {rip['family']}; {rip['part']} inductor ripple {d['di_max_a'] * 1e3:.1f} mA at {d['fsw_hz'] / 1e3:g} kHz over its minimum output capacitance {d['c_min_f'] * 1e6:.1f} uF and ESR {d['esr_ohm'] * 1e3:.2f} mohm, "
                    f"entry {rip['entry']}; supply_noise.yaml publishes none for this pin) "
                    f"against the highest release level {lv['max']:.6f} V = VIT x (1 + {c['tol'] * 100:g} %) x (1 + {P.SUP_VHYS_MAX * 100:g} % hysteresis), the sheet's VIT accuracy {c['tol_txt']} at the condition of this case; typical row value is the nominal {rail} against the typical level "
                    f"{lv['typ']:.6f} V (VIT x (1 + {P.SUP_VHYS_TYP * 100:g} %)); calculated from the sheet and the hand-over, a TI part with no TI PSpice model (not approved)")
            R.add(f"seq02_{ref.lower()}_release{tag}", "SEQ-02", what, "V", u["typ_rail_v"], c["rail_low_v"], f"{case.replace('_', '-')} minimum {rail}, highest release level (VIT +{c['tol'] * 100:g} %, hysteresis 2.5 %), ripple at the stated bound",
                  parts=[ref] if tag == "" else [], nets=[u["net"]] if tag == "" else [], also={"parts": [ref], "nets": [u["net"]]} if tag else None, limit=lv["max"], ltype="min", finding=finding, digits=4, uses=["power", "supply_noise"], method="calculated", placeholder=True,
                  kind="highest release level of the sheet (ti-tps3808-datasheet p6 6.5: VIT accuracy " + c["tol_txt"] + ", VHYS 2.5 % maximum); the rail must clear it for RESET to release (REQ-06: no entry in spec/limits.yaml, the sheet is the limit)",
                  limit_note=("the ripple at this pin is a calculated bound, not a published value (flagged in `missing()`); " + (f"the rail minimum is the power hand-over's {case.replace('_', '-')} case " + ("(dividers at their 155 C rating)" if case == "rated_bound" else "(0 to 70 C ambient)"))))


SEQ03_MODEL = ("ngspice transient: the board runs from zero volts to its operating point (checked, row seq03_start_op), 12 V is removed at 0.6 s; the behavioural blocks of analysis/_shared/sim/spice/regulators_seq.lib built "
               "from the datasheet curves and timing, no vendor model (none for the ST LD39200 is on file, P36; no TI PSpice model is used, not approved)")
SEQ03_PA = ("PA state: every corner is run twice, with the PA on (PA_EN high, the ramp state of the firmware: the PA draws its current from 5V, power.yaml u14_vcc, A-PA) and with the PA off (corner suffix _pa0: idle, PA_EN low, the PA draws its 8 uA shutdown current, "
            "qorvo-qpa9501-datasheet p2, taken as 0, and 5V carries the mixer's current alone); 'every removal' in these rows and findings means a removal in either state, and the typical corner is the PA-on one")
REG_OF = {"1V0": "U17", "3V8": "U18", "5V6": "U19", "10V": "U21", "5V": "U22", "1V8": "U23", "3V3A": "U24", "3V3D": "U25", "3V0": "U20", "ADC_3V0": "U39"}
NETS_OF = {"1V0": "/1V0", "1V8": "/1V8", "3V3D": "/3V3D", "3V8": "/3V8", "5V6": "/power/5V6", "10V": "/10V", "5V": "/5V", "3V3A": "/3V3A", "3V0": "/3V0", "ADC_3V0": "/fpga/adc/3V0"}
OI_SRC = {"U21": ("ti-tps7a49-datasheet p5 6.1: OUT pin to IN pin -36 to +0.3 V absolute maximum", P.TPS_OUT_IN_ABS_MAX_V), "U20": ("ti-lp5907-datasheet p4 5.1 note (2): abs max VOUT is the lesser of VIN + 0.3 V or 6 V", P.LP_OUT_IN_ABS_V),
          "U39": ("ti-lp5907-datasheet p4 5.1 note (2): abs max VOUT is the lesser of VIN + 0.3 V or 6 V", P.LP_OUT_IN_ABS_V)}
ASSUMED_PATH = {"U17": "the high-side switch and inductor (U17, LMR51420: the sheet gives no OUT-to-IN rating and no path)", "U18": "the high-side switch and inductor (U18, LMR51420)", "U19": "the high-side switch and inductor (U19, LMR51420)",
                "U21": "the pass device's body diode (U21, TPS7A4901: the sheet states no reverse current and its block diagram shows only a pass device, p12)", "U20": "the pass device's body diode (U20, LP5907)", "U39": "the pass device's body diode (U39, LP5907)"}
INV_IN = {"U17": ("12V", "1V0"), "U18": ("12V", "3V8"), "U19": ("12V", "5V6"), "U21": ("12V", "10V"), "U20": ("3V8", "3V0"), "U39": ("3V8", "ADC_3V0"), "U22": ("5V6", "5V"), "U23": ("3V8", "1V8"), "U24": ("3V8", "3V3A"), "U25": ("3V8", "3V3D")}


def _cause_txt(rail: str, cs: list) -> str:
    """Why a rail is still charged at the end of a removal run, from the corner models (`models/removal.py` hold_cause)."""
    from analysis.sequencing.models import removal as RM
    causes = {RM.hold_cause(k, rail) for k, _ in cs}
    if causes == {"own_charge"}:
        return "its own charge (the load stops at its lockout, style h, and nothing else discharges it)"
    if causes == {"node"}:
        return "shared with the 12 V node (row seq03_tail_12v)"
    return "its own charge or the 12 V node, by corner"


def _removal(R: Rows, p: dict[str, Any]) -> None:
    """SEQ-03: 12 V removal from the running state, corners of `models/removal.py`."""
    from analysis.sequencing.models import removal as RM
    S = p["summary"]
    cname = lambda k: f"{k}: {p['corners'][k]['note']}"      # noqa: E731
    base = SEQ03_MODEL + "; " + p["assumptions"]["load"] + "; " + p["assumptions"]["adapter"] + "; " + SEQ03_PA
    pre = S["pre"]
    R.add("seq03_start_op", "SEQ-03", f"Starting point of the removal: the rail furthest from its set-point band at 0.6 s ({pre['worst_rail']}; the 0.1 s before the removal is checked settled to 0.1 %, worst deviation {pre['dev_max'] * 100:.4f} %): the smallest distance of its mean from the edges of the power hand-over's rated-bound band over every corner; " + base,
          "mV", pre["inside_typ"] * 1e3, pre["inside_worst"] * 1e3, cname(pre["corner"]), also={"parts": ["U17", "U18", "U19", "U21", "U20", "U39", "U22", "U23", "U24", "U25"]}, limit=-0.2, ltype="min",
          kind="power.yaml rail_setpoints rated_bound band edge (the distance is negative outside); -0.2 mV allows the regulator model's own loop error (as seq01_final_*)", digits=1, uses=["power"])
    t5, tu = S["t12_5v"], S["t12_uvlo"]
    R.add("seq03_t12_5v", "SEQ-03", "12 V node after the removal: time to fall through 5 V (the unplugged board has only its own capacitance, the wall switch-off the adapter's 100 to 2200 uF behind 0.1 ohm); " + base, "ms", _ms(t5["typ"]), _ms(t5["max"]), cname(t5["max_corner"]),
          nets=["/power/12V"], info="Information", digits=2, uses=["power"],
          limit_note=f"limit: none (an event time); the unplugged board falls through the bucks' falling UVLO ({_ms(tu['typ']):.3f} ms, corner un_typ_r); with the adapter attached the fall takes {_ms(t5['max']):.1f} ms at 2200 uF")
    for rail in RM.RAILS:
        r = S["rails"][rail]
        cause = {"own_charge": "its load stops at its own undervoltage lockout (style h: no load below half the nominal voltage) and nothing else discharges the rail, so it keeps its own charge (its input is already gone)",
                 "node": "the 10V rail shares its charge with the 12 V node, which the adapter capacitance or the held loads keep up (row seq03_tail_12v)", "other": "no discharge path"}
        by = {}
        for k in r["never"]:
            by.setdefault(r["never_cause"][k], []).append(k)
        nv = ("; it does not fall below 10 % within the run in " + len(r["never"]).__str__() + " corner(s): " + "; ".join(f"{', '.join(v)}: {cause[c]}" for c, v in by.items())) if r["never"] else ""
        R.add(f"seq03_fall_{rail.lower()}", "SEQ-03", f"{rail} on {NETS_OF[rail]} from {REG_OF[rail]}: time from the removal to the last fall through 10 % of the rail's set point, slowest over the corners (typical: unplugged, resistive loads){nv}; " + base, "ms", _ms(r["t10_typ"]), _ms(r["t10_max"]),
              cname(r["t10_max_corner"]), parts=[REG_OF[rail]], nets=[NETS_OF[rail]], info="Information", digits=2, uses=["power"], limit_note="limit: none (the order against the other rails is the next rows)")
    o = S["order"]
    for rid, key, what, a, b in (("seq03_order_int", "int_after_aux", "VCCINT (1V0) falls after VCCAUX (1V8)", "1V8", "1V0"), ("seq03_order_aux", "aux_after_vcco", "VCCAUX (1V8) falls after VCCO (3V3D)", "3V3D", "1V8")):
        g = o[key]
        R.add(rid, "SEQ-03", f"FPGA power-off order, {what}: the time of the 10 % fall of the later rail less that of the earlier (positive is the recommended order, the reverse of the power-on order); {g['n_wrong']} of {g['n']} corners have the wrong order ({g['n_held']} corners are left out: a rail held by a load that stops at its lockout has not fallen to 10 % in 2 s); the smallest gap over the corners "
              f"is {_ms(g['min']):.3f} ms (typical {_ms(g['typ']):.3f} ms); " + base, "ms", _ms(g["typ"]), _ms(g["min"]), cname(g["min_corner"]), also={"parts": ["U17", "U23", "U25", "U50", "U51"]}, limit=0.0, ltype="min", role="reference", finding="P25", digits=3, uses=["power"],
              kind="amd-ds181-artix7-datasheet p8 Power-On/Off Power Supply Sequencing: the recommended power-off sequence is the reverse of the power-on sequence; a recommendation (to hold the I/Os 3-stated and keep the current low), not an absolute rating")
    v = S["vcco_aux"]
    R.add("seq03_vcco_aux", "SEQ-03", f"FPGA VCCO (3V3D) above VCCAUX (1V8) during the removal: the largest difference over the corners (before the removal it is {v['pre_typ']:.3f} V; time above 2.625 V in the worst corner: {v['t_over_max'] * 1e3:.2f} ms, to be added to the power-up time of seq01_vcco_aux: "
          "the sheet allows the time to be shared between power-on and power-off); " + base, "V", v["typ"], v["worst"], cname(v["corner"]), also={"nets": ["/3V3D", "/1V8"]}, limit=P_FP_VCCO2AUX, ltype="max", digits=3, uses=["power", "thermal"],
          kind="amd-ds181-artix7-datasheet p8: VCCO - VCCAUX must not exceed 2.625 V for longer than TVCCO2VCCAUX per power-on/off cycle (p9 Table 7: 800 ms at 85 C, 500 ms at 100 C, 300 ms at 125 C), shared between power-on and power-off", finding="P25" if v["worst"] > 0.9 * P_FP_VCCO2AUX else "")
    for ref, (vin, rail) in INV_IN.items():
        d = S["out_in"][ref]
        lim = OI_SRC.get(ref)
        unrated = lim is None
        pos = d["worst"] > 0.005
        extra = ""
        if ref in RM.PATH_REFS:
            extra = f"; with the assumed OUT-to-IN path ({ASSUMED_PATH[ref]}, corner {d['with_path_corner']}) the difference is held to {d['with_path_max']:.3f} V (row seq03_path_{ref.lower()})"
        elif ref in RM.LD_OUT_IN:
            extra = "; the LD39200 sheet states the reverse current from OUT to IN is blocked in any condition (st-ld39200-datasheet p9 6.5), so the output is left above the input with no path (the model: pass element off)"
        fin = {"U21": "P39"}.get(ref, "SQ3" if ((unrated and pos) or (not unrated and d["worst"] > 0.9 * lim[1])) else "")
        ood = ("no rating on file: the sheet states no limit for OUT above IN (st-ld39200-datasheet p9 6.5 states protection against reverse current, no voltage or current figure; LMR51420 p4 7.1 has no OUT-to-IN entry)" if unrated and pos else "")
        R.add(f"seq03_oi_{ref.lower()}", "SEQ-03", f"{ref} ({vin} in, {rail} out): the largest OUT minus IN over the removal, sheets-only model (no path from OUT to IN); time above 0.3 V in the worst corner {d['t_over_max'] * 1e3:.2f} ms (typical {d['t_over_typ'] * 1e3:.2f} ms){extra}; " + base,
              "V", d["typ"], d["worst"], cname(d["corner"]), parts=[ref] if ref not in ("U17", "U18", "U19", "U21", "U20", "U39", "U22", "U23", "U24", "U25") else [], also={"parts": [ref]}, limit=None if unrated else lim[1], ltype="max",
              kind=("" if unrated else lim[0]), finding=fin, ood=ood, digits=3, uses=["power"], info="" if not unrated else "Information",
              limit_note=("limit: none on file; the value is above zero only when the input falls faster than the output" if unrated else ""))
    for ref in RM.PATH_REFS:
        d = S["paths"][ref]
        fin = "P39" if ref == "U21" else "SQ3"
        R.add(f"seq03_path_{ref.lower()}", "SEQ-03", f"{ref}: current from OUT into IN through an assumed path ({ASSUMED_PATH[ref]}), largest over the corners with the paths present (forward drop 0.45 to 0.65 V at 10 mA, series 0.1 to 1 ohm); time above 1 mA in the worst corner "
              f"{d['t1ma_max'] * 1e3:.2f} ms; " + base, "mA", d["i_typ"] * 1e3, d["i_max"] * 1e3, cname(d["i_corner"]), also={"parts": [ref]}, info="Information", finding=fin, digits=2, uses=["power"],
              ood="the path is not on the sheet and no current rating for it is on file: the row is a bound from an assumed diode, not a datasheet value", limit_note="limit: none on file (A-DIODE: the sheet shows no such path)")
    for ref in RM.ADJ_REFS:
        d = S["adj"][ref]
        rail = {"U22": "5V", "U23": "1V8", "U24": "3V3A"}[ref]
        R.add(f"seq03_adj_{ref.lower()}", "SEQ-03", f"{ref} ({rail}) ADJ pin: the lowest voltage at the pin while the output falls (the bypass capacitor from OUT to ADJ pulls the pin down with the output), sheets-only model: no clamp on ADJ is shown on the sheet; the unclamped bound is -(OUT - 0.5 V) = {d['lower_bound']:.2f} V; "
              f"time below -0.3 V in the worst corner {d['t_below_max'] * 1e3:.2f} ms (typical {d['t_below_typ'] * 1e3:.2f} ms); with an assumed clamp diode from ground (A-CLAMP) the pin stops at {d['clamped_min']:.2f} V (corner {d['clamped_corner']}); " + base, "V", d["typ"], d["worst"],
              cname(d["corner"]), parts=[ref], nets=[{"U22": "Net-(U22-ADJ)", "U23": "Net-(U23-ADJ)", "U24": "Net-(U24-ADJ)"}[ref]], limit=P.LD_ADJ_ABS_MIN_V, ltype="min", finding="P27", digits=2, uses=["power"],
              kind="st-ld39200-datasheet p5 Table 3: VADJ absolute maximum -0.3 to 2 V")
        R.add(f"seq03_adjclamp_{ref.lower()}", "SEQ-03", f"{ref} ADJ pin: current in the assumed clamp from ground, largest over the corners with the paths present (clamp 0.45 to 0.65 V at 10 mA, series 1 to 10 ohm; typical corner un_typ_r_dlo); " + base, "mA", d["clamp_i_typ"] * 1e3,
              d["clamp_i_max"] * 1e3, cname(d["clamp_i_corner"]), also={"parts": [ref]}, info="Information", finding="P27", digits=2, uses=["power"],
              ood="the ADJ clamp is not on the sheet and the sheet gives no current rating for the pin: the row is a bound from an assumed diode", limit_note="limit: none on file (A-CLAMP)")
    f = S["fb_u21"]
    R.add("seq03_fb_u21", "SEQ-03", f"U21 FB pin above its IN pin: the FB pin is held by the 10V divider (about {f['pre']:.2f} V) while 12 V falls: the largest FB minus IN over the removal, sheets-only model; " + base, "V", f["typ"], f["worst"], cname(f["corner"]),
          parts=["R306", "R307", "C309"], nets=["Net-(U21-FB)"], limit=P.TPS_FB_IN_ABS_MAX_V, ltype="max", finding="P39" if f["worst"] > 0.9 * P.TPS_FB_IN_ABS_MAX_V else "", digits=3, uses=["power"], kind="ti-tps7a49-datasheet p5 6.1: FB pin to IN pin -36 to +0.3 V absolute maximum")
    R.add("seq03_nrss_u21", "SEQ-03", "U21 NR/SS pin above its IN pin (C95 holds the soft-start reference, 1.185 V, while IN falls; the sheet limit is NR/SS to IN +0.3 V): not evaluated, the behavioural model has no discharge path for C95 and the sheet shows none", "V", None, None, "", parts=["C95"], nets=["Net-(U21-NR{slash}SS)"],
          method="not evaluated", reason="the TPS7A4901 sheet does not say how C95 discharges when IN falls (no path on the block diagram, p12), so no waveform for the pin can be built; the limit is ti-tps7a49-datasheet p5 6.1 NR/SS pin to IN pin +0.3 V", finding="P39", info="Information")
    fe = S["final"]
    hd = {}
    for k, rr in fe["held"].items():
        for rail, v in rr.items():
            hd.setdefault(rail, []).append((k, v))
    held_ood = "; ".join(f"{rail}: {_cause_txt(rail, cs)} ({', '.join(f'{k} {v:.2f} V' for k, v in cs)})" for rail, cs in hd.items())
    R.add("seq03_final", "SEQ-03", f"Final state of the ten rails at the end of the run (1.4 s after the removal): the largest voltage on any rail over the corners; settled means every rail below 20 mV with a deviation below 20 mV in the last 5 % (stated criterion of this analysis); "
          f"corners not settled: {', '.join(fe['unsettled']) or 'none'}; " + base, "mV", fe["typ"] * 1e3, fe["worst"] * 1e3, cname(fe["corner"]), also={"parts": ["U21", "U18"]}, limit=RM.END_V * 1e3, ltype="max", finding="SQ4", digits=1, uses=["power"],
          kind="settling criterion of this analysis (no requirement or sheet limit): every rail below 20 mV at the end of the run", ood="" if fe["all_settled"] else "not every run settled inside the run, the rails still above 20 mV are: " + held_ood)
    tl = S["tail"]
    R.add("seq03_tail_12v", "SEQ-03", f"12 V node at the end of the run (2 s, 1.4 s after the removal), worst corner: the bucks stop at their UVLO and the 12 V node and the 10V rail are left together at about this level, discharged only by U21's load and the 10V divider "
          f"(first-order decay of the last 20 % of the run, time constant {tl['tau_s']:.1f} s, about {tl['t_to_end_s']:.0f} s to 20 mV; 10V is {tl['v10_end']:.2f} V); the unplugged resistive cases settle in the run; " + base, "V", tl["typ"], tl["worst_v12"], cname(tl["corner"]), parts=[], nets=["/power/12V"], also={"parts": ["U21"]}, info="Information", finding="SQ4", digits=2, uses=["power"],
          ood="did not settle inside the run (stated): the extrapolation is a first-order fit of the last 20 % of the run, not a simulated value", limit_note="limit: none on file")


def _cross_rail(R: Rows, p: dict[str, Any]) -> None:
    """SEQ-04: for every checked cross-rail net, the level difference over the power-up (SEQ-01 runs) and the removal (SEQ-03 runs) against the receiving pin's limit."""
    from analysis.sequencing.models import cross_rail as CR
    n = p["counts"]
    base = (f"level difference over time from the stored ngspice runs of SEQ-01 ({n['up']} corners from zero volts) and SEQ-03 (the 12 V removal, sheets-only model, {n['down']} corners: {n['down_pa_on']} with the PA on and {n['down_pa_off']} with the PA off, _pa0), maximum of the full run; " + p["assumption"])
    ph_txt = {"up": "power-up (SEQ-01: 12 V rises, 0.1 to 100 ms)", "down": "12 V removal (SEQ-03: from the running state, adapter unplugged or switched off at the wall; the PA on and the PA off)"}
    ph_corner = {"up": lambda k: (f"{k}: the running state at the rated-bound rails (static): driver rail at the highest and receiver rail at the lowest value of the power hand-over's rated-bound band, the worst set of the SEQ-07 states table" if k == CR.RATED_BOUND
                                  else f"{k}: {__import__('analysis.sequencing.models.powerup', fromlist=['CORNERS']).CORNERS[k]['note']}"), "down": lambda k: f"{k}: {__import__('analysis.sequencing.models.removal', fromlist=['CORNERS']).CORNERS[k]['note']}"}
    for c in CR.CHECKS:
        d = p["checks"][c["id"]]
        rr = {k: v for k, v in d["series_r"].items() if v > 0}
        rtxt = ("series resistance in the netlist: " + ", ".join(f"{k} {v:g} ohm" for k, v in sorted(rr.items()))) if rr else "no series resistor in the netlist (the current into the pin is set by the driver's output impedance, not on file)"
        unit = "V"
        for ph in ("up", "down"):
            q = d["phases"][ph]
            lim = c["limit"] if c["kind"] != "unrated" else None
            over = lim is not None and q["worst"] > lim
            ood = ""
            if c.get("no_clamp"):
                ood = "no clamp-current rating on file: " + c["no_clamp"] + (f"; {rtxt}" if c["kind"] != "abs" else "")
            elif over and not rr:
                ood = f"the pin has a clamp-current rating ({c.get('clamp_src', '')}) but the netlist has no series resistance, so the current at a level difference above the limit cannot be bounded; {rtxt}"
            elif c["kind"] == "unrated":
                ood = "no limit on file for this level difference; the sheet's only rating is a current (" + c.get("clamp_src", "") + "), and " + rtxt
            gate_txt = ""
            if ph == "up" and d.get("gate") and "raw" in q:
                g, rw = d["gate"], q["raw"]
                tr = q.get("transient") or {"worst": q["worst"], "corner": q["corner"], "gate_v_at_max": q["gate_v_at_max"]}
                gate_txt = (f"; IN RANGE: the power-up run value is the largest over the instants where 3V8 is at or above {g['level']:g} V (the minimum input of {', '.join(g['regs'])}: LD39200 {P.LD_VIN_OP_MIN_V:g} V, st-ld39200-datasheet p7; LP5907 {P.LP_VIN_MIN_V:g} V, ti-lp5907-datasheet p4 5.3), "
                            f"{tr['worst']:.3f} V in corner {tr['corner']} with 3V8 at {tr['gate_v_at_max']:.2f} V")
                if rw["worst"] > max(q["worst"], 0.0) + 1e-6:
                    ood += (f"; BELOW THE SPECIFIED RANGE: over the whole run the difference reaches {rw['worst']:.3f} V (corner {rw['corner']}) with 3V8 at {rw['v3v8_at_max']:.2f} V, below the regulators' minimum input, where the enable thresholds and the start are not specified "
                            "(the behavioural model's value, not a sheet value; the raw value is not used for the verdict)")
            if ph == "up" and "rcv_off" in q:
                ro = q["rcv_off"]
                gate_txt += (f"; ONLY WITH {ro['rcv']} DOWN: the same filter as the states table (the check is VTUNE with VCC down; with {ro['rcv']} up the pin is in normal operation and its own limit is the check tune_abs), so the run value is the largest over the instants where {ro['rcv']} is below "
                             f"{ro['level']:.2f} V ({ro['frac'] * 100:.0f} % of the lowest value of its rated-bound band, power.yaml: an assumption of this analysis, the sheet gives no VCC-down level); over the whole run (3V0 up as well) the difference reaches {ro['raw_typ']:.3f} V typical and {ro['raw_worst']:.3f} V (corner {ro['raw_corner']}), which is not the case of the check")
            if ph == "up" and "static" in q:
                gate_txt += (f"; running state at the rated-bound rails (the states table's worst set, power.yaml rated-bound band): {q['static']:.3f} V" + (f", the largest of the two and the value of this row (the run maximum is {q['transient']['worst']:.3f} V, corner {q['transient']['corner']})" if "transient" in q else ", not above the run maximum"))
            cur = ""
            if over and rr:
                cur = "; bound on the current into the clamp: (" + f"{q['worst']:.2f} - {lim:g}) V / {min(rr.values()):g} ohm = {(q['worst'] - lim) / min(rr.values()) * 1e3:.1f} mA" + (f" against the rating {c['clamp_ma']:g} mA ({c.get('clamp_src', '')})" if c["clamp_ma"] else "")
            tov = f"; time above the limit in the run corner with the longest time ({q['t_over_corner']}) {q['t_over_max'] * 1e3:.2f} ms" if q.get("t_over_max") and over else ""
            pa_txt = ""
            if ph == "down":
                pp = d["pa"]
                if pp["off"] is None:
                    pa_txt = f"; PA on only (PA_EN is low when the PA is off): typical {pp['on']['typ']:.3f} V, worst {pp['on']['worst']:.3f} V (corner {pp['on']['corner']})"
                else:
                    pa_txt = (f"; PA on: typical {pp['on']['typ']:.3f} V, worst {pp['on']['worst']:.3f} V (corner {pp['on']['corner']}); PA off: typical {pp['off']['typ']:.3f} V, worst {pp['off']['worst']:.3f} V (corner {pp['off']['corner']})")
            finding = c[ph] or c["up"] or c["down"]
            what = f"{c['what']}: {ph_txt[ph]}; {'driver rail ' + c['drv'] + (' minus receiver rail ' + c['rcv'] if c['rcv'] else '') + ' (the highest value over the corners)'}{gate_txt}{tov}{pa_txt}{cur}; " + base
            note = "limit: " + c["src"] + (" (limit shown is the allowed excess over the receiving rail)" if c["kind"] == "over" else "")
            flagged = ood or (lim is not None and (lim - q["worst"]) < 0.1 * abs(lim if lim else 1))
            R.add(f"seq04_{c['id']}_{ph}", "SEQ-04", what, unit, q["typ"], q["worst"], ph_corner[ph](q["corner"]), parts=c["parts"] if ph == "up" else [], nets=CR.check_nets(c) if ph == "up" else [],
                  also={"parts": c["parts"], "nets": c["nets"]}, limit=lim, ltype="max", kind=c["src"], finding=(finding or "SQ5") if flagged else finding, ood=ood, digits=3, uses=["power"], info="" if lim is not None else "Information", limit_note=note)
    ps = p["pa_en_seq"]
    R.add("seq04_pa_en_seq", "SEQ-04", f"QPA9501 sequencing rule at 12 V removal, PA on (PA_EN high as the FPGA drives it, A-HIGH): the time PA_EN (3V3D) is above its low level {P.PA_EN_LOW_MAX_V:g} V (qorvo-qpa9501-datasheet p2) while VCC (5V) is below its minimum {P.PA_VCC_MIN_V:g} V (p2); "
          f"the sheet's rule (p3) is '{P.PA_SEQ_RULE.split(chr(39))[1].split('. Turn on')[0]}' with Td >= {P.PA_TD_MIN_S * 1e6:g} us between steps, so any time above zero is the rule not met; over the {ps['n']} PA-on corners ({', '.join(ps['held_excluded'])} left out: 3V3D holds its own charge there, the FPGA is below its lockout and no longer drives PA_EN) the time is {ps['min_s'] * 1e3:.2f} ms at the least and {ps['worst_s'] * 1e3:.2f} ms at the most "
          f"(typical {ps['typ_s'] * 1e3:.2f} ms); at power-up the rule is met (5V is up before 3V3D and R300 holds PA_EN low until the FPGA drives it); no hardware drops PA_EN before VCC (no power-fail signal on the board); " + base,
          "ms", ps["typ_s"] * 1e3, ps["worst_s"] * 1e3, ps["corner"] + ": " + __import__("analysis.sequencing.models.removal", fromlist=["CORNERS"]).CORNERS[ps["corner"]]["note"], also={"parts": ["U14", "U30"], "nets": ["/PA_EN"]}, limit=0.0, ltype="max", finding="P41", digits=2, uses=["power"],
          kind="qorvo-qpa9501-datasheet p3 Timing Diagram: 'Apply VCC prior to turning on or pulsing PA enable. Turn off PA enable prior to turning off VCC.' (a written vendor requirement; REQ-06: no entry in spec/limits.yaml); limit 0 ms of PA_EN high with VCC below its minimum")
    db = p["draw_back"]
    R.add("seq04_adf_vp_draw", "SEQ-04", "ADF4158 VP excursion, the mechanism (row seq04_adf_vp_down): while AVDD (3V3A) is more than 0.3 V above VP (5V), the loads of the 5V node could draw from 3V3A through U1's AVDD-to-VP structure and FB2. "
          f"Peak demand of those loads at the 5V voltage of the run: PA on {db['on']['typ']['i_peak_a'] * 1e3:.0f} mA typical / {db['on']['worst']['i_peak_a'] * 1e3:.0f} mA worst corner ({db['on']['worst']['corner']}), PA off {db['off']['typ']['i_peak_a'] * 1e3:.0f} mA typical / {db['off']['worst']['i_peak_a'] * 1e3:.0f} mA worst ({db['off']['worst']['corner']}); "
          f"excursion above 0.3 V lasts {db['on']['typ']['t_over_s'] * 1e3:.2f} ms typical and {db['on']['worst']['t_over_s'] * 1e3:.2f} ms worst with the PA on, {db['off']['typ']['t_over_s'] * 1e3:.2f} and {db['off']['worst']['t_over_s'] * 1e3:.2f} ms with the PA off; "
          f"charge the loads would take over it {db['on']['typ']['q_draw_c'] * 1e6:.0f} uC (PA on, typical) and {db['off']['typ']['q_draw_c'] * 1e6:.0f} uC (PA off, typical) against the {db['on']['typ']['c_avail_f'] * 1e6:.1f} uF of 3V8 and 3V3A (U18 and U24 output capacitance) that holds "
          f"{db['on']['typ']['q_avail_c'] * 1e6:.0f} uC between the 3V3A voltage at the start ({db['on']['typ']['v3v3a_start']:.2f} V) and at the end ({db['on']['typ']['v3v3a_end']:.2f} V) of the excursion (typical, PA on); U24 follows 3V8 in dropout "
          f"({db['on']['typ']['dropout_end_v'] * 1e3:.0f} mV below it at the end of the excursion); the demand is the loads' own, the path's drop (FB2 0.09 to 0.18 ohm, the structure's forward drop) would limit it; " + base,
          "mA", db["on"]["typ"]["i_peak_a"] * 1e3, db["on"]["worst"]["i_peak_a"] * 1e3, "PA on: " + db["on"]["worst"]["corner"], also={"parts": ["U1", "U24", "U22", "FB2"], "nets": ["Net-(U1-VP)"]}, info="Information", finding="P38", digits=0, uses=["power"],
          ood="no current rating for the VP-to-VDD structure on the ADF4158 sheet (p7 Table 4 gives a voltage only): the demand of the 5V loads is a bound on what the path could carry, not a rated or measured current",
          limit_note="limit: none on file (the current is the demand of the loads that the 5V rail has when its own regulator has lost its input)")
    nb = len(p["bat54"])
    for rid, fid, txt in (("seq04_n5_asbuilt", "N5", "N5 (the BAT54C clamps to 3V0 on every LTC2292 pin the FPGA or IF amplifier can drive): judged on the board as built"),
                          ("seq04_p32_asbuilt", "P32", "P32 (diode capacitance and leakage, clock edge and the FPGA rails' dependence on U39 that the ported fixes add): judged on the board as built, the diodes it names")):
        R.add(rid, "SEQ-04", f"{txt}: BAT54-type parts in the netlist: {nb}; every diode in the netlist is an LED (D1 to D7); without the clamps the level differences of the rows seq04_adc_dig and seq04_adc_analog stand unclamped", "parts", float(nb), float(nb), "netlist of kicad/fmcw3.kicad_sch",
              also={"parts": ["U8"]}, info="Information", finding=fid, digits=0, method="calculated", uses=[], limit_note="limit: none; the finding is not applicable as built when no part is fitted")


def _usb(R: Rows, u: dict[str, Any]) -> None:
    """SEQ-05: USB plugged in with 12 V off (`models/usb_backpower.py`)."""
    from analysis.sequencing.models import usb_backpower as UB
    S, p, C = u["summary"], u["paths"], u["corners"]
    std = (f"USB VBUS {UB.VBUS_MIN_V} to {UB.VBUS_MAX_V} V at the receptacle (USB 2.0 specification section 7.2.1, a named standard value: not on file, not a board measurement; a decision for the user if a board figure is wanted)")
    base = std + "; 12 V off so 3V3D is at 0 V; typical is VBUS 5.0 V with R82 and R83 nominal, the worst corner `hi` is VBUS 5.25 V with R82 -1 % and R83 +1 % (UNI-ROYAL 0402WGF, F = 1 %); calculated from the netlist, the FT2232H sheet and the standard"
    R.add("seq05_vbus_paths", "SEQ-05", f"VBUS (J1 A4, A9, B4, B9 on {p['nets'][0]}) reaches {S['n_chips']} chip: U33 pin {', '.join(p['u33_vbus_pins'])} (BCBUS7, the PWRSAV# input of the self-powered configuration, ftdi-ft2232h-datasheet p10 Table 3.3, p52 Figure 6.3) through R82 "
          f"({p['r']['R82']:g} ohm) with R83 ({p['r']['R83']:g} ohm) to GND; every net VBUS reaches through series parts: {', '.join(p['nets'])}; regulators on VBUS: {len(p['regulators'])}, ESD parts on VBUS: {len(p['esd_parts'])}; the CC pins (J1 A5, B5) go to R3 and R8 only ({p['r']['R3']:g} ohm); "
          f"U33 is powered from 3V3D alone (VCCIO and VREGIN on {p['u33_supply']['VCCIO']['net']}, VPHY and VPLL through FB12 and FB14, VCORE from its own VREGOUT), so BCBUS7, DM and DP are the only pins VBUS or the bus can drive; " + base, "chips", float(S["n_chips"]), float(S["n_chips"]), "netlist of kicad/fmcw3.kicad_sch",
          parts=["J1", "R82", "R83", "U33"], nets=p["nets"], info="Information", digits=0, method="calculated", uses=[], limit_note="limit: none (an inventory of the paths: the next rows judge each)")
    R.add("seq05_pin_voc", "SEQ-05", f"U33 BCBUS7 open-circuit voltage, VBUS through R82 against R83 ({C['typ']['voc']:.3f} V typical): the highest over the corners ({C['hi']['voc']:.3f} V), against the sheet's 5.8 V for a bidirectional pin; the rating is headed `powered from VCCIO` "
          f"(ftdi-ft2232h-datasheet p47 Table 5.1) and VCCIO is at 0 V here: no rating for the unpowered pin is on file; the divider draws {C['hi']['i_div'] * 1e3:.2f} mA from VBUS; " + base, "V", S["voc_typ"], S["voc_worst"], f"hi: {C['hi']['note']}",
          parts=[], nets=[], also={"parts": ["R82", "R83", "U33"], "nets": ["Net-(U33-BCBUS7)"]}, limit=S["limit_pin_v"], ltype="max", finding="P28", digits=3, method="calculated", uses=[],
          kind="ftdi-ft2232h-datasheet p47 Table 5.1: DC input voltage, high-impedance bidirectional (CBUS and DBUS powered from VCCIO), -0.3 to +5.8 V (REQ-06: no entry in spec/limits.yaml, the sheet is the limit)",
          ood="the sheet's 5.8 V is stated for pins `powered from VCCIO`; with VCCIO at 0 V the condition is not met and the sheet states no rating (the stricter `all other inputs` line is VCCIO + 0.5 V = 0.5 V, p47): the pass is conditional, flagged")
    R.add("seq05_inject", "SEQ-05", f"Current from BCBUS7 into VCCIO (and so into 3V3D) with 3V3D held at 0 V, through an ASSUMED clamp diode from the pin to VCCIO (A-CLAMP: the sheet shows none and gives no injection rating, p47, p48): the highest over the corners; "
          f"the current drawn from VBUS is at most {C['hi']['i_vbus_a'] * 1e3:.2f} mA; {UB.A_CLAMP}; " + base, "mA", S["i_typ_a"] * 1e3, S["i_worst_a"] * 1e3, f"hi: {C['hi']['note']}", also={"parts": ["U33"], "nets": ["Net-(U33-BCBUS7)"]}, info="Information", finding="P28", digits=3,
          method="calculated", uses=[], ood="no injection-current rating for BCBUS7 and no clamp on the sheet: the current is a bound from an assumed diode (A-CLAMP), not a datasheet value",
          limit_note="limit: none on file (the sheet gives no input injection rating; the output current 16 mA, p47, is an output rating)")
    R.add("seq05_3v3d_level", "SEQ-05", f"3V3D level with USB plugged in and 12 V off, through the assumed clamp, loaded only by what the sheets state (A-SINK, the LD39200's 3 uA): the highest over the corners, against the 2.625 V that VCCO may exceed VCCAUX by (VCCAUX is at 0 V here) "
          f"for longer than TVCCO2VCCAUX; 3V3D stays under the limit only if its load exceeds {S['i_be_worst'] * 1e3:.2f} mA (worst corner, {S['i_be_typ'] * 1e3:.2f} mA typical); {UB.A_SINK}; {UB.A_FT_DRAW}; " + base, "V", S["v3v3d_typ"], S["v3v3d_worst"], f"hi: {C['hi']['note']}",
          also={"parts": ["U25", "U33", "U30"], "nets": ["/3V3D"]}, limit=S["v3v3d_limit"], ltype="max", finding="P28", digits=3, method="calculated", uses=["power"],
          kind="amd-ds181-artix7-datasheet p8: VCCO - VCCAUX must not exceed 2.625 V for longer than TVCCO2VCCAUX per power cycle (p9 Table 7: 800 ms at 85 C, 500 ms at 100 C, 300 ms at 125 C); USB can stay plugged for any time",
          ood="the path rests on an assumed clamp (A-CLAMP) and on a 3V3D load that is not on file (A-SINK); the bound is the no-load level, the FT2232H's own draw (not modelled below its minimum supply) would lower it")
    R.add("seq05_dm_dp", "SEQ-05", f"U33 DP and DM (J1 A6/B6, A7/B7 through R81 and R80, 0 ohm each) with VPHY at 0 V: the highest level the bus can put on them, the USB 2.0 data-line high level 3.6 V (section 7.1.1, a named standard value, not on file), "
          f"against their own 3.63 V maximum (ftdi-ft2232h-datasheet p47 Table 5.1, no supply condition stated); typical 0 V: with no device pull-up (VPHY off) the host sees no device and the pair stays low; the host's pull-downs are 15 kohm (standard); the DP and DM pins are not 5 V tolerant (p48); " + base,
          "V", S["dm_dp_typ_v"], S["dm_dp_worst_v"], "bus at its legal high level (USB 2.0 section 7.1.1) with the device unpowered", parts=["R80", "R81"], nets=["/fpga/usb/USBDP", "/fpga/usb/USBDM", "Net-(U33-DP)", "Net-(U33-DM)"], also={"parts": ["U33", "J1"]},
          limit=S["dm_dp_limit_v"], ltype="max", finding="SQ6", digits=3, method="calculated", uses=[], kind="ftdi-ft2232h-datasheet p47 Table 5.1: DC input voltage USBDP and USBDM, -0.5 to +3.63 V (REQ-06: no entry in spec/limits.yaml)",
          ood="the bus level is a standard value, not measured; the sheet gives no rating for DP and DM with VPHY at 0 V and no leakage figure for the unpowered PHY")


SEQ06_MODEL = ("ngspice transient: the board runs from zero volts to its operating point (checked, row seq06_start_op), the 12 V is interrupted at 0.6 s for the dip length and comes back (the run goes on 0.6 s); the behavioural blocks of "
               "analysis/_shared/sim/spice/regulators_seq.lib built from the datasheet curves and timing, no vendor model (none for the ST LD39200 is on file, P36; no TI PSpice model is used, not approved)")


def _dip(R: Rows, p: dict[str, Any]) -> None:
    """SEQ-06: a short 12 V dip and off-on into charged rails (`models/dip.py`)."""
    from analysis.sequencing.models import dip as DP
    S = p["summary"]
    cname = lambda k: f"{k}: {p['corners'][k]['note']}"      # noqa: E731
    grid = ", ".join(f"{v * 1e3:g} ms" for v in DP.LENGTHS.values())
    base = (f"{SEQ06_MODEL}; dip lengths {grid} (10 us to 100 ms the dip, 0.3 s and 1 s the off-on into charged rails: the loads that stop at their lockout, 10V and 12V behind the adapter capacitance, are still up), "
            f"5 families ({', '.join(DP.FAMILIES)}) and two double dips; {p['assumptions']['return']}; {p['assumptions']['adapter']}")
    pre = S["pre"]
    R.add("seq06_start_op", "SEQ-06", f"Starting point of every dip run: the rail furthest from its set-point band at 0.6 s ({pre['worst_rail']}; the 0.1 s before the dip is checked settled to 0.1 %, worst deviation {pre['dev_max'] * 100:.4f} %): the smallest distance of its mean from the edges of the power hand-over's "
          f"rated-bound band over every run; " + base, "mV", pre["inside_typ"] * 1e3, pre["inside_worst"] * 1e3, cname(pre["corner"]), also={"parts": ["U17", "U18", "U19", "U21", "U20", "U39", "U22", "U23", "U24", "U25"]}, limit=-0.2, ltype="min",
          kind="power.yaml rail_setpoints rated_bound band edge (the distance is negative outside); -0.2 mV allows the regulator model's own loop error (as seq01_final_*)", digits=1, uses=["power"])
    fi = S["final"]
    R.add("seq06_final", "SEQ-06", f"Final state of every dip run ({fi['n']} runs), 0.6 s after the 12 V is back: the largest distance of any rail's final mean from its pre-dip mean as a share of the allowance (0.1 % of the rail + 0.5 mV, the regulator model's loop error); the last 5 % of the run is within 0.1 % of its mean "
          f"(worst deviation {fi['dev_worst'] * 100:.4f} %, corner {fi['dev_corner']}); runs not settled: {', '.join(fi['unsettled']) or 'none'}; runs not returned: {', '.join(fi['not_returned']) or 'none'} (stated criterion of this analysis); " + base, "x", fi["ratio_typ"], fi["ratio_worst"],
          cname(fi["ratio_corner"]), also={"parts": ["U17", "U23", "U25", "U50", "U51"]}, limit=1.0, ltype="max", digits=3, uses=["power"], finding="",
          kind="settling and return criterion of this analysis (no requirement or sheet limit): each rail back at its pre-dip value to 0.1 % + 0.5 mV, settled to 0.1 % in the last 5 % of the run")
    c = S["shortest_config"]
    lt = lambda d: "none in the grid" if d is None else f"{d * 1e3:g} ms"      # noqa: E731
    R.add("seq06_cfg_len", "SEQ-06", f"FPGA configuration kept: the shortest dip of the grid that takes VCCINT (1V0) below 0.75 V or VCCAUX (1V8) below 1.5 V, the levels below which the configuration data might be lost (amd-ds181-artix7-datasheet p3 Table 3, VDRINT and VDRI); "
          f"the next shorter grid point keeps it: per family " + ", ".join(f"{k} {lt(v['config'])}" for k, v in S["shortest"].items()) + f"; {p['assumptions']['por']}; " + base, "ms", _ms(c["typ"]), _ms(c["min"]), f"{c['min_family']}: {FAMILY_TXT(p, c['min_family'])}",
          also={"parts": ["U30", "U17", "U23"], "nets": ["/1V0", "/1V8"]}, info="Information", finding="SQ7", digits=2, uses=["power"], ood="the sheets give no power-on-reset threshold voltage: the levels used are the data-retention figures (A-POR), a stand-in",
          limit_note="limit: none on file (no ride-through requirement for the 12 V in REQ-06 or spec/limits.yaml); the dip length is the 12 V interruption, the board's only hold-up is its own input capacitance")
    for ref, key, rail in (("U50", "u50", "1V0"), ("U51", "u51", "1V8")):
        d = S[f"shortest_{key}"]
        R.add(f"seq06_sup_{key}_len", "SEQ-06", f"{ref} asserts RESET: the shortest dip of the grid that holds {rail} below the supervisor's falling threshold (VIT -1.5 % ... +1.5 % by corner) for longer than the sense input pulse width tw (20 us typical, ti-tps3808-datasheet p7 6.6), "
              f"per family " + ", ".join(f"{k} {lt(v[key])}" for k, v in S["shortest"].items()) + "; the model asserts without the pulse-width filter, which the dwell test supplies; " + base, "ms", _ms(d["typ"]), _ms(d["min"]), f"{d['min_family']}: {FAMILY_TXT(p, d['min_family'])}",
              also={"parts": [ref]}, info="Information", digits=2, uses=["power"], limit_note="limit: none (an event: a dip shorter than this does not reach the supervisor; the regulators' own UVLO and soft start decide the rest)")
    for ref in ("U50", "U51"):
        d = S[f"release_{ref}"]
        rt = S["retrigger"]
        extra = ""
        if ref == "U50":
            extra = "; double dips (1 ms dips, the second " + " and ".join(f"{v['gap'] * 1e3:g} ms" for k, v in rt.items() if k != "single_1ms") + " after the first ends): release " + " and ".join(f"{v['u50_release'] * 1e3:.2f} ms" for k, v in rt.items() if k != "single_1ms") + f" after the last re-apply (single dip {rt['single_1ms']['u50_release'] * 1e3:.2f} ms): the delay counts again from the last dip"
        R.add(f"seq06_release_{ref.lower()}", "SEQ-06", f"{ref} releases RESET after the 12 V is back: the time from the last re-apply to the release (EN of the regulator it drives rising through 1.2 V), earliest over the {d['n']} runs where it asserted (a release earlier than the reset delay would mean the delay did not count again); "
              f"latest {d['worst'] * 1e3:.2f} ms (corner {d['corner']}){extra}; TPS3808 td: 12 ms minimum, 20 ms typical, 28 ms maximum with CT open (ti-tps3808-datasheet p7 6.6); a TI part with no TI PSpice model (not approved); " + base, "ms", _ms(d["typ"]), _ms(d["best"]), cname(d["best_corner"]),
              also={"parts": [ref], "nets": ["Net-(U23-EN)" if ref == "U50" else "Net-(U23-PG)"]}, limit=_ms(P.SUP_TD_MIN_S), ltype="min", role="reference", digits=2, uses=["power"],
              kind="ti-tps3808-datasheet p7 6.6 td reset delay time, CT open, 12 ms minimum: the output must not release sooner after the last dip (a recommendation of the part's own timing, REQ-06: no entry in spec/limits.yaml)")
    for rail, lab, absmax, src in (("1V0", "VCCINT and VCCBRAM", P_VCCINT_ABS, "amd-ds181-artix7-datasheet p1 Table 1 VCCINT"), ("1V8", "VCCAUX", P_VCCAUX_ABS, "amd-ds181-artix7-datasheet p1 Table 1 VCCAUX"),
                                   ("3V3D", "VCCO", P_VCCO_ABS, "amd-ds181-artix7-datasheet p1 Table 1 VCCO (HR banks)"), ("ADC_3V0", "LTC2292 U8 VDD", P_ADC_VDD_ABS, "adi-ltc2293-2292-2291-datasheet p2 Absolute Maximum Ratings, VDD 4 V")):
        o = S["overshoot"][rail]
        sheet = rail == "ADC_3V0"
        worst = max(o["worst"], P_LP_OS * o["final_hi"]) if sheet else o["worst"]
        R.add(f"seq06_os_{rail.lower()}", "SEQ-06", f"{lab} on {NETS_OF[rail]} from {REG_OF[rail]}: restart into a precharged output (the rail still charged when the 12 V returns), the highest peak above its pre-dip value over every run"
              + ("; the worst value is the LP5907's stated start-up overshoot, 5 % of the highest final value, not the model's" if sheet else "") + f"; the LMR51420 sheet lists start-up with a prebiased output (ti-lmr51420-datasheet p1) and gives no overshoot figure; " + base, "mV", o["typ"] * 1e3, worst * 1e3, cname(o["corner"]),
              parts=[], nets=[], also={"parts": [REG_OF[rail]], "nets": [NETS_OF[rail]]}, limit=(absmax - o["final_hi"]) * 1e3, ltype="max", finding="SQ1", digits=1, uses=["power"], ood=OVERSHOOT_NOTE + "; the model also discharges a prebiased output (the buck's FPWM sink) where the sheet says only that the start-up works",
              kind=f"headroom from the highest final value ({o['final_hi']:.3f} V) to the absolute maximum {absmax} V ({src})")
    for rail, lab in (("1V0", "VCCINT"), ("1V8", "VCCAUX"), ("3V3D", "VCCO")):
        r = S["ramp"][rail]
        R.add(f"seq06_ramp_{rail.lower()}", "SEQ-06", f"{lab} ({rail}) restart from a nonzero rail: the fastest ramp over the {r['n']} runs where it fell below 90 % of its set point, from the start of its last rise to 90 % of the final value, scaled to GND to 90 % (the time a linear ramp from 0 takes at the same slope; "
              f"the sheet defines the ramp from GND, a restart from a nonzero rail has no definition on file; the highest start level of a restart is {r['start_frac_max'] * 100:.1f} % of the set point, run {r['start_frac_corner']}, the fastest ramp starts at {r['vmin_at_min_ramp']:.2f} V), against 0.2 ms minimum; largest fall back on the way up {r['fallback_max'] * 1e3:.1f} mV (corner {r['fallback_corner']}; UG470 p80: the supplies should ramp monotonically); " + base,
              "ms", _ms(r["typ"]), _ms(r["min"]), cname(r["min_corner"]), also={"parts": [REG_OF[rail], "U30"], "nets": [NETS_OF[rail]]}, limit=_ms(P.FP_RAMP_MIN_S), ltype="min", role="reference", digits=3, uses=["power"], finding={"3V3D": "P23"}.get(rail, "") if r["min"] * 1e3 < 0.22 else "",
              kind=FP_RAMP + "; read here for a restart from a nonzero rail (amd-ug470-7series-config p80)")
    v = S["vcco_aux"]
    R.add("seq06_vcco_aux", "SEQ-06", f"FPGA VCCO (3V3D) above VCCAUX (1V8) during a dip or off-on: the largest difference over every run (before the dip it is {v['pre_typ']:.3f} V; time above 2.625 V in the worst run {v['t_over_max'] * 1e3:.2f} ms: to be added to the power-up and power-down times, the sheet allows them to be shared); " + base,
          "V", v["typ"], v["worst"], cname(v["corner"]), also={"nets": ["/3V3D", "/1V8"]}, limit=P_FP_VCCO2AUX, ltype="max", digits=3, uses=["power", "thermal"],
          kind="amd-ds181-artix7-datasheet p8: VCCO - VCCAUX must not exceed 2.625 V for longer than TVCCO2VCCAUX per power-on/off cycle (p9 Table 7: 800 ms at 85 C, 500 ms at 100 C, 300 ms at 125 C)")
    po = S["por"]
    R.add("seq06_por", "SEQ-06", f"FPGA power-on reset after a dip: in the {po['n_lost']} of {po['n']} runs that lose the configuration, the time from the last re-apply to the last of VCCINT, VCCAUX and VCCO reaching 90 % (the model's rise), latest over the runs; the FPGA then needs TPOR "
          f"{po['tpor_min_s'] * 1e3:g} to {po['tpor_max_s'] * 1e3:g} ms ({po['tpor_max_1ms_s'] * 1e3:g} ms maximum for a 1 ms ramp) before INIT_B can go high (amd-ds181-artix7-datasheet p58 Table 66) and then reconfigures from flash; {p['assumptions']['por']}; " + base, "ms", _ms(po["t90_last_typ"]), _ms(po["t90_last_max"]),
          cname(po["t90_last_corner"]), also={"parts": ["U30"]}, info="Information", finding="SQ7", digits=1, uses=["power"], ood="the power-on-reset threshold is not on file (A-POR) and the sheets give no ramp requirement for a restart from a nonzero rail",
          limit_note="limit: none (an event time); the board ready again about this time plus TPOR after the 12 V returns")


def FAMILY_TXT(p: dict, key: str) -> str:
    """Note of a family (any corner of it)."""
    return next(v["note"] for v in p["corners"].values() if v["fam"] == key).split(";")[0]


def _states(R: Rows, st: dict[str, Any]) -> None:
    """SEQ-07: the table of safe powered states (`models/states.py`)."""
    S = st["summary"]
    base = (f"{S['n']} states: nothing connected, USB only, and every combination of the four groups (digital side to depth 0 to 3, analogue, RF, PA and mixer supplies) with 12 V on; {S['n_built']} are reached as built "
            f"(12 V on, a held enable), the others by a bench supply on the group's rails; the enumeration is by group because the ten outputs make {S['n_chain_consistent']} chain-consistent combinations ({S['n_raw']} with no rule) and a bring-up procedure switches the rails of one job together; "
            "each state is judged from the rows of SEQ-01 to SEQ-06 (`models/states.py`: sit, enter, leave, dip, usb); no state is safe by default")
    R.add("seq07_states", "SEQ-07", f"Table of safe powered states for bring-up: states judged safe: {S['safe']}, unsafe: {S['unsafe']}, not screened: {S['not_screened']}; " + base, "states", float(S["safe"]), float(S["safe"]), "table of models/states.py in sim/survey.json detail.states",
          also={"parts": ["U17", "U18", "U19", "U21", "U20", "U39", "U22", "U23", "U24", "U25", "U50", "U51"]}, info="Information", digits=0, method="calculated", uses=["power"], limit_note="limit: none (a count; the table lists each state's verdict and the rows behind it)")
    from analysis.sequencing.models import cross_rail as CR
    bad = [c["id"] for t in st["states"] if t["built"] for c in t["sit"]["checks"] if c["verdict"] == "unsafe"]
    fin = (CR.BY_ID[bad[0]]["up"] or CR.BY_ID[bad[0]]["down"] or "SQ5") if bad else ""
    R.add("seq07_built_unsafe", "SEQ-07", f"Powered states reached as built (12 V on, a held enable: {', '.join(S['built_ids'])}) that are judged unsafe: typical rails {S['n_built_unsafe_typ']}, worst (rated-bound) rails {S['n_built_unsafe_worst']}; a state reachable by 12 V alone that is "
          f"unsafe means the board as built exceeds a pin limit with no clamp rating just by being powered, so none is allowed (limit 0.5 states, a count below half a state); the other {S['n'] - S['n_built']} states are bench-supply options and are judged in the table, not here; no deep dive is needed for this row: it only counts the states that the table judges (each unsafe state names its failing check and that check's own row, which carries the finding); " + base,
          "states", float(S["n_built_unsafe_typ"]), float(S["n_built_unsafe_worst"]), "worst rails: driver at the highest, receiver at the lowest rail of the rated-bound band (power.yaml rail_setpoints)", also={"parts": ["U1", "U8", "U14", "U29", "U30"]}, limit=0.5, ltype="max", finding=fin, digits=0, method="calculated", uses=["power"],
          kind="REQ-06 (spec/limits.yaml has no entry for a state count) and the directive's rule for SEQ-07 (docs/directives/brd-03.md Step 8: every state judged, none safe by default): a state the board reaches from 12 V alone must not be unsafe, so none is allowed: the limit is written as 0.5 states (a count must stay under half a state) so that the row has a margin in percent like every row, and a zero limit would flag it for a deep dive that has nothing to add; a state is unsafe only for a limit exceeded with no clamp-current rating on file (models/states.py)")
    R.add("seq07_unsafe", "SEQ-07", f"Powered states judged unsafe (a sheet limit exceeded, no flag on the row): {S['unsafe']} of {S['n']}; the states are listed in the table with the check that fails; " + base, "states", float(S["unsafe"]), float(S["unsafe"]), "table of models/states.py in sim/survey.json detail.states",
          also={"parts": ["U1", "U8", "U29"]}, info="Information", digits=0, method="calculated", uses=["power"], limit_note="limit: none (a count): a state judged unsafe is one a bring-up procedure must not use")
    R.add("seq07_unscreened", "SEQ-07", f"Powered states not screened (a row behind them is flagged, a pin has no rating on file, or the evidence is an assumed path): {S['not_screened']} of {S['n']}; " + base, "states", float(S["not_screened"]), float(S["not_screened"]), "table of models/states.py in sim/survey.json detail.states",
          also={"parts": ["U30", "U33"]}, info="Information", digits=0, method="calculated", uses=["power"], limit_note="limit: none (a count): a state not screened needs a measurement or a datasheet answer before bring-up relies on it")


def coverage_yaml(meta: list[dict], parts_all: list[str], nets_all: list[str], excluded: dict, mode: str = "draft") -> str:
    """The text of `coverage.yaml`: the subject, the exclusions and one row per META entry."""
    used_p = {p for m in meta for p in m["parts"]}
    used_n = {n for m in meta for n in m["nets"]}

    def q(s):
        return '"' + str(s).replace("\\", "\\\\").replace('"', "'") + '"'
    L = ["# Netlist-driven coverage of the sequencing domain (brd-03): SEQ-01 to SEQ-07.",
         "# Generated by `survey.py --coverage` from views.py META; a test keeps the two equal. Numbers come from sim/survey.json.",
         f"survey: {mode}", "kicad: kicad", "subject:", '  title: "How the rails of the 2-RX board come up, go down and drive each other: regulators U17 to U25, U39, supervisors U50 and U51, and the nets that join parts on different rails"',
         "  parts:", f"    - {{ref: {q('(' + '|'.join(sorted(parts_all)) + ')')}}}", "  nets:"]
    for n in nets_all:
        L.append(f"    - {{net: {q(re.escape(n))}}}")
    ex_p = sorted(set(parts_all) - used_p)
    ex_n = sorted(set(nets_all) - used_n)
    L.append("excluded:")
    if ex_p and mode != "draft":
        L += [f"  - parts: [{{ref: {q('(' + '|'.join(ex_p) + ')')}}}]", f"    reason: {q(excluded['parts'])}"]
    rest = list(ex_n)
    for pat, why in excluded["nets"]:
        hit = [n for n in rest if re.fullmatch(pat, n)]
        rest = [n for n in rest if n not in hit]
        if hit:
            L += [f"  - nets: [{{net: {q('(' + '|'.join(re.escape(n) for n in hit) + ')')}}}]", f"    reason: {q(why)}"]
    if rest and mode != "draft":
        raise ValueError(f"nets of the subject with no row and no exclusion reason: {rest}")
    if L[-1] == "excluded:":
        L[-1] = "excluded: []"
    L.append("rows:")
    for m in meta:
        i = m["id"]
        ans = m["answers"] if isinstance(m["answers"], str) else ", ".join(m["answers"])
        L += [f"  - id: {i}", f"    answers: [{ans}]", f"    what: {q(m['what'])}", "    kind: " + ("interface" if m["nets"] else "part"),
              *([f"    parts: [{', '.join(m['parts'])}]"] if m["parts"] else []), *([f"    nets: [{', '.join(q(n) for n in m['nets'])}]"] if m["nets"] else [])]
        if m["also"]:
            L.append("    also: {" + ", ".join(f"{k}: [{', '.join(q(x) if k == 'nets' else x for x in v)}]" for k, v in m["also"].items()) + "}")
        L += [f"    method: {m['method']}", "    evaluation: survey.py"]
        if m["method"] == "not evaluated":
            L += [f"    reason: {q(m['reason'])}"]
        else:
            L += ["    result:", f"      typ: {{data: sim/survey.json#rows.{i}.typ}}", f"      worst: {{data: sim/survey.json#rows.{i}.worst}}", f"      corner: {{data: sim/survey.json#rows.{i}.corner}}"]
        if m["limit_type"]:
            role = f", role: {m['limit_role']}" if m["limit_role"] != "limit" else ""
            if m["limit_type"] == "band":
                L.append(f"    limit: {{lo: {{data: sim/survey.json#rows.{i}.limit}}, hi: {{data: sim/survey.json#rows.{i}.limit_hi}}, type: band{role}, kind: {q(m['limit_kind'])}}}")
            else:
                L.append(f"    limit: {{data: sim/survey.json#rows.{i}.limit, type: {m['limit_type']}{role}, kind: {q(m['limit_kind'])}}}")
        elif m["info"] == "Decision needed":
            L.append(f"    status: {m['info']}")
        L.append(f"    unit: {q(m['unit'])}")
        L.append(f"    digits: {m['digits']}")
        if m["finding"]:
            L.append(f"    finding: {m['finding']}")
        if m.get("deep_dive"):
            L.append(f"    deep_dive: {m['deep_dive']}")
        if m["out_of_range"]:
            L.append(f"    out_of_range: {q(m['out_of_range'])}")
        if m.get("limit_note"):
            L.append(f"    note: {q(m['limit_note'])}")
    return "\n".join(L) + "\n"
