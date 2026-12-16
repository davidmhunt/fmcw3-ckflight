"""PWR-08 (ratings on the rails) and PWR-09 (overload or short on each regulator output): the committed rows against hand arithmetic.

Each check recomputes a row from the netlist values, the rail voltages and load currents of the survey, and the datasheet figures typed
here from the sheets (LMR51420 p5, p6, p14; LP5907 p5; TPS7A49 p6; LD39200 p7; the 0402 resistor p4; Murata, TDK, Kento and Samsung ratings);
none calls the models' functions. The constants of both models are also compared with their sheets' page text.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
DOM = HERE.parent
ROOT = DOM.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from analysis._shared import netlist as NL  # noqa: E402
from analysis.power.models import faults, ratings  # noqa: E402


def _survey() -> dict:
    return json.loads((DOM / "sim" / "survey.json").read_text())


def test_constants_match_their_sheets():
    entries = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    ids = {e["id"] for e in entries}
    for name, tbl in (("ratings", ratings.TABLE), ("faults", faults.TABLE)):
        assert tbl.problems(ids) == [], f"{name}: {tbl.problems(ids)}"
        errs = tbl.verify_pdf_tables(entries)
        assert errs == [], f"{name} PDF table-text mismatches:\n" + "\n".join(errs)


def test_every_capacitor_of_a_rail_is_in_a_group_with_its_rating():
    nl = NL.read()
    s = _survey()
    refs = {p["ref"] for g in s["ratings"]["caps"].values() for p in g["parts"]}
    assert len(refs) == 122
    # the rated voltages by hand, from each sheet's description line (the part number's own voltage code)
    expect = {"CL21A106KAYNNNE": 25, "CL32A107MPVNNNE": 10, "CL31A476MPHNNNE": 10, "CL10A475KO8NNNC": 16, "CL10A105KB8NNNC": 50,
              "CL05A474KP5NNNC": 10, "CL05B104KO5NNNC": 16, "CL05B103KB5NNNC": 50, "CL05C100JB5NNNC": 50, "0402CG101J500NT": 50,
              "GRM1555C1H221JA01D": 50}
    for g in s["ratings"]["caps"].values():
        for p in g["parts"]:
            assert nl.comps[p["ref"]]["mpn"] == p["mpn"] and expect[p["mpn"]] == p["rated_v"]


def test_capacitor_rows_by_hand():
    nl = NL.read()
    s = _survey()
    # C21 (100 nF, 16 V) on 10V: the rated-bound maximum of the rail, which is above 10 V and below 11 V (R306 / R307 divider, TPS7A49 1.19 V reference)
    assert nl.comps["C21"]["mpn"] == "CL05B104KO5NNNC"
    r = s["rows"]["rate_cap_10v"]
    v = s["rails"]["10V"]["cases"]["rated_bound"]["max"]
    assert 10.0 < v < 11.0 and r["limit"] == 16.0 and abs(r["worst"] - round(v, 2)) < 1e-9
    assert abs(r["margin_rel_pct"] - 100 * (16 - v) / 16) < 0.1
    # the 12 V rail: 12.6 V on 25 V parts
    r12 = s["rows"]["rate_cap_12v"]
    assert abs(r12["worst"] - 12.6) < 1e-9 and r12["limit"] == 25.0 and abs(r12["margin_rel_pct"] - 100 * (25 - 12.6) / 25) < 0.1
    # the bootstrap capacitor: 16 V part against the 5.5 V CB to SW bound
    rb = s["rows"]["rate_cap_boot"]
    assert rb["worst"] == 5.5 and rb["limit"] == 16.0 and nl.comps["C73"]["mpn"] == "CL05B104KO5NNNC"
    for rid, row in s["rows"].items():
        if rid.startswith("rate_cap_"):
            assert row["status"] == "Meets", rid


def test_r25_power_by_hand():
    nl = NL.read()
    s = _survey()
    assert nl.value("R25") == "1k"
    i = (12.6 - 1.8) / (1000.0 * 0.99)                   # 12.6 V through D3 (VF 1.8 V min), resistor 1 % low
    p = i * i * 1000.0 * 1.01                            # and 1 % high for the power
    r = s["rows"]["rate_res_led"]
    assert abs(r["worst"] - p) < 2e-4 and abs(p - 0.1202) < 2e-4
    assert r["limit"] == 0.0625 and r["status"] == "Gap" and r["finding"] == "T5"
    assert abs(r["margin_rel_pct"] - 100 * (0.0625 - p) / 0.0625) < 0.2
    # the LED at the same current: I VF max 2.4 V, against 40 mW
    pl = i * 2.4
    rl = s["rows"]["rate_led"]
    assert abs(rl["worst"] - pl) < 2e-4 and rl["limit"] == 0.04 and rl["status"] == "Meets"


def test_enable_resistor_bound_by_hand():
    s = _survey()
    # R22: the whole 18 mA maximum supply of U11 through 100 ohm, +1 %
    p = 0.018 ** 2 * 100.0 * 1.01
    got = next(x for x in s["ratings"]["res"]["pull"] if x["ref"] == "R22")
    assert abs(got["max_w"] - p) < 1e-6 and abs(p - 0.0327) < 1e-4 and got["assumed"]


def test_bead_rows_by_hand():
    s = _survey()
    # FB4 carries the PA's maximum current of PWR-02 (0.7635 A) against 1.5 A
    r = s["rows"]["rate_bead_fb4"]
    i = s["loads"]["rows"][[x["id"] for x in s["loads"]["rows"]].index("u14_vcc")]["max_a"]
    assert abs(r["worst"] - i) < 1e-3 and r["limit"] == 1.5 and abs(r["margin_rel_pct"] - 100 * (1.5 - i) / 1.5) < 0.2
    # FB11 carries the 12 V maximum, 1.2322 A, of its 4 A
    r11 = s["rows"]["rate_bead_fb11"]
    assert abs(r11["worst"] - s["loads"]["rails"]["12V"]["max_a"]) < 1e-3 and r11["limit"] == 4.0


def test_overload_limits_of_the_bucks_by_hand():
    s = _survey()
    lim = s["faults"]["buck_limit"]
    assert abs(lim["min"] - (1.7 + 2.7) / 2) < 1e-12 and abs(lim["typ"] - (2.5 + 3.5) / 2) < 1e-12 and abs(lim["max"] - (3.4 + 5.1) / 2) < 1e-12
    # inductor: the high-side limit 5.1 A against the 3.53 A saturation current
    r = s["rows"]["fault_ind_u17"]
    assert r["worst"] == 5.1 and r["typ"] == 3.5 and r["limit"] == 3.53 and r["status"] == "Gap" and r["finding"] == "P2"
    assert abs(r["margin_rel_pct"] - 100 * (3.53 - 5.1) / 3.53) < 0.1


def test_buck_input_current_at_overload_by_hand():
    s = _survey()
    # U19 (5V6): 4.25 A at 5.928 V out, 11.4 V in; conduction-only efficiency, then 3 points off
    vo, vin, i = s["rails"]["5V6"]["cases"]["rated_bound"]["max"], 11.4, 4.25
    d = vo / vin
    r = d * 0.12 + (1 - d) * 0.07 + 0.178
    eta = vo * i / (vo * i + i * i * r) - 0.03
    iin = vo * i / (vin * eta)
    row = s["rows"]["fault_src_u19"]
    assert abs(row["worst"] - iin) < 0.01 and abs(iin - 2.74) < 0.02 and row["limit"] == 4.0 and row["status"] == "Meets"


def test_dead_short_duty_by_hand():
    s = _survey()
    # valley limit 3.4 A, 12.6 V in: D = I (Rls + DCR) / (Vin - I (Rhs - Rls))
    d = 3.4 * (0.07 + 0.178) / (12.6 - 3.4 * (0.12 - 0.07))
    got = s["faults"]["bucks"]["3V8"]["short_worst"]
    assert abs(got["duty"] - d) < 1e-9 and abs(got["i_in_a"] - d * 3.4) < 1e-9 and abs(d - 0.0678) < 1e-3


def test_ldo_short_demand_on_the_source_by_hand():
    s = _survey()
    reg = {r["ref"]: r for r in s["loads"]["reg_inputs"]}
    # U22 shorted: 3.5 A (LD39200, 0 V) plus the rest of the 5V6 load, against the buck's guaranteed (1.7 + 2.7) / 2 = 2.2 A
    rest = s["loads"]["rails"]["5V6"]["max_a"] - reg["U22"]["max_a"]
    r = s["rows"]["fault_src_u22"]
    assert abs(r["worst"] - (3.5 + rest)) < 0.01 and r["limit"] == 2.2 and r["status"] == "Gap" and r["finding"] == "P43"
    # U25 on 3V8: 3.5 A plus the 3V8 load without U25's own input current
    rest = s["loads"]["rails"]["3V8"]["max_a"] - reg["U25"]["max_a"]
    assert abs(s["rows"]["fault_src_u25"]["worst"] - (3.5 + rest)) < 0.01
    # LP5907 (U20): 500 mA typical, U18 supplies it easily
    r20 = s["rows"]["fault_src_u20"]
    rest20 = s["loads"]["rails"]["3V8"]["max_a"] - reg["U20"]["max_a"]
    assert abs(r20["worst"] - (0.5 + rest20)) < 0.01 and r20["status"] == "Meets"


def test_bead_short_current_by_hand():
    s = _survey()
    for rid in ("fault_bead_5v", "fault_bead_3v3d"):
        r = s["rows"][rid]
        assert r["worst"] == 3.5 and r["limit"] == 1.5 and r["status"] == "Gap" and r["finding"] == "P43"
        assert abs(r["margin_rel_pct"] - 100 * (1.5 - 3.5) / 1.5) < 0.1
    r = s["rows"]["fault_bead_3v0"]
    assert r["worst"] == 0.5 and r["status"] == "Meets"
