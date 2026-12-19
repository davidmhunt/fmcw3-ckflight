"""SEQ-02: release margins of the supervisors U50 (TPS3808G09, senses 1V0, drives U23 EN) and U51 (TPS3808G18, senses 1V8, drives the U23 PG net and so U25 EN) (`brd-03` step 3).

A TPS3808 holds RESET low until SENSE rises above its positive-going threshold and then releases it after the delay td. That threshold is the factory VIT plus the hysteresis,
at the accuracy and hysteresis of the sheet (ti-tps3808-datasheet p6 6.5; VIT, tolerance and VHYS in `parts_seq.py`):

    release (highest, the one the rail must clear)  = VIT (1 + tol) (1 + VHYS max)         tol per case (below), VHYS 2.5 % of VIT
    release (typical)                               = VIT (1 + VHYS typ)                    VHYS 1 %
    margin                                          = lowest final rail - ripple at the sense pin - release

The lowest final rail is the power hand-over's `rail_setpoints` minimum, read for two cases: `ambient` (0 to 70 C) and `rated_bound` (the dividers at their 155 C component rating). Each case takes the sheet's accuracy at its own condition
(ti-tps3808-datasheet p6 6.5): `ambient` +-1.25 % (the row for -40 C < TJ < 85 C), `rated_bound` +-1.5 % (the row for TJ -40 to 125 C: the widest the sheet gives; the 155 C of the dividers' rating is beyond the sheet's range, stated on the row).
`supply_noise.yaml` publishes no ripple for these two pins; the bound of each is `inputs.sense_ripple_bound(rail)` (the output ripple of the buck that makes the rail: U17 for U50; for U51, U18's ripple on 3V8 with no credit for U23's supply rejection), calculated from power.yaml, a stated bound and flagged.
SENSE is tied to the rail with no divider (netlist: U50.5 on /1V0, U51.5 on /1V8). A negative margin means the supervisor can fail to release at the lowest rail: 3V3D (U25 EN) then never comes up.
"""
from __future__ import annotations

from typing import Any

from analysis.sequencing import inputs as IN
from analysis.sequencing import parts_seq as P

CASES = ("ambient", "rated_bound")
CASE_TOL = {"ambient": P.SUP_VIT_TOL_85, "rated_bound": P.SUP_VIT_TOL}          # accuracy of the sheet at the condition of each case (p6 6.5)
CASE_TOL_TXT = {"ambient": "+-1.25 % (-40 C < TJ < 85 C row)", "rated_bound": "+-1.5 % (TJ -40 to 125 C row; the dividers' 155 C rating is beyond the sheet's range)"}
UNITS = {"U50": {"rail": "1V0", "vit": P.SUP_VIT_G09_V, "drives": "U23 EN (Net-(U23-EN))", "sense_pin": "5"},
         "U51": {"rail": "1V8", "vit": P.SUP_VIT_G18_V, "drives": "the U23 PG net (U25 EN)", "sense_pin": "5"}}


def release_levels(vit: float, tol: float = P.SUP_VIT_TOL) -> dict:
    """Release (positive-going) level: typical, highest and lowest, from the sheet's accuracy `tol` and hysteresis. The hysteresis has no minimum on the sheet: the lowest level takes none."""
    return {"typ": vit * (1 + P.SUP_VHYS_TYP), "max": vit * (1 + tol) * (1 + P.SUP_VHYS_MAX), "min": vit * (1 - tol),
            "fall_max": vit * (1 + tol), "fall_min": vit * (1 - tol), "tol": tol}


def analyse() -> dict[str, Any]:
    sup = IN.supervisors()
    out: dict[str, Any] = {"units": {}}
    for ref, u in UNITS.items():
        net = sup[ref]["pins"][u["sense_pin"]]
        if net != IN.rail_nets()[u["rail"]]:
            raise RuntimeError(f"{ref} SENSE is on {net}, not on {u['rail']}")
        lv = release_levels(u["vit"], CASE_TOL["rated_bound"])
        rip = IN.sense_ripple_bound(u["rail"])
        rip = {**rip, "worst_v": rip["worst_uv"] * 1e-6, "typ_v": rip["typ_uv"] * 1e-6}
        cases = {}
        for c in CASES:
            rail = IN.rail_v(u["rail"], c)
            low = rail["min"] - rip["worst_v"]
            lc = release_levels(u["vit"], CASE_TOL[c])
            cases[c] = {"rail_min_v": rail["min"], "rail_low_v": low, "levels": lc, "tol": CASE_TOL[c], "tol_txt": CASE_TOL_TXT[c], "margin_v": low - lc["max"], "hold_margin_v": low - lc["fall_max"]}
        typ = IN.rail_v(u["rail"], "typ")["nom"]
        out["units"][ref] = {**u, "ripple": rip, "net": net, "levels": lv, "cases": cases, "typ_rail_v": typ, "typ_margin_v": typ - lv["typ"], "td_s": [P.SUP_TD_MIN_S, P.SUP_TD_TYP_S, P.SUP_TD_MAX_S],
                             "worst_case": "rated_bound", "release_min_pct_of_rail": 100.0 * lv["min"] / typ}
    return out
